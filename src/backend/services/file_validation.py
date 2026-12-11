"""Unified file upload validation: size limit (25 MB), extension/MIME allowlist,
magic-byte verification, filename sanitization, and safe download headers.
"""

from __future__ import annotations

import re
import tempfile
import urllib.parse
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import IO, Literal

from fastapi import HTTPException, UploadFile

MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024
READ_CHUNK_SIZE = 1024 * 1024
SPOOL_RAM_THRESHOLD_BYTES = 2 * 1024 * 1024
MAX_S3_FILENAME_LENGTH = 100
MAX_DISPLAY_FILENAME_LENGTH = 255

FileCategory = Literal["document", "image", "archive"]

TEXT_CODE_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".txt",
        ".md",
        ".rtf",
        ".csv",
        ".py",
        ".sql",
        ".json",
        ".xml",
        ".html",
        ".css",
        ".js",
        ".ts",
        ".ipynb",
        ".dbml",
    }
)

ALLOWED_EXTENSION_SPECS: dict[str, tuple[FileCategory, str, frozenset[str]]] = {
    # Documents
    ".pdf": ("document", "application/pdf", frozenset({"application/pdf"})),
    ".doc": (
        "document",
        "application/msword",
        frozenset({"application/msword", "application/octet-stream"}),
    ),
    ".docx": (
        "document",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        frozenset(
            {
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "application/zip",
                "application/octet-stream",
            }
        ),
    ),
    ".txt": (
        "document",
        "text/plain",
        frozenset({"text/plain", "application/octet-stream"}),
    ),
    ".md": (
        "document",
        "text/markdown",
        frozenset({"text/markdown", "text/x-markdown", "text/plain", "application/octet-stream"}),
    ),
    ".rtf": (
        "document",
        "application/rtf",
        frozenset({"application/rtf", "text/rtf", "text/plain", "application/octet-stream"}),
    ),
    ".odt": (
        "document",
        "application/vnd.oasis.opendocument.text",
        frozenset(
            {
                "application/vnd.oasis.opendocument.text",
                "application/zip",
                "application/octet-stream",
            }
        ),
    ),
    # Spreadsheets and presentations
    ".xls": (
        "document",
        "application/vnd.ms-excel",
        frozenset({"application/vnd.ms-excel", "application/octet-stream"}),
    ),
    ".xlsx": (
        "document",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        frozenset(
            {
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "application/zip",
                "application/octet-stream",
            }
        ),
    ),
    ".csv": (
        "document",
        "text/csv",
        frozenset(
            {
                "text/csv",
                "application/csv",
                "application/vnd.ms-excel",
                "text/plain",
                "application/octet-stream",
            }
        ),
    ),
    ".ppt": (
        "document",
        "application/vnd.ms-powerpoint",
        frozenset({"application/vnd.ms-powerpoint", "application/octet-stream"}),
    ),
    ".pptx": (
        "document",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        frozenset(
            {
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                "application/zip",
                "application/octet-stream",
            }
        ),
    ),
    # Images (.svg is intentionally excluded due to XSS)
    ".png": ("image", "image/png", frozenset({"image/png"})),
    ".jpg": ("image", "image/jpeg", frozenset({"image/jpeg", "image/jpg"})),
    ".jpeg": ("image", "image/jpeg", frozenset({"image/jpeg", "image/jpg"})),
    ".webp": ("image", "image/webp", frozenset({"image/webp"})),
    # Archives
    ".zip": (
        "archive",
        "application/zip",
        frozenset(
            {
                "application/zip",
                "application/x-zip-compressed",
                "multipart/x-zip",
                "application/octet-stream",
            }
        ),
    ),
    ".7z": (
        "archive",
        "application/x-7z-compressed",
        frozenset({"application/x-7z-compressed", "application/octet-stream"}),
    ),
    ".rar": (
        "archive",
        "application/vnd.rar",
        frozenset(
            {
                "application/vnd.rar",
                "application/x-rar-compressed",
                "application/x-rar",
                "application/octet-stream",
            }
        ),
    ),
    ".tar": (
        "archive",
        "application/x-tar",
        frozenset({"application/x-tar", "application/octet-stream"}),
    ),
    ".gz": (
        "archive",
        "application/gzip",
        frozenset({"application/gzip", "application/x-gzip", "application/octet-stream"}),
    ),
    # Code and schemas
    ".py": (
        "document",
        "text/x-python",
        frozenset(
            {"text/x-python", "application/x-python-code", "text/plain", "application/octet-stream"}
        ),
    ),
    ".sql": (
        "document",
        "application/sql",
        frozenset({"application/sql", "text/x-sql", "text/plain", "application/octet-stream"}),
    ),
    ".json": (
        "document",
        "application/json",
        frozenset({"application/json", "text/json", "text/plain", "application/octet-stream"}),
    ),
    ".xml": (
        "document",
        "application/xml",
        frozenset({"application/xml", "text/xml", "text/plain", "application/octet-stream"}),
    ),
    ".html": (
        "document",
        "text/html",
        frozenset({"text/html", "text/plain", "application/octet-stream"}),
    ),
    ".css": (
        "document",
        "text/css",
        frozenset({"text/css", "text/plain", "application/octet-stream"}),
    ),
    ".js": (
        "document",
        "text/javascript",
        frozenset(
            {
                "text/javascript",
                "application/javascript",
                "application/x-javascript",
                "text/plain",
                "application/octet-stream",
            }
        ),
    ),
    ".ts": (
        "document",
        "text/typescript",
        frozenset(
            {
                "text/typescript",
                "application/typescript",
                "video/mp2t",
                "text/plain",
                "application/octet-stream",
            }
        ),
    ),
    ".ipynb": (
        "document",
        "application/x-ipynb+json",
        frozenset(
            {"application/x-ipynb+json", "application/json", "text/plain", "application/octet-stream"}
        ),
    ),
    ".dbml": (
        "document",
        "text/plain",
        frozenset({"text/plain", "application/octet-stream"}),
    ),
}

