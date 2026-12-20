"""Файлы и материалы."""

from asyncio import to_thread
import logging
from typing import Annotated, Any
from uuid import UUID, uuid4

import psycopg
from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import RedirectResponse, StreamingResponse

from backend.api.access import file_access, material_access, submission_access
from backend.api.dependencies import (
    Connection,
    ShortAuthUser,
    get_current_user,
    open_db_connection,
)
from backend.api.errors import PROTECTED_ERRORS
from backend.db import methods
from backend.s3 import storage
from backend.schemas.api import (
    FileDownloadResponse,
    FileUploadRequest,
    FileUploadResponse,
)
from backend.schemas.data import FileCreateRequest, FileResponse
from backend.schemas.identity import SuccessResponse
from backend.services.file_validation import (
    build_content_disposition,
    validate_and_spool_upload,
    validate_file_metadata,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Файлы"], responses=PROTECTED_ERRORS)

CurrentUser = Annotated[dict[str, Any], Depends(get_current_user)]

SINGLE_FILE_CONFLICT_DETAIL = (
    "К сдаче можно прикрепить только 1 файл; для замены используйте /api/assignments/{assignment_id}/submit или /api/resubmit_work"
)


async def attachment_write_access(conn, user, lesson_id, submission_id):
    if lesson_id and submission_id:
        raise HTTPException(422, "Файл может относиться только к одному объекту")
    if lesson_id:
        _, staff = await material_access(conn, user, lesson_id)
        if not staff:
            raise HTTPException(403, "Только преподаватель может прикреплять материал")
    if submission_id:
        await submission_access(conn, user, submission_id)
        locked = await methods.lock_submission_for_update(conn, submission_id)
        if locked is None:
            raise HTTPException(404, "Сдача не найдена")
        if not user.get("is_admin"):
            if locked["submitted_by"] != user["id"]:
                raise HTTPException(
                    403, "Файлы можно прикреплять только к своей работе"
                )
            if locked["status"] == "graded" or locked.get("score") is not None:
                raise HTTPException(
                    409, "Работа уже оценена, замена файла невозможна"
                )
        if await methods.count_submission_files(conn, submission_id) > 0:
            raise HTTPException(409, SINGLE_FILE_CONFLICT_DETAIL)


@router.post(
    "/upload_file", response_model=FileResponse, status_code=status.HTTP_201_CREATED
)
async def upload_file(
    data: FileCreateRequest,
    user: CurrentUser,
    conn: Connection,
) -> dict[str, Any]:
    """Регистрация внешней ссылки на файл (не S3)."""
    if data.uploader_id and data.uploader_id != user["id"]:
        raise HTTPException(403, "Нельзя загрузить файл от чужого имени")
    if data.url.startswith("s3:") or (
        data.meta
        and any(k in data.meta for k in ("storage", "bucket", "key", "upload_status"))
    ):
        raise HTTPException(422, "Для S3 используйте /create_file_upload")
    if not data.url.startswith(("https://", "http://")):
        raise HTTPException(422, "Ожидается внешняя HTTP-ссылка")
    await attachment_write_access(conn, user, data.lesson_id, data.submission_id)
    data = data.model_copy(update={"uploader_id": user["id"]})
    return await methods.create_file(conn, data)


@router.post(
    "/materials/{material_id}/upload",
    response_model=FileResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_material_file(
    material_id: UUID,
    request: Request,
    user: ShortAuthUser,
    file: UploadFile = File(...),
) -> dict[str, Any]:
    """Прямая серверная загрузка файла к материалу курса в S3."""
    # Fast pre-check SELECT on a short-lived DB connection that closes BEFORE S3 I/O.
    async with open_db_connection(request) as conn:
        _, staff = await material_access(conn, user, material_id)
        if not staff:
            raise HTTPException(
                status_code=403,
                detail="Только преподаватель может прикреплять материал",
            )

    validated = await validate_and_spool_upload(file)
    s3_key = f"lessons/{material_id}/{uuid4().hex}_{validated.safe_filename}"

    try:
        bucket = await to_thread(
            storage.upload_fileobj,
            s3_key,
            validated.spool_file,
            validated.mime_type,
        )
    finally:
        validated.close()

    file_req = FileCreateRequest(
        uploader_id=user["id"],
        lesson_id=material_id,
        submission_id=None,
        file_type=validated.file_type,
        url=f"s3://{bucket}/{s3_key}",
        file_name=validated.display_name,
        size_bytes=validated.size_bytes,
        mime_type=validated.mime_type,
        meta={
            "storage": "s3",
            "bucket": bucket,
            "key": s3_key,
            "s3_key": s3_key,
            "upload_status": "ready",
        },
    )

    try:
        async with open_db_connection(request) as conn:
            try:
                created = await methods.create_file(conn, file_req)
                await methods.commit_transaction(conn)
                return created
            except Exception:
                await methods.rollback_transaction(conn)
                raise
    except psycopg.errors.ForeignKeyViolation as exc:
        await to_thread(
            storage.delete_object_best_effort,
            bucket,
            s3_key,
            context="orphan-material-missing",
        )
        raise HTTPException(status_code=404, detail="Материал не найден") from exc
    except HTTPException:
        await to_thread(
            storage.delete_object_best_effort,
            bucket,
            s3_key,
            context="orphan-material-http-error",
        )
        raise
    except Exception as exc:
        logger.exception(
            "Database error while saving material file; cleaning up orphan S3 key=%s",
            s3_key,
        )
        await to_thread(
            storage.delete_object_best_effort,
            bucket,
            s3_key,
            context="orphan-material-db-error",
        )
        raise HTTPException(
            status_code=500,
            detail="Не удалось сохранить файл материала, повторите попытку",
        ) from exc
    except BaseException:
        storage.delete_object_best_effort(
            bucket,
            s3_key,
            context="orphan-material-cancelled",
        )
        raise


@router.get("/get_file", response_model=FileResponse)
async def get_file(
    file_id: UUID = Query(...),
    user: CurrentUser = None,
    conn: Connection = None,
) -> dict[str, Any]:
    """Получение метаданных файла."""
    return await file_access(conn, user, file_id)


@router.delete("/delete_file", response_model=SuccessResponse)
async def delete_file(
    request: Request,
    file_id: UUID = Query(...),
    user: ShortAuthUser = None,
) -> dict[str, Any]:
    """Удаление файла из базы данных (COMMIT) и последующее удаление из S3 (best-effort)."""
    s3_target: tuple[str, str] | None = None
    async with open_db_connection(request) as conn:
        try:
            record = await file_access(conn, user, file_id, write=True)
            if record.get("submission_id"):
                locked = await methods.lock_submission_for_update(
                    conn, record["submission_id"]
                )
                if locked is None:
                    raise HTTPException(404, "Сдача не найдена")
                if not user.get("is_admin") and (
                    locked["status"] == "graded" or locked.get("score") is not None
                ):
                    raise HTTPException(
                        409, "Работа уже оценена, удаление файла невозможно"
                    )
                if locked["status"] in ("submitted", "in_review") and not (
                    locked.get("answer_text") or ""
                ).strip():
                    remaining = await methods.count_remaining_submission_files(
                        conn, record["submission_id"], file_id
                    )
                    if remaining == 0:
                        raise HTTPException(
                            409,
                            "Нельзя удалить единственный файл у отправленной работы без текстового ответа — воспользуйтесь заменой файла",
                        )
            deleted = await methods.delete_file(conn, file_id)
            await methods.commit_transaction(conn)
        except Exception:
            await methods.rollback_transaction(conn)
            raise

        meta = record.get("meta") or {}
        s3_key = meta.get("key") or meta.get("s3_key")
        if deleted and meta.get("storage") == "s3" and meta.get("bucket") and s3_key:
            s3_target = (meta["bucket"], s3_key)

    if s3_target is not None:
        await to_thread(
            storage.delete_object_best_effort,
            s3_target[0],
            s3_target[1],
            context="delete-file-post-commit",
        )
    return {"ok": True}


@router.post(
    "/create_file_upload",
    status_code=status.HTTP_201_CREATED,
    response_model=FileUploadResponse,
)
async def create_file_upload(
    data: FileUploadRequest,
    user: CurrentUser,
    conn: Connection,
) -> dict[str, Any]:
    """Инициализация загрузки файла в S3 (получение presigned POST url)."""
    display_name, safe_name, _, effective_mime, _ = validate_file_metadata(
        data.file_name, data.mime_type
    )
    await attachment_write_access(conn, user, data.lesson_id, data.submission_id)
    key = f"uploads/{user['id']}/{uuid4().hex}_{safe_name}"
    bucket, signed = await to_thread(storage.upload_url, key, effective_mime)
    payload = data.model_dump()
    payload["file_name"] = display_name
    payload["mime_type"] = effective_mime
    record = await methods.create_file(
        conn,
        FileCreateRequest(
            **payload,
            uploader_id=user["id"],
            url=f"s3://{bucket}/{key}",
            meta={
                "storage": "s3",
                "bucket": bucket,
                "key": key,
                "upload_status": "pending",
            },
        ),
    )
    return {
        "file_id": record["id"],
        "upload_url": signed["url"],
        "fields": signed["fields"],
        "expires_in": storage.TTL,
    }


@router.post("/complete_file_upload", response_model=FileResponse)
async def complete_file_upload(
    request: Request,
    file_id: UUID = Query(...),
    user: ShortAuthUser = None,
) -> dict[str, Any]:
    """Подтверждение загрузки в S3 после завершения передачи клиентом (без удержания транзакции на S3 I/O)."""
    async with open_db_connection(request) as conn:
        record = await file_access(conn, user, file_id, write=True)
        if record.get("uploader_id") != user["id"]:
            raise HTTPException(403, "Подтвердить загрузку может только отправитель")
        meta = record.get("meta") or {}
        if meta.get("storage") != "s3":
            raise HTTPException(422, "Это не загрузка S3")
        s3_key = meta.get("key") or meta.get("s3_key")
        bucket = meta["bucket"]
        expected_size = record["size_bytes"]
        mime_type = record["mime_type"]
        file_name = record.get("file_name")
        submission_id = record.get("submission_id")

    # Verify size, MIME, and magic bytes against S3 with NO open DB connection.
    await to_thread(
        storage.verify_upload,
        bucket,
        s3_key,
        expected_size,
        mime_type,
        file_name,
    )

    async with open_db_connection(request) as conn:
        try:
            if submission_id is not None:
                locked = await methods.lock_submission_for_update(conn, submission_id)
                if locked is None:
                    raise HTTPException(404, "Сдача не найдена")
                if not user.get("is_admin") and (
                    locked["status"] == "graded" or locked.get("score") is not None
                ):
                    raise HTTPException(
                        409, "Работа уже оценена, замена файла невозможна"
                    )
            completed = await methods.complete_file_upload(conn, file_id)
            await methods.commit_transaction(conn)
            return completed
        except Exception:
            await methods.rollback_transaction(conn)
            raise


@router.get("/get_file_download", response_model=FileDownloadResponse)
async def get_file_download(
    file_id: UUID = Query(...),
    user: CurrentUser = None,
    conn: Connection = None,
) -> dict[str, Any]:
    """Получение presigned ссылки на скачивание файла из S3."""
    record = await file_access(conn, user, file_id)
    meta = record.get("meta") or {}
    if meta.get("storage") != "s3":
        return {"download_url": record["url"], "expires_in": None}
    if meta.get("upload_status") != "ready":
        raise HTTPException(409, "Загрузка файла ещё не подтверждена")
    s3_key = meta.get("key") or meta.get("s3_key")
    url = await to_thread(
        storage.download_url, meta["bucket"], s3_key, record.get("file_name")
    )
    return {"download_url": url, "expires_in": storage.TTL}


@router.get("/files/{file_id}/download")
async def download_file(
    file_id: UUID,
    request: Request,
    user: ShortAuthUser = None,
):
    """Скачивание файла через бэкенд с безопасными заголовками Content-Disposition и nosniff."""
    async with open_db_connection(request) as conn:
        record = await file_access(conn, user, file_id)

    # DB connection is closed before S3 I/O and StreamingResponse streaming.
    meta = record.get("meta") or {}
    if meta.get("storage") != "s3":
        return RedirectResponse(
            url=record["url"],
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers={"X-Content-Type-Options": "nosniff"},
        )
    if meta.get("upload_status") != "ready":
        raise HTTPException(409, "Загрузка файла ещё не подтверждена")
    s3_key = meta.get("key") or meta.get("s3_key")
    body, content_type, content_length = await to_thread(
        storage.get_object_stream, meta["bucket"], s3_key
    )

    def stream_chunks():
        try:
            yield from body.iter_chunks(chunk_size=65536)
        finally:
            body.close()

    headers = {
        "Content-Disposition": build_content_disposition(
            record.get("file_name") or "file"
        ),
        "X-Content-Type-Options": "nosniff",
    }
    if content_length is not None:
        headers["Content-Length"] = str(content_length)
    return StreamingResponse(
        stream_chunks(),
        media_type=record.get("mime_type") or content_type,
        headers=headers,
    )
