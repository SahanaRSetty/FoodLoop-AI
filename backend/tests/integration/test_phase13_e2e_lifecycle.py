"""Phase 13 end-to-end 13-step business lifecycle verification on foodloop_test."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.security import create_access_token
from app.database.models import FoodCategory, Role, TransportPartner, User, UserPlatformRole, Vehicle
from app.database.session import get_db
from app.main import create_app

pytestmark = pytest.mark.integration


@pytest.fixture
async def e2e_client() -> AsyncIterator[tuple[AsyncClient, AsyncSession]]:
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


async def _register_user(
    client: AsyncClient, session: AsyncSession, prefix: str, roles: tuple[str, ...] = ()
) -> tuple[str, uuid.UUID]:
    email = f"{prefix}-{uuid.uuid4().hex[:8]}@example.test"
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": f"E2E {prefix}", "password": "StrongPassword123!"},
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


async def test_complete_13_step_end_to_end_lifecycle(
    e2e_client: tuple[AsyncClient, AsyncSession],
) -> None:
    client, session = e2e_client

    donor_tok, _ = await _register_user(client, session, "e2e_donor")
    reviewer_tok, _ = await _register_user(
        client,
        session,
        "e2e_reviewer",
        roles=("admin", "human_reviewer", "logistics_coordinator", "verifier"),
    )

    cat = (await session.execute(select(FoodCategory).limit(1))).scalar_one()
    partner = TransportPartner(name="E2E Sim Fleet", is_demo=True, is_active=True)
    session.add(partner)
    await session.flush()
    vehicle = Vehicle(
        partner_id=partner.id,
        vehicle_type="refrigerated_van",
        max_payload_kg=Decimal("100.00"),
        is_refrigerated=True,
        is_active=True,
    )
    session.add(vehicle)
    await session.flush()

    # Setup donor org + location
    d_org = (
        await client.post(
            "/api/v1/organisations",
            headers={"Authorization": f"Bearer {donor_tok}"},
            json={"name": "E2E Donor", "org_type": "donor"},
        )
    ).json()["id"]
    d_loc = (
        await client.post(
            f"/api/v1/organisations/{d_org}/locations",
            headers={"Authorization": f"Bearer {donor_tok}"},
            json={
                "label": "Pickup",
                "address_line_1": "10 Main St",
                "city": "San Francisco",
                "latitude": "37.774900",
                "longitude": "-122.419400",
            },
        )
    ).json()["id"]

    # Setup verified NGO with service area, category, capacity, availability
    n_org = (
        await client.post(
            "/api/v1/organisations",
            headers={"Authorization": f"Bearer {reviewer_tok}"},
            json={"name": "E2E NGO", "org_type": "ngo"},
        )
    ).json()["id"]
    n_loc = (
        await client.post(
            f"/api/v1/organisations/{n_org}/locations",
            headers={"Authorization": f"Bearer {reviewer_tok}"},
            json={
                "label": "Dropoff",
                "address_line_1": "20 Market St",
                "city": "San Francisco",
                "latitude": "37.780000",
                "longitude": "-122.415000",
            },
        )
    ).json()["id"]
    ngo_id = (
        await client.post(
            "/api/v1/ngos",
            headers={"Authorization": f"Bearer {reviewer_tok}"},
            json={"organisation_id": n_org, "ngo_type": "food_bank", "primary_location_id": n_loc},
        )
    ).json()["id"]
    nv_id = (
        await client.post(
            f"/api/v1/ngos/{ngo_id}/verifications",
            headers={"Authorization": f"Bearer {reviewer_tok}"},
            json={"document_reference": "E2E-DOC"},
        )
    ).json()["id"]
    await client.patch(
        f"/api/v1/ngo-verifications/{nv_id}",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"status": "verified"},
    )
    await client.post(
        f"/api/v1/ngos/{ngo_id}/service-areas",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={
            "city": "San Francisco",
            "center_latitude": "37.780000",
            "center_longitude": "-122.415000",
            "max_radius_km": "10.00",
        },
    )
    await client.post(
        f"/api/v1/ngos/{ngo_id}/accepted-categories",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"food_category_id": str(cat.id)},
    )
    now = datetime.now(timezone.utc)
    await client.put(
        f"/api/v1/ngos/{ngo_id}/capacity",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={
            "storage_type": "ambient",
            "effective_date": (now + timedelta(hours=2)).date().isoformat(),
            "max_capacity_kg": "100.00",
            "available_capacity_kg": "80.00",
        },
    )
    await client.post(
        f"/api/v1/ngos/{ngo_id}/availability",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={
            "day_of_week": (now + timedelta(hours=2)).weekday(),
            "window_start": "06:00:00",
            "window_end": "22:00:00",
        },
    )

    # Step 1 & 2: Create and submit donation
    don_res = await client.post(
        "/api/v1/donations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={
            "donor_organisation_id": d_org,
            "pickup_location_id": d_loc,
            "title": "E2E Loaves",
            "pickup_window_start": (now + timedelta(hours=2)).isoformat(),
            "pickup_window_end": (now + timedelta(hours=6)).isoformat(),
            "items": [
                {
                    "food_category_id": str(cat.id),
                    "name": "Bread",
                    "quantity": "20.00",
                    "unit": "kg",
                    "estimated_weight_kg": "20.00",
                    "storage_requirement": "ambient",
                }
            ],
        },
    )
    assert don_res.status_code == 201
    don_id = don_res.json()["id"]
    assert (await client.post(f"/api/v1/donations/{don_id}/submit", headers={"Authorization": f"Bearer {donor_tok}"})).status_code == 200
    assert (await client.post(f"/api/v1/donations/{don_id}/safety-submit", headers={"Authorization": f"Bearer {donor_tok}"})).status_code == 200

    # Step 3: Surplus Food Analysis agent
    a1 = await client.post(
        "/api/v1/agents/surplus_food_analysis/execute",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"input": {"donation_id": don_id}},
    )
    assert a1.status_code == 200 and a1.json()["status"] == "completed"

    # Step 4: Food Safety Compliance agent (persists assessment, never emits 'safe')
    a2 = await client.post(
        "/api/v1/agents/food_safety_compliance/execute",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"input": {"donation_id": don_id, "record_assessment": True}},
    )
    assert a2.status_code == 200
    assess_id = a2.json()["output"]["recorded_assessment_id"]
    assert a2.json()["output"]["permitted_verdict"] != "safe"

    # Step 5: Human reviewer approves safety
    rev = await client.post(
        f"/api/v1/safety-assessments/{assess_id}/reviews",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"decision": "approved", "rationale": "Human safety verified"},
    )
    assert rev.status_code == 201

    # Step 6 & 7: NGO Matching + MatchDecision
    m_res = await client.post(
        "/api/v1/matching/requests",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"donation_id": don_id},
    )
    assert m_res.status_code == 201
    cand_id = m_res.json()["candidates"][0]["id"]
    await client.post(
        f"/api/v1/matching/requests/{m_res.json()['id']}/decisions",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"candidate_id": cand_id, "outcome": "accepted"},
    )

    # Step 8: Pickup Plan
    plan_res = await client.post(
        "/api/v1/logistics/pickup-plans",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={
            "donation_id": don_id,
            "ngo_profile_id": ngo_id,
            "pickup_location_id": d_loc,
            "dropoff_location_id": n_loc,
            "scheduled_pickup_at": (now + timedelta(hours=2)).isoformat(),
            "scheduled_dropoff_at": (now + timedelta(hours=3)).isoformat(),
        },
    )
    assert plan_res.status_code == 201

    # Step 9 & 10: Simulated Transport Assignment + Tracking Events
    assign_res = await client.post(
        "/api/v1/logistics/assignments",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={
            "donation_id": don_id,
            "pickup_plan_id": plan_res.json()["id"],
            "partner_id": str(partner.id),
            "vehicle_id": str(vehicle.id),
            "execution_mode": "simulation",
        },
    )
    assert assign_res.status_code == 201
    assign_id = assign_res.json()["id"]

    for ev in ("accepted", "en_route_pickup", "picked_up", "in_transit", "delivered"):
        if ev in ("accepted", "en_route_pickup"):
            r = await client.patch(
                f"/api/v1/logistics/assignments/{assign_id}/status",
                headers={"Authorization": f"Bearer {reviewer_tok}"},
                json={"status": ev},
            )
        else:
            r = await client.post(
                f"/api/v1/logistics/assignments/{assign_id}/tracking",
                headers={"Authorization": f"Bearer {reviewer_tok}"},
                json={"event_type": ev},
            )
        assert r.status_code == 200

    # Step 11 & 12: Delivery Confirmation + Human Distribution Verification
    await client.post(
        "/api/v1/verifications/delivery-confirmations",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={
            "donation_id": don_id,
            "assignment_id": assign_id,
            "ngo_profile_id": ngo_id,
            "received_weight_kg": "20.00",
            "confirmed_at": now.isoformat(),
        },
    )
    v_id = (
        await client.post(
            "/api/v1/verifications",
            headers={"Authorization": f"Bearer {reviewer_tok}"},
            json={"donation_id": don_id, "assignment_id": assign_id, "verified_weight_kg": "20.00"},
        )
    ).json()["id"]
    v_rev = await client.post(
        f"/api/v1/verifications/{v_id}/review",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"status": "verified", "verified_weight_kg": "20.00", "ngo_profile_id": ngo_id},
    )
    assert v_rev.status_code == 200
    assert v_rev.json()["counts_toward_verified_metrics"] is False

    # Step 13: Impact Analytics (simulated delivery excluded from verified)
    imp = await client.get("/api/v1/impact/summary", headers={"Authorization": f"Bearer {reviewer_tok}"})
    assert imp.status_code == 200
    assert imp.json()["verified_distributions"]["total_verified_distributions"] == 0
    assert imp.json()["simulated_activity"]["simulated_deliveries_count"] >= 1
