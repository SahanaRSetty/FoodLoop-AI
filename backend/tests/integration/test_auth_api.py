"""Integration tests for authentication, JWT, RBAC, and organisation-level access control.

All database operations target `foodloop_test` inside a rolled-back outer transaction.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.security import create_access_token
from app.database.models import Role, User, UserPlatformRole
from app.database.session import get_db
from app.main import create_app

pytestmark = pytest.mark.integration


@pytest.fixture
async def api_db() -> AsyncIterator[tuple[AsyncClient, AsyncSession]]:
    """Provide an AsyncClient wired to a rolled-back `foodloop_test` session."""
    test_url = get_settings().database_url.set(database="foodloop_test")
    assert test_url.database == "foodloop_test"
    engine = create_async_engine(test_url, poolclass=NullPool)

    async with engine.connect() as conn:
        outer_tx = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)

        async def _override_get_db() -> AsyncIterator[AsyncSession]:
            yield session

        app = create_app()
        app.dependency_overrides[get_db] = _override_get_db
        transport = ASGITransport(app=app, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client, session

        await session.close()
        await outer_tx.rollback()
    await engine.dispose()


async def test_register_login_me_and_logout(api_db: tuple[AsyncClient, AsyncSession]) -> None:
    client, _ = api_db
    email = f"alice-{uuid.uuid4().hex[:8]}@example.test"

    # Successful registration
    reg_res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Alice Donor", "password": "StrongPassword123!"},
    )
    assert reg_res.status_code == 201, reg_res.text
    body = reg_res.json()
    assert body["email"] == email
    assert "password_hash" not in body
    assert "password" not in body
    assert "donor" in body["roles"]

    # Duplicate email -> 409
    dup_res = await client.post(
        "/api/v1/auth/register",
        json={"email": email.upper(), "full_name": "Alice Two", "password": "StrongPassword123!"},
    )
    assert dup_res.status_code == 409

    # Invalid registration input -> 422
    bad_res = await client.post(
        "/api/v1/auth/register",
        json={"email": "not-an-email", "full_name": " ", "password": "short"},
    )
    assert bad_res.status_code == 422

    # Unverified login -> 403 email_not_verified
    unverified_login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert unverified_login.status_code == 403
    assert unverified_login.json()["error"]["code"] == "email_not_verified"

    # Verify user for remaining login/logout/me checks
    user_row = (await api_db[1].execute(select(User).where(User.email == email))).scalar_one()
    user_row.email_verified = True
    await api_db[1].flush()

    # Incorrect password -> 401
    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # Successful login -> 200
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]

    # Protected endpoint without token -> 401
    unauth = await client.get("/api/v1/auth/me")
    assert unauth.status_code == 401

    # Protected endpoint with valid token -> 200
    me_res = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["email"] == email

    # Logout revokes token -> subsequent /me returns 401
    logout_res = await client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert logout_res.status_code == 200

    revoked_res = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert revoked_res.status_code == 401


async def test_expired_jwt_and_disabled_user(api_db: tuple[AsyncClient, AsyncSession]) -> None:
    client, session = api_db
    email = f"disabled-{uuid.uuid4().hex[:8]}@example.test"
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Disabled User", "password": "StrongPassword123!"},
    )
    user_id = uuid.UUID(reg.json()["id"])

    # Expired token -> 401
    expired_token, _, _ = create_access_token(user_id, expires_delta=timedelta(seconds=-10))
    exp_res = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_token}"})
    assert exp_res.status_code == 401

    # Disable user -> 403 on login and protected route
    user = (await session.execute(select(User).where(User.id == user_id))).scalar_one()
    user.is_active = False
    await session.flush()

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert login_res.status_code == 403

    valid_token, _, _ = create_access_token(user_id)
    me_res = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {valid_token}"})
    assert me_res.status_code == 403


async def test_org_access_and_role_authorization(api_db: tuple[AsyncClient, AsyncSession]) -> None:
    client, session = api_db

    # Register two separate users
    r1 = await client.post(
        "/api/v1/auth/register",
        json={"email": f"u1-{uuid.uuid4().hex[:6]}@example.test", "full_name": "User One", "password": "Password123!"},
    )
    r2 = await client.post(
        "/api/v1/auth/register",
        json={"email": f"u2-{uuid.uuid4().hex[:6]}@example.test", "full_name": "User Two", "password": "Password123!"},
    )
    for uid_str in (r1.json()["id"], r2.json()["id"]):
        u = (await session.execute(select(User).where(User.id == uuid.UUID(uid_str)))).scalar_one()
        u.email_verified = True
    await session.flush()
    t1, _, _ = create_access_token(r1.json()["id"], roles=["donor"])
    t2, _, _ = create_access_token(r2.json()["id"], roles=["donor"])

    # User 1 creates an organisation
    org_res = await client.post(
        "/api/v1/organisations",
        headers={"Authorization": f"Bearer {t1}"},
        json={"name": "User One Bakery", "org_type": "donor"},
    )
    assert org_res.status_code == 201
    org_id = org_res.json()["id"]

    # User 2 cannot access User 1's organisation -> 403
    forbidden_res = await client.get(
        f"/api/v1/organisations/{org_id}",
        headers={"Authorization": f"Bearer {t2}"},
    )
    assert forbidden_res.status_code == 403

    # User 2 without human_reviewer role cannot review safety assessments -> 403
    review_res = await client.post(
        f"/api/v1/safety-assessments/{uuid.uuid4()}/reviews",
        headers={"Authorization": f"Bearer {t2}"},
        json={"decision": "approved", "rationale": "Attempt"},
    )
    assert review_res.status_code == 403

    # Grant human_reviewer to User 2 -> passes role dependency (reaches 404 for unknown assessment)
    hr_role = (await session.execute(select(Role).where(Role.name == "human_reviewer"))).scalar_one()
    session.add(UserPlatformRole(user_id=uuid.UUID(r2.json()["id"]), role_id=hr_role.id, is_active=True))
    await session.flush()

    hr_res = await client.post(
        f"/api/v1/safety-assessments/{uuid.uuid4()}/reviews",
        headers={"Authorization": f"Bearer {t2}"},
        json={"decision": "approved", "rationale": "Valid role check"},
    )
    assert hr_res.status_code == 404
