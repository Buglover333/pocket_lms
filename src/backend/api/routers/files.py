"""Файлы и материалы."""

from asyncio import to_thread
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse, StreamingResponse

from backend.api.access import file_access, material_access, submission_access
from backend.api.dependencies import Connection, get_current_user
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
    validate_file_metadata,
)

router = APIRouter(tags=["Файлы"], responses=PROTECTED_ERRORS)

CurrentUser = Annotated[dict[str, Any], Depends(get_current_user)]


async def attachment_write_access(conn, user, lesson_id, submission_id):
    if lesson_id and submission_id:
        raise HTTPException(422, "Файл может относиться только к одному объекту")
    if lesson_id:
        _, staff = await material_access(conn, user, lesson_id)
        if not staff:
            raise HTTPException(403, "Только преподаватель может прикреплять материал")
    if submission_id:
        submission, _, _ = await submission_access(conn, user, submission_id)
        if submission["submitted_by"] != user["id"] or submission["status"] not in (
            "draft",
            "returned",
        ):
            if not user.get("is_admin"):
                raise HTTPException(
                    403,
                    "Файлы можно прикреплять к своему черновику или возвращённой работе",
                )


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
    file_id: UUID = Query(...),
    user: CurrentUser = None,
    conn: Connection = None,
) -> dict[str, Any]:
    """Удаление файла из базы данных и физическое удаление из S3 (если файл хранился в S3)."""
    record = await file_access(conn, user, file_id, write=True)
    await methods.delete_file(conn, file_id)
    meta = record.get("meta") or {}
    if meta.get("storage") == "s3" and meta.get("bucket") and meta.get("key"):
        await to_thread(storage.delete_file_from_s3, meta["bucket"], meta["key"])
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
    file_id: UUID = Query(...),
    user: CurrentUser = None,
    conn: Connection = None,
) -> dict[str, Any]:
    """Подтверждение загрузки в S3 после завершения передачи клиентом."""
    record = await file_access(conn, user, file_id, write=True)
    if record.get("uploader_id") != user["id"]:
        raise HTTPException(403, "Подтвердить загрузку может только отправитель")
    meta = record.get("meta") or {}
    if meta.get("storage") != "s3":
        raise HTTPException(422, "Это не загрузка S3")
    await to_thread(
        storage.verify_upload,
        meta["bucket"],
        meta["key"],
        record["size_bytes"],
        record["mime_type"],
    )
    return await methods.complete_file_upload(conn, file_id)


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
    url = await to_thread(
        storage.download_url, meta["bucket"], meta["key"], record.get("file_name")
    )
    return {"download_url": url, "expires_in": storage.TTL}


@router.get("/files/{file_id}/download")
async def download_file(
    file_id: UUID,
    user: CurrentUser = None,
    conn: Connection = None,
):
    """Скачивание файла через бэкенд с безопасными заголовками Content-Disposition и nosniff."""
    record = await file_access(conn, user, file_id)
    meta = record.get("meta") or {}
    if meta.get("storage") != "s3":
        return RedirectResponse(
            url=record["url"],
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers={"X-Content-Type-Options": "nosniff"},
        )
    if meta.get("upload_status") != "ready":
        raise HTTPException(409, "Загрузка файла ещё не подтверждена")
    body, content_type, content_length = await to_thread(
        storage.get_object_stream, meta["bucket"], meta["key"]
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
