"""Unit tests for Argon2 password hashing and JWT token handling."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest

from app.core.errors import UnauthorizedError
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_argon2_password_hashing_and_verification() -> None:
    plain = "SuperSecretPass!2026"
    hashed = hash_password(plain)
    assert hashed != plain
    assert hashed.startswith("$argon2")
    assert verify_password(plain, hashed) is True
    assert verify_password("WrongPassword!", hashed) is False


def test_jwt_create_and_decode() -> None:
    uid = uuid.uuid4()
    token, jti, expires_in = create_access_token(uid, roles=["donor", "human_reviewer"])
    assert expires_in > 0
    payload = decode_access_token(token)
    assert payload["sub"] == str(uid)
    assert payload["jti"] == jti
    assert payload["type"] == "access"
    assert set(payload["roles"]) == {"donor", "human_reviewer"}


def test_jwt_expired_and_invalid_tokens() -> None:
    uid = uuid.uuid4()
    expired_token, _, _ = create_access_token(uid, expires_delta=timedelta(seconds=-5))
    with pytest.raises(UnauthorizedError, match="expired"):
        decode_access_token(expired_token)

    with pytest.raises(UnauthorizedError, match="Invalid"):
        decode_access_token("not.a.valid.jwt")


def test_attachment_and_evidence_path_traversal_rejected() -> None:
    from datetime import datetime, timezone
    from decimal import Decimal

    from pydantic import ValidationError

    from app.schemas.safety import SafetyEvidenceCreate
    from app.schemas.verification import DeliveryConfirmationCreate

    with pytest.raises(ValidationError, match="traversal"):
        SafetyEvidenceCreate(evidence_type="document", file_path="../secrets/.env")

    with pytest.raises(ValidationError, match="traversal"):
        DeliveryConfirmationCreate(
            donation_id=uuid.uuid4(),
            ngo_profile_id=uuid.uuid4(),
            received_weight_kg=Decimal("5.0"),
            attachment_references=["..\\etc\\passwd"],
            confirmed_at=datetime.now(timezone.utc),
        )


@pytest.mark.asyncio
async def test_security_headers_and_auth_no_store() -> None:
    from httpx import ASGITransport, AsyncClient

    from app.main import create_app

    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        health = await client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.headers["X-Content-Type-Options"] == "nosniff"
        assert health.headers["X-Frame-Options"] == "DENY"
        assert health.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert "X-Request-ID" in health.headers

        auth_res = await client.post("/api/v1/auth/login", json={})
        assert auth_res.headers.get("Cache-Control") == "no-store"
