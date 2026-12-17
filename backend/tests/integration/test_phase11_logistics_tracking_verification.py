"""Integration tests for Phase 11 route optimization, tracking, proof of delivery, verification, and exceptions."""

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
async def p11_client() -> AsyncIterator[tuple[AsyncClient, AsyncSession]]:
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


async def test_phase11_routing_tracking_proof_and_exceptions(
    p11_client: tuple[AsyncClient, AsyncSession],
) -> None:
    client, session = p11_client
    donor_tok, _ = await _make_user(client, session, "p11_donor")
    ops_tok, _ = await _make_user(
        client,
        session,
        "p11_ops",
        roles=("admin", "human_reviewer", "logistics_coordinator", "verifier"),
    )

    partner = TransportPartner(name="Sim Logistics Partner", is_demo=True, is_active=True)
    session.add(partner)
    await session.flush()

    small_ambient_vehicle = Vehicle(
        partner_id=partner.id,
        vehicle_type="van",
        max_payload_kg=Decimal("10.00"),
        is_refrigerated=False,
        is_active=True,
    )
    cold_vehicle = Vehicle(
        partner_id=partner.id,
        vehicle_type="refrigerated_van",
        max_payload_kg=Decimal("200.00"),
        is_refrigerated=True,
        is_active=True,
    )
    session.add_all([small_ambient_vehicle, cold_vehicle])
    await session.flush()

    # Donor org, location, and chilled donation (30 kg)
    org_res = await client.post(
        "/api/v1/organisations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={"name": "Cold Chain Donor", "org_type": "donor"},
    )
    org_id = org_res.json()["id"]
    loc_res = await client.post(
        f"/api/v1/organisations/{org_id}/locations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={
            "label": "Cold Dock",
            "address_line_1": "10 Ice St",
            "city": "San Francisco",
            "latitude": "37.774900",
            "longitude": "-122.419400",
        },
    )
    loc_id = loc_res.json()["id"]

    # NGO org, location, and profile
    ngo_org_res = await client.post(
        "/api/v1/organisations",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={"name": "Cold NGO", "org_type": "ngo"},
    )
    ngo_org_id = ngo_org_res.json()["id"]
    ngo_loc_res = await client.post(
        f"/api/v1/organisations/{ngo_org_id}/locations",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={
            "label": "NGO Cold Hub",
            "address_line_1": "99 Market St",
            "city": "San Francisco",
            "latitude": "37.785000",
            "longitude": "-122.405000",
        },
    )
    ngo_loc_id = ngo_loc_res.json()["id"]
    ngo_res = await client.post(
        "/api/v1/ngos",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={"organisation_id": ngo_org_id, "ngo_type": "food_bank", "primary_location_id": ngo_loc_id},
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
            "title": "Chilled Produce",
            "pickup_window_start": (now + timedelta(hours=1)).isoformat(),
            "pickup_window_end": (now + timedelta(hours=5)).isoformat(),
            "items": [
                {
                    "food_category_id": str(cat.id),
                    "name": "Greens",
                    "quantity": "30.00",
                    "unit": "kg",
                    "estimated_weight_kg": "30.00",
                    "storage_requirement": "chilled",
                }
            ],
        },
    )
    donation_id = don_res.json()["id"]

    # 1. Route optimization: incompatible vehicle -> infeasible
    infeas = await client.post(
        "/api/v1/logistics/routes/optimize",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={
            "donation_ids": [donation_id],
            "ngo_profile_ids": [ngo_id],
            "vehicle_id": str(small_ambient_vehicle.id),
        },
    )
    assert infeas.status_code == 200
    assert infeas.json()["route_status"] == "infeasible"
    assert len(infeas.json()["infeasibility_reasons"]) >= 2

    # Compatible refrigerated vehicle -> feasible_with_warnings (Haversine fallback notice) & retrievable by route_id
    feas = await client.post(
        "/api/v1/logistics/routes/optimize",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={
            "donation_ids": [donation_id],
            "ngo_profile_ids": [ngo_id],
            "vehicle_id": str(cold_vehicle.id),
        },
    )
    assert feas.status_code == 200
    assert feas.json()["route_status"] in ("feasible", "feasible_with_warnings")
    assert feas.json()["simulation_label"] == "SIMULATION"
    assert feas.json()["is_road_distance"] is False
    route_id = feas.json()["route_id"]

    get_route = await client.get(
        f"/api/v1/logistics/routes/{route_id}",
        headers={"Authorization": f"Bearer {ops_tok}"},
    )
    assert get_route.status_code == 200

    # 2. Assignment + event-based tracking + duplicate transition rejection
    assign_res = await client.post(
        "/api/v1/logistics/assignments",
        headers={"Authorization": f"Bearer {ops_tok}", "Idempotency-Key": f"a-{uuid.uuid4().hex}"},
        json={
            "donation_id": donation_id,
            "partner_id": str(partner.id),
            "vehicle_id": str(cold_vehicle.id),
            "execution_mode": "simulation",
        },
    )
    assert assign_res.status_code == 201
    assign_id = assign_res.json()["id"]

    # Invalid jump offered -> delivered rejected (409)
    bad_track = await client.post(
        f"/api/v1/logistics/assignments/{assign_id}/tracking",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={"event_type": "delivered", "reason": "Skip steps"},
    )
    assert bad_track.status_code == 409

    # Non-status operational event (pickup_started) + tracking timeline
    ok_track = await client.post(
        f"/api/v1/logistics/assignments/{assign_id}/tracking",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={"event_type": "pickup_started", "reason": "En route"},
    )
    assert ok_track.status_code == 200
    assert ok_track.json()["tracking_mode"] == "event_based"
    assert ok_track.json()["simulation_label"] == "SIMULATION"

    # 3. Proof of delivery + duplicate prevention
    conf1 = await client.post(
        "/api/v1/verifications/delivery-confirmations",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={
            "donation_id": donation_id,
            "assignment_id": assign_id,
            "ngo_profile_id": ngo_id,
            "confirmation_type": "delivery",
            "received_weight_kg": "28.50",
            "recipient_representative": "Jane NGO",
            "confirmed_at": now.isoformat(),
        },
    )
    assert conf1.status_code == 201

    conf_dup = await client.post(
        "/api/v1/verifications/delivery-confirmations",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={
            "donation_id": donation_id,
            "assignment_id": assign_id,
            "ngo_profile_id": ngo_id,
            "confirmation_type": "delivery",
            "received_weight_kg": "28.50",
            "confirmed_at": now.isoformat(),
        },
    )
    assert conf_dup.status_code == 409

    # 4. Operational exceptions create, list, unauthorised resolve (403), and authorised resolve (200)
    exc_res = await client.post(
        "/api/v1/exceptions",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={
            "donation_id": donation_id,
            "assignment_id": assign_id,
            "exception_type": "weight_discrepancy",
            "severity": "high",
            "description": "Received 28.5 kg vs expected 30.0 kg",
            "recommended_action": "Verify scale reading with NGO representative.",
        },
    )
    assert exc_res.status_code == 201
    exc_id = exc_res.json()["id"]

    list_exc = await client.get("/api/v1/exceptions", headers={"Authorization": f"Bearer {ops_tok}"})
    assert list_exc.status_code == 200
    assert list_exc.json()["total"] >= 1

    unauth_resolve = await client.post(
        f"/api/v1/exceptions/{exc_id}/resolve",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={"status": "resolved", "resolution_notes": "Attempt"},
    )
    assert unauth_resolve.status_code == 403

    res_exc = await client.post(
        f"/api/v1/exceptions/{exc_id}/resolve",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={"status": "resolved", "resolution_notes": "Confirmed 1.5 kg trim loss."},
    )
    assert res_exc.status_code == 200
    assert res_exc.json()["current_status"] == "resolved"