ALLOWED_EXTENSIONS: frozenset[str] = frozenset(ALLOWED_EXTENSION_SPECS)

_ZIP_SIGNATURES = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")
_EXECUTABLE_SIGNATURES = (b"MZ", b"\x7fELF")

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_UNSAFE_KEY_CHARS_RE = re.compile(r"[^A-Za-z0-9._-]+")


@dataclass
class ValidatedUpload:
    """Validated file buffered in a SpooledTemporaryFile (spills to disk past 2 MB)."""

    spool_file: IO[bytes]
    display_name: str
    safe_filename: str
    extension: str
    size_bytes: int
    mime_type: str
    file_type: FileCategory

    def close(self) -> None:
        self.spool_file.close()


def normalize_mime_type(mime_type: str | None) -> str:
    if not mime_type:
        return ""
    return mime_type.split(";", 1)[0].strip().lower()


def extract_extension(filename: str | None) -> str:
    cleaned = clean_display_filename(filename or "")
    suffix = PurePosixPath(cleaned).suffix.lower()
    return suffix


def clean_display_filename(filename: str) -> str:
    """Strip path traversal, directory separators, and control characters."""
    normalized = filename.replace("\\", "/")
    base = normalized.rsplit("/", 1)[-1]
    base = _CONTROL_CHARS_RE.sub("", base).strip()
    while ".." in base:
        base = base.replace("..", ".")
    base = base.lstrip(". ")
    if not base:
        return "file"
    if len(base) > MAX_DISPLAY_FILENAME_LENGTH:
        suffix = PurePosixPath(base).suffix
        stem = base[: MAX_DISPLAY_FILENAME_LENGTH - len(suffix)]
        base = f"{stem}{suffix}"
    return base


def sanitize_filename(filename: str, max_length: int = MAX_S3_FILENAME_LENGTH) -> str:
    """Produce an S3-key-safe filename free of paths, slashes, and control characters."""
    display = clean_display_filename(filename)
    path = PurePosixPath(display)
    ext = re.sub(r"[^a-z0-9.]", "", path.suffix.lower())
    stem = _UNSAFE_KEY_CHARS_RE.sub("_", path.stem).strip("._-")
    if not stem:
        stem = "file"
    max_stem = max(1, max_length - len(ext))
    stem = stem[:max_stem].rstrip("._-") or "file"
    return f"{stem}{ext}"


def build_content_disposition(filename: str) -> str:
    """Build RFC 5987 Content-Disposition: attachment header value."""
    clean_name = clean_display_filename(filename)
    safe_ascii = (
        clean_name.encode("ascii", "ignore")
        .decode("ascii")
        .replace("\\", "_")
        .replace('"', "_")
        .strip()
    )
    if not safe_ascii or safe_ascii.startswith("."):
        safe_ascii = f"file{safe_ascii}"
    encoded_name = urllib.parse.quote(clean_name)
    if clean_name.isascii() and '"' not in clean_name and "\\" not in clean_name:
        return f'attachment; filename="{safe_ascii}"'
    return f'attachment; filename="{safe_ascii}"; filename*=UTF-8\'\'{encoded_name}'


