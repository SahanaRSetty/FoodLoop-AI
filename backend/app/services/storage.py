"""Private file storage abstraction, signature validation, and path-safe local backend."""

from __future__ import annotations

import hashlib
import os
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Protocol

from app.core.config import get_settings
from app.core.errors import BadRequestError, NotFoundError

_SAFE_KEY_RE = re.compile(r"^[a-z0-9][a-z0-9/_-]{0,230}\.[a-z0-9]{2,8}$")
_SAFE_FILENAME_CHARS_RE = re.compile(r"[^A-Za-z0-9._-]+")

_EXT_TO_MIME: dict[str, str] = {
    "pdf": "application/pdf",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
}

_MIME_TO_DEFAULT_EXT: dict[str, str] = {
    "application/pdf": "pdf",
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


@dataclass(frozen=True)
class StoredFileMetadata:
    storage_key: str
    file_size_bytes: int
    sha256_checksum: str


class StorageBackend(Protocol):
    """Abstract storage interface so object-storage providers can be plugged in later."""

    def save(self, storage_key: str, data: bytes) -> StoredFileMetadata: ...
    def read(self, storage_key: str) -> bytes: ...
    def delete(self, storage_key: str) -> bool: ...
    def exists(self, storage_key: str) -> bool: ...


class LocalPrivateStorage:
    """Private local filesystem storage rooted outside publicly served web directories."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir.resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_safe_path(self, storage_key: str) -> Path:
        if not storage_key or "\\" in storage_key or ".." in storage_key or not _SAFE_KEY_RE.match(storage_key):
            raise BadRequestError("Invalid attachment storage key", code="invalid_storage_key")
        candidate = (self.root_dir / storage_key).resolve()
        if not candidate.is_relative_to(self.root_dir) or candidate == self.root_dir:
            raise BadRequestError("Invalid attachment storage path", code="invalid_storage_key")
        return candidate

    def save(self, storage_key: str, data: bytes) -> StoredFileMetadata:
        target = self._resolve_safe_path(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
        try:
            with open(tmp_path, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, target)
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
        checksum = hashlib.sha256(data).hexdigest()
        return StoredFileMetadata(
            storage_key=storage_key,
            file_size_bytes=len(data),
            sha256_checksum=checksum,
        )

    def read(self, storage_key: str) -> bytes:
        target = self._resolve_safe_path(storage_key)
        if not target.is_file():
            raise NotFoundError("Attachment file not found in storage")
        return target.read_bytes()

    def delete(self, storage_key: str) -> bool:
        target = self._resolve_safe_path(storage_key)
        if not target.is_file():
            return False
        target.unlink()
        return True

    def exists(self, storage_key: str) -> bool:
        target = self._resolve_safe_path(storage_key)
        return target.is_file()


def get_storage_backend() -> LocalPrivateStorage:
    settings = get_settings()
    return LocalPrivateStorage(settings.upload_path)


def sanitize_filename(raw_name: str | None, *, default_ext: str) -> str:
    """Strip directory traversal/control chars and produce a safe display filename."""
    if not raw_name:
        return f"attachment.{default_ext}"
    # Handle both POSIX and Windows separators regardless of host OS
    base = PureWindowsPath(PurePosixPath(raw_name).name).name
    cleaned = _SAFE_FILENAME_CHARS_RE.sub("_", base).strip("._")
    if not cleaned:
        return f"attachment.{default_ext}"
    return cleaned[:180]


def detect_signature_mime(data: bytes) -> str | None:
    """Detect supported file MIME type strictly from magic-byte signatures."""
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def validate_upload_bytes(
    *,
    data: bytes,
    raw_filename: str | None,
    declared_content_type: str | None,
) -> tuple[str, str, str]:
    """Validate non-empty size, allowed MIME, extension, and magic-byte signature.

    Returns (sanitized_filename, verified_mime_type, file_extension).
    """
    settings = get_settings()
    if not data:
        raise BadRequestError("Uploaded file is empty", code="empty_file")
    if len(data) > settings.max_upload_bytes:
        raise BadRequestError(
            f"Uploaded file exceeds maximum allowed size of {settings.max_upload_mb} MB",
            code="file_too_large",
        )

    detected_mime = detect_signature_mime(data)
    if detected_mime is None or detected_mime not in settings.allowed_attachment_types_list:
        raise BadRequestError(
            "Unsupported or invalid file format. Allowed formats: PDF, JPEG, PNG, WebP.",
            code="unsupported_file_type",
        )

    declared = (declared_content_type or "").split(";", 1)[0].strip().lower()
    if declared and declared != "application/octet-stream":
        if declared != detected_mime:
            raise BadRequestError(
                "Declared Content-Type does not match actual file signature",
                code="file_signature_mismatch",
            )

    base = PureWindowsPath(PurePosixPath(raw_filename or "").name).name
    ext = Path(base).suffix.lstrip(".").lower()
    if ext:
        expected_mime = _EXT_TO_MIME.get(ext)
        if expected_mime is None or expected_mime != detected_mime:
            raise BadRequestError(
                "File extension does not match actual file signature",
                code="file_signature_mismatch",
            )
    else:
        ext = _MIME_TO_DEFAULT_EXT[detected_mime]

    safe_name = sanitize_filename(raw_filename, default_ext=ext)
    return safe_name, detected_mime, ext


def generate_storage_key(category: str, ext: str) -> str:
    """Generate an opaque UUID-based storage key independent of user input."""
    now = datetime.now(timezone.utc)
    safe_cat = re.sub(r"[^a-z0-9_]", "_", category.lower())
    return f"{safe_cat}/{now.year:04d}/{now.month:02d}/{uuid.uuid4().hex}.{ext}"
