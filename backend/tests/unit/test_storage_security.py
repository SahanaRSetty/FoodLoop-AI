"""Unit tests for private storage, magic-byte validation, and path-traversal protection."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from app.core.errors import BadRequestError
from app.services.storage import (
    LocalPrivateStorage,
    generate_storage_key,
    sanitize_filename,
    validate_upload_bytes,
)

PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
PNG_BYTES = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
WEBP_BYTES = b"RIFF\x24\x00\x00\x00WEBP"


def test_validate_supported_signatures() -> None:
    name, mime, ext = validate_upload_bytes(
        data=PDF_BYTES,
        raw_filename="../../report.pdf",
        declared_content_type="application/pdf",
    )
    assert name == "report.pdf"
    assert mime == "application/pdf"
    assert ext == "pdf"

    for data, fname, ctype, expected_mime in [
        (JPEG_BYTES, "photo.jpg", "image/jpeg", "image/jpeg"),
        (PNG_BYTES, "img.png", "image/png", "image/png"),
        (WEBP_BYTES, "pic.webp", "image/webp", "image/webp"),
    ]:
        _, m, _ = validate_upload_bytes(data=data, raw_filename=fname, declared_content_type=ctype)
        assert m == expected_mime


def test_reject_invalid_empty_oversized_and_mismatched_files() -> None:
    with pytest.raises(BadRequestError) as exc:
        validate_upload_bytes(data=b"", raw_filename="empty.pdf", declared_content_type="application/pdf")
    assert exc.value.code == "empty_file"

    with pytest.raises(BadRequestError) as exc2:
        validate_upload_bytes(
            data=b"MZ\x90\x00executable",
            raw_filename="payload.exe",
            declared_content_type="application/octet-stream",
        )
    assert exc2.value.code == "unsupported_file_type"

    with pytest.raises(BadRequestError) as exc3:
        validate_upload_bytes(
            data=b"<html><script>alert(1)</script></html>",
            raw_filename="page.html",
            declared_content_type="text/html",
        )
    assert exc3.value.code == "unsupported_file_type"

    with pytest.raises(BadRequestError) as exc4:
        validate_upload_bytes(
            data=PNG_BYTES,
            raw_filename="fake.pdf",
            declared_content_type="application/pdf",
        )
    assert exc4.value.code == "file_signature_mismatch"

    with pytest.raises(BadRequestError) as exc5:
        validate_upload_bytes(
            data=b"%PDF-" + b"x" * (10 * 1024 * 1024 + 10),
            raw_filename="huge.pdf",
            declared_content_type="application/pdf",
        )
    assert exc5.value.code == "file_too_large"


def test_local_storage_blocks_path_traversal_and_computes_sha256(tmp_path: Path) -> None:
    storage = LocalPrivateStorage(tmp_path)
    for bad_key in ("../escape.pdf", "..\\escape.pdf", "/etc/passwd", "a/../../b.pdf"):
        with pytest.raises(BadRequestError):
            storage.save(bad_key, PDF_BYTES)

    key1 = generate_storage_key("safety_document", "pdf")
    key2 = generate_storage_key("safety_document", "pdf")
    assert key1 != key2

    meta = storage.save(key1, PDF_BYTES)
    assert meta.file_size_bytes == len(PDF_BYTES)
    assert meta.sha256_checksum == hashlib.sha256(PDF_BYTES).hexdigest()
    assert storage.exists(key1) is True
    assert storage.read(key1) == PDF_BYTES
    assert storage.delete(key1) is True
    assert storage.exists(key1) is False


def test_sanitize_filename() -> None:
    assert sanitize_filename("..\\..\\evil<script>.pdf", default_ext="pdf") == "evil_script_.pdf"
