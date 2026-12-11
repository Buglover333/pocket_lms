"""Unified file upload validation: size limit (25 MB), extension/MIME allowlist,
magic-byte & OOXML archive verification, filename sanitization, and safe download headers.
"""

from __future__ import annotations

import asyncio
import re
import tempfile
import urllib.parse
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import IO, Literal

from fastapi import HTTPException, UploadFile

MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024
READ_CHUNK_SIZE = 1024 * 1024
SPOOL_RAM_THRESHOLD_BYTES = 2 * 1024 * 1024
HEADER_INSPECT_BYTES = 512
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

# OOXML / OpenDocument containers: (required_entry, required_prefix_or_none)
OOXML_ARCHIVE_SPECS: dict[str, tuple[str, str | None]] = {
    ".docx": ("[Content_Types].xml", "word/"),
    ".xlsx": ("[Content_Types].xml", "xl/"),
    ".pptx": ("[Content_Types].xml", "ppt/"),
    ".odt": ("mimetype", None),
}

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
_OLE2_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
# PE (Windows MZ), ELF (Linux), Mach-O 32/64/Fat (macOS)
_EXECUTABLE_SIGNATURES = (
    b"MZ",
    b"\x7fELF",
    b"\xfe\xed\xfa\xce",
    b"\xfe\xed\xfa\xcf",
    b"\xce\xfa\xed\xfe",
    b"\xcf\xfa\xed\xfe",
    b"\xca\xfe\xba\xbe",
)

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_UNSAFE_KEY_CHARS_RE = re.compile(r"[^A-Za-z0-9._-]+")


@dataclass
class ValidatedUpload:
    """Validated file ready to upload to S3 (validates UploadFile.file in-place without extra copy)."""

    spool_file: IO[bytes]
    display_name: str
    safe_filename: str
    extension: str
    size_bytes: int
    mime_type: str
    file_type: FileCategory
    _owns_file: bool = False

    def close(self) -> None:
        if self._owns_file:
            self.spool_file.close()


def normalize_mime_type(mime_type: str | None) -> str:
    if not mime_type:
        return ""
    return mime_type.split(";", 1)[0].strip().lower()


def extract_extension(filename: str | None) -> str:
    cleaned = clean_display_filename(filename or "")
    return PurePosixPath(cleaned).suffix.lower()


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
        if len(suffix) >= MAX_DISPLAY_FILENAME_LENGTH:
            base = base[:MAX_DISPLAY_FILENAME_LENGTH]
        else:
            stem = base[: MAX_DISPLAY_FILENAME_LENGTH - len(suffix)]
            base = f"{stem}{suffix}"
    return base


def sanitize_filename(filename: str, max_length: int = MAX_S3_FILENAME_LENGTH) -> str:
    """Produce an S3-key-safe filename free of paths, slashes, and control characters."""
    display = clean_display_filename(filename)
    path = PurePosixPath(display)
    ext = re.sub(r"[^a-z0-9.]", "", path.suffix.lower())
    if len(ext) >= max_length:
        ext = ext[: max(0, max_length - 4)]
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
    """Verify file signatures and reject executables/spoofed formats."""
    ext = extension.lower()
    if header.startswith(_EXECUTABLE_SIGNATURES):
        raise HTTPException(415, "Загрузка исполняемых файлов запрещена")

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
    elif ext == ".rtf":
        if not header.startswith(b"{\\rtf"):
            raise HTTPException(415, "Содержимое файла не соответствует формату RTF")
    elif ext in (".doc", ".xls", ".ppt"):
        if not header.startswith(_OLE2_SIGNATURE):
            raise HTTPException(
                415,
                f"Содержимое файла не соответствует формату {ext.lstrip('.').upper()}",
            )
    elif ext in OOXML_ARCHIVE_SPECS:
        # Reject empty ZIP (PK\x05\x06) and spanned ZIP (PK\x07\x08); require local file header PK\x03\x04.
        if not header.startswith(b"PK\x03\x04"):
            raise HTTPException(
                415,
                f"Содержимое файла не соответствует формату {ext.lstrip('.').upper()}",
            )
    elif ext == ".zip":
        if not header.startswith(_ZIP_SIGNATURES):
            raise HTTPException(415, "Содержимое файла не соответствует формату ZIP")
    elif ext == ".7z":
        if not header.startswith(b"7z\xbc\xaf\x27\x1c"):
            raise HTTPException(415, "Содержимое файла не соответствует формату 7Z")
    elif ext == ".rar":
        if not header.startswith((b"Rar!\x1a\x07\x00", b"Rar!\x1a\x07\x01\x00")):
            raise HTTPException(415, "Содержимое файла не соответствует формату RAR")
    elif ext == ".gz":
        if not header.startswith(b"\x1f\x8b"):
            raise HTTPException(415, "Содержимое файла не соответствует формату GZIP")

    if ext in TEXT_CODE_EXTENSIONS and b"\x00" in header:
        raise HTTPException(
            415,
            f"Текстовый файл формата {ext} содержит недопустимые бинарные байты",
        )