def validate_file_metadata(
    filename: str | None,
    content_type: str | None,
) -> tuple[str, str, FileCategory, str, str]:
    """Validate extension and MIME type against the allowlist.

    Returns (display_name, safe_filename, file_type, effective_mime, extension).
    """
    if not filename or not filename.strip():
        raise HTTPException(415, "Не указано имя файла или расширение")

    display_name = clean_display_filename(filename)
    ext = PurePosixPath(display_name).suffix.lower()
    if not ext or ext not in ALLOWED_EXTENSION_SPECS:
        raise HTTPException(
            415,
            f"Неподдерживаемый тип файла: расширение '{ext or 'без расширения'}' запрещено",
        )

    file_type, default_mime, allowed_mimes = ALLOWED_EXTENSION_SPECS[ext]
    normalized_mime = normalize_mime_type(content_type)

    if not normalized_mime:
        effective_mime = default_mime
    elif normalized_mime in allowed_mimes:
        effective_mime = normalized_mime
    elif ext in TEXT_CODE_EXTENSIONS and normalized_mime in (
        "text/plain",
        "application/octet-stream",
    ):
        effective_mime = normalized_mime
    else:
        raise HTTPException(
            415,
            f"MIME-тип '{normalized_mime}' не допускается для файлов с расширением '{ext}'",
        )

    safe_name = sanitize_filename(display_name)
    return display_name, safe_name, file_type, effective_mime, ext


def validate_magic_bytes(extension: str, header: bytes) -> None:
    """Verify binary file signatures to block spoofed extensions (e.g. .exe renamed to .pdf)."""
    ext = extension.lower()
    if ext == ".pdf":
        if not header.startswith(b"%PDF-"):
            raise HTTPException(415, "Содержимое файла не соответствует формату PDF")
    elif ext == ".png":
        if not header.startswith(b"\x89PNG\r\n\x1a\n"):
            raise HTTPException(415, "Содержимое файла не соответствует формату PNG")
    elif ext in (".jpg", ".jpeg"):
        if not header.startswith(b"\xff\xd8\xff"):
            raise HTTPException(415, "Содержимое файла не соответствует формату JPEG")
    elif ext == ".webp":
        if len(header) < 12 or header[:4] != b"RIFF" or header[8:12] != b"WEBP":
            raise HTTPException(415, "Содержимое файла не соответствует формату WebP")
    elif ext in (".zip", ".docx", ".xlsx", ".pptx", ".odt"):
        if not header.startswith(_ZIP_SIGNATURES):
            raise HTTPException(
                415,
                f"Содержимое файла не соответствует формату {ext.lstrip('.').upper()}",
            )
    elif ext == ".7z":
        if not header.startswith(b"7z\xbc\xaf\x27\x1c"):
            raise HTTPException(415, "Содержимое файла не соответствует формату 7Z")
    elif ext == ".rar":
        if not header.startswith((b"Rar!\x1a\x07\x00", b"Rar!\x1a\x07\x01\x00")):
            raise HTTPException(415, "Содержимое файла не соответствует формату RAR")
    elif ext == ".gz":
        if not header.startswith(b"\x1f\x8b"):
            raise HTTPException(415, "Содержимое файла не соответствует формату GZIP")
    elif ext not in TEXT_CODE_EXTENSIONS:
        if header.startswith(_EXECUTABLE_SIGNATURES):
            raise HTTPException(415, "Загрузка исполняемых файлов запрещена")


def validate_file_size(size_bytes: int) -> None:
    if size_bytes <= 0:
        raise HTTPException(400, "Файл пустой")
    if size_bytes > MAX_FILE_SIZE_BYTES:
        raise HTTPException(413, "Размер файла превышает 25 МБ")


async def validate_and_spool_upload(upload: UploadFile) -> ValidatedUpload:
    """Validate an incoming FastAPI UploadFile in chunks without reading >25 MB into RAM.

    Caller MUST close the returned ValidatedUpload when done.
    """
    display_name, safe_name, file_type, effective_mime, ext = validate_file_metadata(
        upload.filename, upload.content_type
    )

    spool = tempfile.SpooledTemporaryFile(max_size=SPOOL_RAM_THRESHOLD_BYTES, mode="w+b")
    total_size = 0
    header_buf = bytearray()

    try:
        while True:
            chunk = await upload.read(READ_CHUNK_SIZE)
            if not chunk:
                break
            total_size += len(chunk)
            if total_size > MAX_FILE_SIZE_BYTES:
                raise HTTPException(413, "Размер файла превышает 25 МБ")
            if len(header_buf) < 32:
                needed = 32 - len(header_buf)
                header_buf.extend(chunk[:needed])
            spool.write(chunk)

        if total_size == 0:
            raise HTTPException(400, "Файл пустой")

        validate_magic_bytes(ext, bytes(header_buf))
        spool.seek(0)
        return ValidatedUpload(
            spool_file=spool,
            display_name=display_name,
            safe_filename=safe_name,
            extension=ext,
            size_bytes=total_size,
            mime_type=effective_mime,
            file_type=file_type,
        )
    except Exception:
        spool.close()
        raise
