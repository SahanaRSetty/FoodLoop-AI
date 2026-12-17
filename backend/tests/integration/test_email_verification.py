"""Integration tests for Phase 16 email verification, resend, rate limiting, and security."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.database.models import AuditEvent, EmailVerificationToken, User
from app.database.session import get_db
from app.main import create_app
from app.services.email import EmailDeliveryError

pytestmark = pytest.mark.integration


@pytest.fixture
async def verify_client(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[tuple[AsyncClient, AsyncSession, list[dict]]]:
    """AsyncClient bound to `foodloop_test` with captured mocked SMTP deliveries."""
    test_url = get_settings().database_url.set(database="foodloop_test")
    assert test_url.database == "foodloop_test"
    engine = create_async_engine(test_url, poolclass=NullPool)

    sent_emails: list[dict] = []

    async def _mock_send_email(
        *,
        to_email: str,
        full_name: str,
        verification_url: str,
        expires_hours: int,
    ) -> None:
        sent_emails.append(
            {
                "to_email": to_email,
                "full_name": full_name,
                "verification_url": verification_url,
                "expires_hours": expires_hours,
            }
        )

    monkeypatch.setattr("app.services.auth.send_verification_email", _mock_send_email)

    async with engine.connect() as conn:
        outer_tx = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)

        async def _override_get_db() -> AsyncIterator[AsyncSession]:
            yield session

        app = create_app()
        app.dependency_overrides[get_db] = _override_get_db
        transport = ASGITransport(app=app, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client, session, sent_emails

        await session.close()
        await outer_tx.rollback()
    await engine.dispose()


def _extract_token(verification_url: str) -> str:
    parsed = urlparse(verification_url)
    return parse_qs(parsed.query)["token"][0]


async def test_registration_verification_login_and_single_use_flow(
    verify_client: tuple[AsyncClient, AsyncSession, list[dict]],
) -> None:
    client, session, sent_emails = verify_client
    email = f"verify-{uuid.uuid4().hex[:8]}@example.test"

    # 1. Register -> starts unverified, verification email sent
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email.upper(), "full_name": "Verify Tester", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201, reg.text
    reg_body = reg.json()
    assert reg_body["email"] == email
    assert reg_body["email_verified"] is False
    assert reg_body["verification_required"] is True
    assert reg_body["verification_email_sent"] is True
    assert len(sent_emails) == 1

    raw_token = _extract_token(sent_emails[0]["verification_url"])
    user_id = uuid.UUID(reg_body["id"])

    # Database stores only SHA-256 hash, never plaintext token
    token_row = (
        await session.execute(select(EmailVerificationToken).where(EmailVerificationToken.user_id == user_id))
    ).scalar_one()
    assert token_row.token_hash != raw_token
    assert len(token_row.token_hash) == 64

    # 2. Unverified login is blocked (403 email_not_verified)
    blocked_login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert blocked_login.status_code == 403
    assert blocked_login.json()["error"]["code"] == "email_not_verified"

    # Unverified account cannot access authenticated endpoints even with a token
    forged_tok, _, _ = create_access_token(user_id, roles=["donor"])
    blocked_me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {forged_tok}"})
    assert blocked_me.status_code == 403
    assert blocked_me.json()["error"]["code"] == "email_not_verified"

    # 3. Invalid token rejected
    bad_verify = await client.post("/api/v1/auth/verify-email", json={"token": "invalid_token_value_12345"})
    assert bad_verify.status_code == 400
    assert bad_verify.json()["error"]["code"] == "invalid_verification_token"

    # 4. Valid token verifies user and records audit event without raw token
    ok_verify = await client.post("/api/v1/auth/verify-email", json={"token": raw_token})
    assert ok_verify.status_code == 200, ok_verify.text
    assert ok_verify.json()["verified"] is True

    # 5. Replaying same token is rejected (single-use)
    replay = await client.post("/api/v1/auth/verify-email", json={"token": raw_token})
    assert replay.status_code == 400
    assert replay.json()["error"]["code"] == "token_already_used"

    # 6. Login succeeds after verification and roles are not elevated
    login_ok = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert login_ok.status_code == 200
    access_token = login_ok.json()["access_token"]

    status_res = await client.get(
        "/api/v1/auth/verification-status",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert status_res.status_code == 200
    assert status_res.json()["email_verified"] is True

    me_res = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"})
    assert me_res.status_code == 200
    assert me_res.json()["email_verified"] is True
    assert me_res.json()["roles"] == ["donor"]

    audit_rows = (
        await session.execute(
            select(AuditEvent).where(
                AuditEvent.entity_type == "user",
                AuditEvent.entity_id == user_id,
                AuditEvent.action == "email_verified",
            )
        )
    ).scalars().all()
    assert len(audit_rows) == 1
    assert raw_token not in (audit_rows[0].reason or "")


async def test_expired_token_rejected(
    verify_client: tuple[AsyncClient, AsyncSession, list[dict]],
) -> None:
    client, session, sent_emails = verify_client
    email = f"expired-{uuid.uuid4().hex[:8]}@example.test"

    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Expired Tester", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    user_id = uuid.UUID(reg.json()["id"])
    raw_token = _extract_token(sent_emails[0]["verification_url"])

    token_row = (
        await session.execute(select(EmailVerificationToken).where(EmailVerificationToken.user_id == user_id))
    ).scalar_one()
    token_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    await session.flush()

    res = await client.post("/api/v1/auth/verify-email", json={"token": raw_token})
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "token_expired"


async def test_resend_invalidates_previous_token_prevents_enumeration_and_rate_limits(
    verify_client: tuple[AsyncClient, AsyncSession, list[dict]],
) -> None:
    client, _, sent_emails = verify_client
    email = f"resend-{uuid.uuid4().hex[:8]}@example.test"

    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Resend Tester", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    first_token = _extract_token(sent_emails[0]["verification_url"])

    # Unknown email returns generic 200 (no account enumeration)
    unknown_resend = await client.post(
        "/api/v1/auth/resend-verification",
        json={"email": f"unknown-{uuid.uuid4().hex[:8]}@example.test"},
    )
    assert unknown_resend.status_code == 200
    assert unknown_resend.json()["email_sent"] is True

    # Resend for unverified user (with uppercase email to test normalization)
    resend_res = await client.post(
        "/api/v1/auth/resend-verification",
        json={"email": email.upper()},
    )
    assert resend_res.status_code == 200
    assert len(sent_emails) == 2
    second_token = _extract_token(sent_emails[1]["verification_url"])
    assert second_token != first_token

    # Immediate second resend hits cooldown rate limit (429)
    cooldown_res = await client.post(
        "/api/v1/auth/resend-verification",
        json={"email": email},
    )
    assert cooldown_res.status_code == 429

    # Previous token is revoked and rejected
    old_try = await client.post("/api/v1/auth/verify-email", json={"token": first_token})
    assert old_try.status_code == 400
    assert old_try.json()["error"]["code"] == "token_revoked"

    # Latest token succeeds
    new_try = await client.post("/api/v1/auth/verify-email", json={"token": second_token})
    assert new_try.status_code == 200
    assert new_try.json()["verified"] is True


async def test_smtp_failure_reports_delivery_failure_safely(
    verify_client: tuple[AsyncClient, AsyncSession, list[dict]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _, _ = verify_client

    async def _broken_smtp(**kwargs) -> None:
        raise EmailDeliveryError("SMTP server down")

    monkeypatch.setattr("app.services.auth.send_verification_email", _broken_smtp)

    email = f"smtp-fail-{uuid.uuid4().hex[:8]}@example.test"
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "SMTP Fail User", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    assert reg.json()["verification_email_sent"] is False
    assert reg.json()["verification_required"] is True

    resend = await client.post("/api/v1/auth/resend-verification", json={"email": email})
    assert resend.status_code == 503
    assert resend.json()["error"]["code"] == "email_delivery_failed"


async def test_existing_verified_user_login_compatibility(
    verify_client: tuple[AsyncClient, AsyncSession, list[dict]],
) -> None:
    client, session, _ = verify_client
    email = f"legacy-{uuid.uuid4().hex[:8]}@example.test"
    user = User(
        email=email,
        password_hash=hash_password("StrongPassword123!"),
        full_name="Existing Verified User",
        is_active=True,
        is_verified=True,
        email_verified=True,
        email_verified_at=datetime.now(timezone.utc),
    )
    session.add(user)
    await session.flush()

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    assert "access_token" in login.json()
