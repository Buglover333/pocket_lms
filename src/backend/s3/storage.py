"""Private S3 objects; signed URLs are created only after application access checks."""
from functools import lru_cache
import logging
import os
import tempfile
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException

from backend.services.file_validation import (
    HEADER_INSPECT_BYTES,
    MAX_FILE_SIZE_BYTES,
    OOXML_ARCHIVE_SPECS,
    SPOOL_RAM_THRESHOLD_BYTES,
    build_content_disposition,
    extract_extension,
    validate_magic_bytes,
    validate_ooxml_archive,
)

logger = logging.getLogger(__name__)

TTL = 300
MAX_SIZE = MAX_FILE_SIZE_BYTES

_DEFAULT_BOTO3_CLIENT = boto3.client


def _build_s3_config(endpoint_url: str | None, addressing_style: str | None) -> Config:
    config_kwargs: dict[str, Any] = {
        'signature_version': 's3v4',
        'retries': {'max_attempts': 2},
        # Required for Supabase Storage / non-AWS S3 compatibility with botocore >= 1.36:
        # prevents STREAMING-UNSIGNED-PAYLOAD-TRAILER / aws-chunked encoding on PutObject.
        'request_checksum_calculation': 'when_required',
        'response_checksum_validation': 'when_required',
    }
    if endpoint_url:
        config_kwargs['s3'] = {'addressing_style': addressing_style or 'path'}
    return Config(**config_kwargs)


@lru_cache(maxsize=16)
def _cached_s3_client(
    endpoint_url: str | None,
    region_name: str,
    access_key: str | None,
    secret_key: str | None,
    addressing_style: str | None,
):
    return _DEFAULT_BOTO3_CLIENT(
        's3',
        endpoint_url=endpoint_url,
        region_name=region_name,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=_build_s3_config(endpoint_url, addressing_style),
    )


def configuration():
    bucket = os.getenv('S3_BUCKET')
    if not bucket:
        raise HTTPException(503, 'S3_BUCKET не настроен')
    endpoint_url = os.getenv('S3_ENDPOINT_URL') or None
    region_name = os.getenv('AWS_DEFAULT_REGION') or 'us-east-1'
    access_key = os.getenv('AWS_ACCESS_KEY_ID') or None
    secret_key = os.getenv('AWS_SECRET_ACCESS_KEY') or None
    addressing_style = (os.getenv('S3_ADDRESSING_STYLE') or 'path') if endpoint_url else None

    if boto3.client is _DEFAULT_BOTO3_CLIENT:
        client = _cached_s3_client(
            endpoint_url,
            region_name,
            access_key,
            secret_key,
            addressing_style,
        )
    else:
        # Unit tests patch backend.s3.storage.boto3.client directly; bypass cache for mocks.
        client = boto3.client(
            's3',
            endpoint_url=endpoint_url,
            region_name=region_name,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            config=_build_s3_config(endpoint_url, addressing_style),
        )
    return client, bucket


def ensure_bucket_exists(bucket_name: str | None = None) -> None:
    """Проверяет существование бакета в S3/MinIO, и создаёт его при отсутствии."""
    try:
        client, default_bucket = configuration()
        target_bucket = bucket_name or default_bucket
        try:
            client.head_bucket(Bucket=target_bucket)
        except ClientError as exc:
            error_code = str(exc.response.get('Error', {}).get('Code', ''))
            if error_code in ('404', 'NoSuchBucket', 'NotFound'):
                region = os.getenv('AWS_DEFAULT_REGION') or 'us-east-1'
                if region == 'us-east-1':
                    client.create_bucket(Bucket=target_bucket)
                else:
                    client.create_bucket(
                        Bucket=target_bucket,
                        CreateBucketConfiguration={'LocationConstraint': region},
                    )
            else:
                raise
    except (BotoCoreError, ClientError) as exc:
        raise HTTPException(503, f'Ошибка инициализации S3 бакета: {exc}') from exc


def upload_url(key: str, mime_type: str):
    try:
        client, bucket = configuration()
        # POST policy enforces size and content type, unlike a bare presigned PUT.
        result = client.generate_presigned_post(
            Bucket=bucket,
            Key=key,
            Fields={'Content-Type': mime_type},
            Conditions=[{'Content-Type': mime_type}, ['content-length-range', 1, MAX_SIZE]],
            ExpiresIn=TTL,
        )
        return bucket, result
    except (BotoCoreError, ClientError) as exc:
        raise HTTPException(503, 'Хранилище недоступно') from exc


