"""Integration tests for Phase 12 Impact Analytics, Reporting, Access Control, and Agent."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.security import create_access_token
from app.database.models import FoodCategory, Role, TransportPartner, User, UserPlatformRole
from app.database.session import get_db
from app.main import create_app

pytestmark = pytest.mark.integration


@pytest.fixture
async def p12_client() -> AsyncIterator[tuple[AsyncClient, AsyncSession]]:
    test_url = get_settings().database_url.set(database="foodloop_test")
    assert test_url.database == "foodloop_test"
    engine = create_async_engine(test_url, poolclass=NullPool)

    async with engine.connect() as conn:
        outer_tx = await conn.begin()
        session = AsyncSession(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)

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


async def _make_user(
    client: AsyncClient, session: AsyncSession, prefix: str, roles: tuple[str, ...] = ()
) -> tuple[str, uuid.UUID]:
    email = f"{prefix}-{uuid.uuid4().hex[:8]}@example.test"
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": f"Test {prefix}", "password": "StrongPassword123!"},
    )
    assert res.status_code == 201
    uid = uuid.UUID(res.json()["id"])
    user_row = (await session.execute(select(User).where(User.id == uid))).scalar_one()
    user_row.email_verified = True
    for rname in roles:
        role = (await session.execute(select(Role).where(Role.name == rname))).scalar_one()
        session.add(UserPlatformRole(user_id=uid, role_id=role.id, is_active=True))
    await session.flush()
    tok, _, _ = create_access_token(uid, roles=["donor", *roles])
    return tok, uid


async def test_phase12_impact_analytics_separation_filtering_csv_and_agent(
    p12_client: tuple[AsyncClient, AsyncSession],
) -> None:
    client, session = p12_client
    donor_tok, _ = await _make_user(client, session, "p12_donor")
    admin_tok, _ = await _make_user(
        client,
        session,
        "p12_admin",
        roles=("admin", "operator", "human_reviewer", "logistics_coordinator", "verifier"),
    )

    # 1. With no assumption sets, verified_meals_supported must be None and data_limitations non-empty
    empty_sum = await client.get("/api/v1/impact/summary", headers={"Authorization": f"Bearer {donor_tok}"})
    assert empty_sum.status_code == 200
    assert empty_sum.json()["verified_distributions"]["verified_meals_supported"] is None
    assert len(empty_sum.json()["data_limitations"]) >= 1

    # 2. Create an assumption set with cited source
    aset_res = await client.post(
        "/api/v1/impact/assumption-sets",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "version_code": f"v1-{uuid.uuid4().hex[:6]}",
            "name": "FAO/WRAP Standard",
            "source_citation": "FAO & WRAP Food Waste Conversion Factors",
            "kg_per_meal": "0.500",
            "co2e_kg_per_kg_food": "2.500",
            "water_liters_per_kg_food": "1000.00",
        },
    )
    assert aset_res.status_code == 201
    aset_id = aset_res.json()["id"]

    # Create donor org, NGO org, donation, and simulated assignment
    org_res = await client.post(
        "/api/v1/organisations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={"name": "Impact Donor", "org_type": "donor"},
    )
    org_id = org_res.json()["id"]
    loc_res = await client.post(
        f"/api/v1/organisations/{org_id}/locations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={
            "label": "Main",
            "address_line_1": "10 Impact St",
            "city": "San Francisco",
            "latitude": "37.774900",
            "longitude": "-122.419400",
        },
    )
    loc_id = loc_res.json()["id"]

    ngo_org_res = await client.post(
        "/api/v1/organisations",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"name": "Impact NGO", "org_type": "ngo"},
    )
    ngo_org_id = ngo_org_res.json()["id"]
    ngo_res = await client.post(
        "/api/v1/ngos",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"organisation_id": ngo_org_id, "ngo_type": "food_bank"},
    )
    ngo_id = ngo_res.json()["id"]

    cat = (await session.execute(select(FoodCategory).limit(1))).scalar_one()
    now = datetime.now(timezone.utc)
    don_res = await client.post(
        "/api/v1/donations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={
            "donor_organisation_id": org_id,
            "pickup_location_id": loc_id,
            "title": "Impact Produce",
            "pickup_window_start": (now + timedelta(hours=1)).isoformat(),
            "pickup_window_end": (now + timedelta(hours=4)).isoformat(),
            "items": [
                {
                    "food_category_id": str(cat.id),
                    "name": "Apples",
                    "quantity": "40.00",
                    "unit": "kg",
                    "estimated_weight_kg": "40.00",
                    "storage_requirement": "ambient",
                }
            ],
        },
    )
    donation_id = don_res.json()["id"]

    # Simulated assignment -> simulated delivery must NOT count toward verified metrics
    sim_partner = TransportPartner(name="Sim Partner", is_demo=True, is_active=True)
    session.add(sim_partner)
    await session.flush()
    assign_res = await client.post(
        "/api/v1/logistics/assignments",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"donation_id": donation_id, "partner_id": str(sim_partner.id), "execution_mode": "simulation"},
    )
    assign_id = assign_res.json()["id"]

    verif_res = await client.post(
        "/api/v1/verifications",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"donation_id": donation_id, "assignment_id": assign_id, "verified_weight_kg": "40.00"},
    )
    verif_id = verif_res.json()["id"]
    await client.post(
        f"/api/v1/verifications/{verif_id}/review",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"status": "verified", "verified_weight_kg": "40.00", "ngo_profile_id": ngo_id},
    )

    # 3. Compute estimate twice -> idempotent (no duplicate estimate)
    e1 = await client.post(
        "/api/v1/impact/estimates",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"donation_id": donation_id, "assumption_set_id": aset_id},
    )
    e2 = await client.post(
        "/api/v1/impact/estimates",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"donation_id": donation_id, "assumption_set_id": aset_id},
    )
    assert e1.status_code == 201
    assert e2.status_code == 201
    assert e1.json()["id"] == e2.json()["id"]
    assert e1.json()["is_simulated"] is True

    # 4. Summary separates simulated from verified, and supports date-range filtering
    utc_today = datetime.now(timezone.utc).date()
    today = utc_today.isoformat()
    sum_res = await client.get(
        f"/api/v1/impact/summary?start_date={today}&end_date={today}",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert sum_res.status_code == 200
    body = sum_res.json()
    assert body["verified_distributions"]["total_verified_distributions"] == 0
    assert Decimal(body["estimated_impact"]["simulated_estimated_meals"]) == Decimal("80.00")
    assert len(body["by_food_category"]) >= 1

    # Future date filter returns 0 real donations
    future = (utc_today + timedelta(days=30)).isoformat()
    fut_res = await client.get(
        f"/api/v1/impact/summary?start_date={future}&end_date={future}",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert fut_res.status_code == 200
    assert fut_res.json()["total_real_donations"] == 0

    # 5. NGO-level access control: donor_tok is not a member of Impact NGO -> sees 0 NGOs; admin_tok sees Impact NGO
    donor_ngos = await client.get("/api/v1/impact/ngos", headers={"Authorization": f"Bearer {donor_tok}"})
    assert donor_ngos.status_code == 200
    assert donor_ngos.json() == []

    admin_ngos = await client.get("/api/v1/impact/ngos", headers={"Authorization": f"Bearer {admin_tok}"})
    assert admin_ngos.status_code == 200
    assert any(n["ngo_profile_id"] == ngo_id for n in admin_ngos.json())

    # 6. CSV report export
    csv_res = await client.get("/api/v1/impact/report.csv", headers={"Authorization": f"Bearer {admin_tok}"})
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "Verified Impact,Verified Food Rescued,0.00,kg" in csv_res.text
    assert "Simulated Activity (SIMULATION)" in csv_res.text

    # 7. Impact Analytics Agent integration
    agent_res = await client.post(
        "/api/v1/agents/impact_analytics/execute",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"input": {"donation_id": donation_id}},
    )
    assert agent_res.status_code == 200
    assert agent_res.json()["status"] == "completed"
    assert agent_res.json()["output"]["verified_distributions_count"] == 0
