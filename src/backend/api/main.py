"""Точка сборки приложения: общие настройки и подключение роутеров."""

import json
import re

from fastapi import APIRouter, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles

from backend.api.errors import validation_error
from backend.api.routers import (
    assignments,
    auth,
    courses,
    files,
    frontend,
    health,
    lessons,
    modules,
    submissions,
    teams,
    users,
)
from backend.schemas.api import ErrorResponse
from backend.services.file_validation import MAX_FILE_SIZE_BYTES

# 25 MB max file payload + 1 MB headroom for multipart boundaries and form fields.
MAX_MULTIPART_BODY_BYTES = MAX_FILE_SIZE_BYTES + 1024 * 1024
_MULTIPART_SUBMIT_PATH_RE = re.compile(
    r"^/api/(?:assignments/[^/]+/submit|materials/[^/]+/upload)$"
)
_PAYLOAD_TOO_LARGE_BODY = json.dumps(
    {"detail": "Размер файла превышает 25 МБ"}, ensure_ascii=False
).encode("utf-8")


class _MultipartBodyTooLarge(Exception):
    pass


class MultipartSizeLimitMiddleware:
    """Pure ASGI middleware enforcing a hard 25 MB (+1 MB overhead) cap before MultiPartParser."""

    def __init__(self, app, max_body_bytes: int = MAX_MULTIPART_BODY_BYTES) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def _send_413(self, send) -> None:
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(_PAYLOAD_TOO_LARGE_BODY)).encode("ascii")),
                    (b"cache-control", b"no-store"),
                ],
            }
        )
        await send(
            {
                "type": "http.response.body",
                "body": _PAYLOAD_TOO_LARGE_BODY,
                "more_body": False,
            }
        )

    async def __call__(self, scope, receive, send) -> None:
        if (
            scope.get("type") != "http"
            or scope.get("method") != "POST"
            or not _MULTIPART_SUBMIT_PATH_RE.match(scope.get("path", ""))
        ):
            await self.app(scope, receive, send)
            return

        # Fast-path reject via Content-Length before reading any body bytes.
        for header_name, header_value in scope.get("headers", ()):
            if header_name.lower() == b"content-length":
                try:
                    if int(header_value) > self.max_body_bytes:
                        await self._send_413(send)
                        return
                except ValueError:
                    pass
                break

        received_bytes = 0
        limit_exceeded = False
        response_started = False

        async def limited_receive():
            nonlocal received_bytes, limit_exceeded
            message = await receive()
            if message.get("type") == "http.request":
                body = message.get("body", b"")
                received_bytes += len(body)
                if received_bytes > self.max_body_bytes:
                    limit_exceeded = True
                    raise _MultipartBodyTooLarge()
            return message

        async def tracking_send(message):
            nonlocal response_started
            if limit_exceeded:
                # Suppress any 400 body-parse error FastAPI emitted after limited_receive aborted.
                return
            if message.get("type") == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except* _MultipartBodyTooLarge:
            limit_exceeded = True

        if limit_exceeded and not response_started:
            await self._send_413(send)


app = FastAPI(
    title="Pocket LMS API",
    version="0.5.0",
    responses={422: {"model": ErrorResponse, "description": "Неверный формат запроса"}},
)
app.add_exception_handler(RequestValidationError, validation_error)

api_router = APIRouter(prefix="/api")
for router in (
    auth.router,
    users.router,
    courses.router,
    modules.router,
    lessons.router,
    assignments.router,
    submissions.router,
    teams.router,
    files.router,
    health.router,
):
    api_router.include_router(router)
app.include_router(api_router)

if (frontend.FRONTEND_DIR / "assets").is_dir():
    app.mount(
        "/assets",
        StaticFiles(directory=frontend.FRONTEND_DIR / "assets"),
        name="assets",
    )

app.include_router(frontend.router)


@app.middleware("http")
async def prevent_private_response_caching(request, call_next):
    response = await call_next(request)
    if not request.url.path.startswith("/assets/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


# Added last so it executes outermost, strictly before BaseHTTPMiddleware and request.form().
app.add_middleware(MultipartSizeLimitMiddleware)