def validate_ooxml_archive(extension: str, file_obj: IO[bytes]) -> None:
    """Inspect OOXML/ODT ZIP central directory without extracting any entries."""
    ext = extension.lower()
    spec = OOXML_ARCHIVE_SPECS.get(ext)
    if spec is None:
        return
    required_entry, required_prefix = spec
    try:
        file_obj.seek(0)
        with zipfile.ZipFile(file_obj, mode="r") as archive:
            names = set(archive.namelist())
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        raise HTTPException(
            415,
            f"Повреждённый или некорректный архив формата {ext.lstrip('.').upper()}",
        ) from exc
    finally:
        file_obj.seek(0)

    if required_entry not in names:
        raise HTTPException(
            415,
            f"Содержимое архива не соответствует формату {ext.lstrip('.').upper()}",
        )
    if required_prefix is not None and not any(
        name.startswith(required_prefix) for name in names
    ):
        raise HTTPException(
            415,
            f"Содержимое архива не соответствует формату {ext.lstrip('.').upper()}",
        )


def validate_file_size(size_bytes: int) -> None:
    if size_bytes <= 0:
        raise HTTPException(400, "Файл пустой")
    if size_bytes > MAX_FILE_SIZE_BYTES:
        raise HTTPException(413, "Размер файла превышает 25 МБ")


def _validate_existing_file_sync(file_obj: IO[bytes], ext: str) -> int:
    """Validate UploadFile.file in-place in a worker thread without creating a second copy."""
    file_obj.seek(0)
    total_size = 0
    header_buf = bytearray()

    while True:
        chunk = file_obj.read(READ_CHUNK_SIZE)
        if not chunk:
            break
        total_size += len(chunk)
        if total_size > MAX_FILE_SIZE_BYTES:
            raise HTTPException(413, "Размер файла превышает 25 МБ")
        if len(header_buf) < HEADER_INSPECT_BYTES:
            needed = HEADER_INSPECT_BYTES - len(header_buf)
            header_buf.extend(chunk[:needed])

    if total_size == 0:
        raise HTTPException(400, "Файл пустой")

    validate_magic_bytes(ext, bytes(header_buf))
    if ext in OOXML_ARCHIVE_SPECS:
        validate_ooxml_archive(ext, file_obj)
    file_obj.seek(0)
    return total_size


async def validate_and_spool_upload(upload: UploadFile) -> ValidatedUpload:
    """Validate an incoming UploadFile without duplicating its buffer on disk.

    Real FastAPI UploadFile objects already have an underlying SpooledTemporaryFile
    (`upload.file`), which is validated in-place in a worker thread.
    """
    display_name, safe_name, file_type, effective_mime, ext = validate_file_metadata(
        upload.filename, upload.content_type
    )

    backing_file = getattr(upload, "file", None)
    if backing_file is not None:
        total_size = await asyncio.to_thread(
            _validate_existing_file_sync, backing_file, ext
        )
        return ValidatedUpload(
            spool_file=backing_file,
            display_name=display_name,
            safe_filename=safe_name,
            extension=ext,
            size_bytes=total_size,
            mime_type=effective_mime,
            file_type=file_type,
            _owns_file=False,
        )

    # Fallback for async-only stream mocks without a backing file object.
    spool = tempfile.SpooledTemporaryFile(
        max_size=SPOOL_RAM_THRESHOLD_BYTES, mode="w+b"
    )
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
            if len(header_buf) < HEADER_INSPECT_BYTES:
                needed = HEADER_INSPECT_BYTES - len(header_buf)
                header_buf.extend(chunk[:needed])
            spool.write(chunk)

        if total_size == 0:
            raise HTTPException(400, "Файл пустой")

        validate_magic_bytes(ext, bytes(header_buf))
        if ext in OOXML_ARCHIVE_SPECS:
            await asyncio.to_thread(validate_ooxml_archive, ext, spool)
        spool.seek(0)
        return ValidatedUpload(
            spool_file=spool,
            display_name=display_name,
            safe_filename=safe_name,
            extension=ext,
            size_bytes=total_size,
            mime_type=effective_mime,
            file_type=file_type,
            _owns_file=True,
        )
    except Exception:
        spool.close()
        raise