def download_url(bucket: str, key: str, filename: str | None = None) -> str:
    try:
        client, configured_bucket = configuration()
        if bucket != configured_bucket:
            raise HTTPException(403, 'Недопустимое хранилище')
        params: dict[str, str] = {'Bucket': bucket, 'Key': key}
        if filename:
            params['ResponseContentDisposition'] = build_content_disposition(filename)
        return client.generate_presigned_url('get_object', Params=params, ExpiresIn=TTL)
    except (BotoCoreError, ClientError) as exc:
        raise HTTPException(503, 'Хранилище недоступно') from exc


def verify_upload(
    bucket: str,
    key: str,
    expected_size: int,
    mime_type: str,
    filename: str | None = None,
) -> None:
    try:
        client, configured_bucket = configuration()
        if bucket != configured_bucket:
            raise HTTPException(403, 'Недопустимое хранилище')
        info = client.head_object(Bucket=bucket, Key=key)
        if info['ContentLength'] != expected_size or info.get('ContentType') != mime_type:
            raise HTTPException(409, 'Размер или тип загруженного файла не совпадает')

        if filename:
            ext = extract_extension(filename)
            end_byte = max(0, min(expected_size - 1, HEADER_INSPECT_BYTES - 1))
            header_resp = client.get_object(
                Bucket=bucket,
                Key=key,
                Range=f'bytes=0-{end_byte}',
            )
            header_body = header_resp['Body']
            try:
                header = header_body.read()
            finally:
                header_body.close()

            try:
                validate_magic_bytes(ext, header)
                if ext in OOXML_ARCHIVE_SPECS:
                    full_resp = client.get_object(Bucket=bucket, Key=key)
                    full_body = full_resp['Body']
                    spool = tempfile.SpooledTemporaryFile(
                        max_size=SPOOL_RAM_THRESHOLD_BYTES, mode='w+b'
                    )
                    try:
                        for chunk in full_body.iter_chunks(chunk_size=65536):
                            spool.write(chunk)
                        validate_ooxml_archive(ext, spool)
                    finally:
                        full_body.close()
                        spool.close()
            except HTTPException as exc:
                if exc.status_code == 415:
                    delete_object_best_effort(
                        bucket, key, context='verify-upload-invalid-magic-bytes'
                    )
                raise
    except ClientError as exc:
        if exc.response.get('Error', {}).get('Code') in ('404', 'NoSuchKey', 'NotFound'):
            raise HTTPException(409, 'Файл ещё не загружен') from exc
        raise HTTPException(503, 'Хранилище недоступно') from exc
    except BotoCoreError as exc:
        raise HTTPException(503, 'Хранилище недоступно') from exc


def get_object_stream(bucket: str, key: str):
    """Fetch an S3 object body stream and metadata for proxied downloads."""
    try:
        client, configured_bucket = configuration()
        if bucket != configured_bucket:
            raise HTTPException(403, 'Недопустимое хранилище')
        response = client.get_object(Bucket=bucket, Key=key)
        return (
            response['Body'],
            response.get('ContentType') or 'application/octet-stream',
            response.get('ContentLength'),
        )
    except ClientError as exc:
        if exc.response.get('Error', {}).get('Code') in ('404', 'NoSuchKey', 'NotFound'):
            raise HTTPException(404, 'Файл не найден в хранилище') from exc
        raise HTTPException(503, 'Хранилище недоступно') from exc
    except BotoCoreError as exc:
        raise HTTPException(503, 'Хранилище недоступно') from exc


def upload_fileobj(key: str, file_obj, content_type: str) -> str:
    """Upload a file-like object directly to the configured S3/MinIO/Supabase bucket."""
    try:
        client, bucket = configuration()
        file_obj.seek(0)
        client.upload_fileobj(
            file_obj,
            bucket,
            key,
            ExtraArgs={'ContentType': content_type},
        )
        return bucket
    except (BotoCoreError, ClientError) as exc:
        raise HTTPException(503, 'Хранилище недоступно') from exc


def delete_file_from_s3(bucket: str, key: str) -> None:
    """Удалить объект из S3/MinIO хранилища."""
    try:
        client, configured_bucket = configuration()
        if bucket != configured_bucket:
            raise HTTPException(403, 'Недопустимое хранилище')
        client.delete_object(Bucket=bucket, Key=key)
    except (BotoCoreError, ClientError) as exc:
        raise HTTPException(503, 'Хранилище недоступно') from exc


def delete_object_best_effort(bucket: str, key: str, *, context: str = '') -> bool:
    """Best-effort S3 object deletion that logs failures without raising."""
    try:
        delete_file_from_s3(bucket, key)
        return True
    except Exception:
        logger.warning(
            'S3 object cleanup failed (%s): bucket=%s key=%s',
            context or 'cleanup',
            bucket,
            key,
            exc_info=True,
        )
        return False
