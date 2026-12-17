"""Integration tests for NGO directory listing, include_unverified, and verification gating."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.database.models import User
from app.database.session import get_db
from app.main import create_app

pytestmark = pytest.mark.integration


@pytest.fixture
async def ngo_client() -> AsyncIterator[tuple[AsyncClient, AsyncSession]]:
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


@pytest.mark.asyncio
async def test_ngo_listing_respects_include_unverified_and_returns_org_metadata(
    ngo_client: tuple[AsyncClient, AsyncSession],
) -> None:
    client, _ = ngo_client
    suffix = uuid.uuid4().hex[:8]
    email = f"ngo-owner-{suffix}@example.com"

    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "NGO Owner", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    user_row = (await ngo_client[1].execute(select(User).where(User.id == uuid.UUID(reg.json()["id"])))).scalar_one()
    user_row.email_verified = True
    await ngo_client[1].flush()
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    tok = login.json()["access_token"]

    org_res = await client.post(
        "/api/v1/organisations",
        headers={"Authorization": f"Bearer {tok}"},
        json={"name": f"Test NGO {suffix}", "org_type": "ngo"},
    )
    assert org_res.status_code == 201
    org_id = org_res.json()["id"]

    ngo_res = await client.post(
        "/api/v1/ngos",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "organisation_id": org_id,
            "ngo_type": "food_bank",
            "beneficiaries_served_daily": 100,
        },
    )
    assert ngo_res.status_code == 201
    ngo_id = ngo_res.json()["id"]
    assert ngo_res.json()["is_verified"] is False
    assert ngo_res.json()["organisation_name"] == f"Test NGO {suffix}"

    # Default listing (is_verified=True) excludes unverified NGO
    verified_only = await client.get(
        "/api/v1/ngos",
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert verified_only.status_code == 200
    assert all(item["id"] != ngo_id for item in verified_only.json()["items"])

    # include_unverified=true includes the pending NGO
    all_ngos = await client.get(
        "/api/v1/ngos?include_unverified=true",
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert all_ngos.status_code == 200
    matched = [item for item in all_ngos.json()["items"] if item["id"] == ngo_id]
    assert len(matched) == 1
    assert matched[0]["organisation_name"] == f"Test NGO {suffix}"
    assert matched[0]["is_verified"] is False
