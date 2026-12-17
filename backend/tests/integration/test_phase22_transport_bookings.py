"""Integration tests for Phase 22 transport provider & sandbox booking lifecycle on foodloop_test."""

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
from app.database.actor import set_db_actor
from app.database.models import (
    AuditEvent,
    Donation,
    GpsLocationRecord,
    Location,
    NgoProfile,
    Notification,
    Organisation,
    OrganisationMembership,
    PickupPlan,
    Role,
    TransportAssignment,
    TransportPartner,
    User,
    UserPlatformRole,
    Vehicle,
)
from app.database.session import get_db
from app.main import create_app

pytestmark = pytest.mark.integration


@pytest.fixture
async def p22_client() -> AsyncIterator[tuple[AsyncClient, AsyncSession]]:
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
    user_row.is_verified = True
    for rname in roles:
        role = (await session.execute(select(Role).where(Role.name == rname))).scalar_one()
        existing = (
            await session.execute(
                select(UserPlatformRole).where(
                    UserPlatformRole.user_id == uid,
                    UserPlatformRole.role_id == role.id,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            session.add(UserPlatformRole(user_id=uid, role_id=role.id, is_active=True))
    await session.commit()
    token, _, _ = create_access_token(str(uid), roles=list(roles))
    return token, uid


async def test_phase22_booking_lifecycle_idempotency_failure_retry_and_isolation(
    p22_client: tuple[AsyncClient, AsyncSession],
) -> None:
    client, session = p22_client
    coord_tok, coord_id = await _make_user(client, session, "p22_coord", roles=("logistics_coordinator",))
    admin_tok, _ = await _make_user(client, session, "p22_admin", roles=("platform_admin",))
    donor_tok, donor_id = await _make_user(client, session, "p22_donor", roles=("donor",))
    outsider_tok, _ = await _make_user(client, session, "p22_outsider", roles=("donor",))

    donor_org = Organisation(name="P22 Donor Org", org_type="donor", is_active=True, is_demo=True)
    ngo_org = Organisation(name="P22 NGO Org", org_type="ngo", is_active=True, is_demo=True)
    session.add_all([donor_org, ngo_org])
    await session.flush()
    session.add(OrganisationMembership(organisation_id=donor_org.id, user_id=donor_id, role="owner", is_active=True))

    pickup_loc = Location(
        organisation_id=donor_org.id,
        label="Bakery Pickup",
        address_line_1="10 MG Road",
        city="Bengaluru",
        country_code="IN",
        latitude=Decimal("12.971600"),
        longitude=Decimal("77.594600"),
    )
    dropoff_loc = Location(
        organisation_id=ngo_org.id,
        label="NGO Hub",
        address_line_1="20 Indiranagar",
        city="Bengaluru",
        country_code="IN",
        latitude=Decimal("12.978400"),
        longitude=Decimal("77.640800"),
    )
    session.add_all([pickup_loc, dropoff_loc])
    await session.flush()

    now = datetime.now(timezone.utc)
    ngo = NgoProfile(organisation_id=ngo_org.id, ngo_type="food_bank", is_verified=True)
    await set_db_actor(session, actor_type="user", actor_user_id=donor_id, reason="P22 setup")
    donation = Donation(
        donor_organisation_id=donor_org.id,
        created_by_user_id=donor_id,
        pickup_location_id=pickup_loc.id,
        title="P22 Surplus",
        status="draft",
        pickup_window_start=now + timedelta(hours=1),
        pickup_window_end=now + timedelta(hours=3),
    )
    session.add_all([ngo, donation])
    await session.flush()

    plan = PickupPlan(
        donation_id=donation.id,
        ngo_profile_id=ngo.id,
        pickup_location_id=pickup_loc.id,
        dropoff_location_id=dropoff_loc.id,
        status="draft",
        scheduled_pickup_at=now,
        scheduled_dropoff_at=now + timedelta(hours=2),
    )
    partner = TransportPartner(name="P22 Demo Fleet", partner_type="volunteer", is_active=True, is_demo=True)
    session.add_all([plan, partner])
    await session.flush()

    vehicle = Vehicle(partner_id=partner.id, vehicle_type="van", max_payload_kg=Decimal("500.00"))
    session.add(vehicle)
    await session.flush()

    assignment = TransportAssignment(
        donation_id=donation.id,
        pickup_plan_id=plan.id,
        partner_id=partner.id,
        vehicle_id=vehicle.id,
        driver_user_id=coord_id,
        execution_mode="simulation",
        status="offered",
    )
    await set_db_actor(session, actor_type="user", actor_user_id=coord_id, reason="P22 assignment")
    session.add(assignment)
    await session.flush()

    # Add a manual_test GPS point to confirm GPS integration & preservation across booking cancel
    session.add(
        GpsLocationRecord(
            assignment_id=assignment.id,
            vehicle_id=vehicle.id,
            latitude=Decimal("12.972000"),
            longitude=Decimal("77.600000"),
            recorded_at=now,
            received_at=now,
            provider_source="manual_test",
            validation_status="accepted",
            event_key=f"p22-gps-{uuid.uuid4().hex[:8]}",
        )
    )
    await session.commit()

    # 1. Provider status confirms simulation only
    p_status = await client.get(
        "/api/v1/transport-providers/status",
        headers={"Authorization": f"Bearer {coord_tok}"},
    )
    assert p_status.status_code == 200
    assert p_status.json()["active_mode"] == "simulation"
    assert p_status.json()["live_booking_enabled"] is False

    # 2. Live external provider rejected (403)
    live_res = await client.post(
        "/api/v1/transport-bookings",
        headers={"Authorization": f"Bearer {coord_tok}"},
        json={"assignment_id": str(assignment.id), "provider_id": "external_adapter"},
    )
    assert live_res.status_code == 403

    # 3. Donor cannot create booking (403)
    donor_create = await client.post(
        "/api/v1/transport-bookings",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={"assignment_id": str(assignment.id)},
    )
    assert donor_create.status_code == 403

    # 4. Request simulated booking with Idempotency-Key
    idem_key = f"idem-{uuid.uuid4().hex[:8]}"
    req_res = await client.post(
        "/api/v1/transport-bookings",
        headers={"Authorization": f"Bearer {coord_tok}", "Idempotency-Key": idem_key},
        json={"assignment_id": str(assignment.id), "notes": "Sandbox test"},
    )
    assert req_res.status_code == 201
    bk = req_res.json()
    bk_id = bk["id"]
    assert bk["provider_booking_reference"].startswith("DEMO-SIM-")
    assert bk["simulation_label"] == "SIMULATION"
    assert bk["status"] == "requested"
    assert bk["gps_source_badge"] == "MANUAL TEST"

    # Idempotent replay returns same booking
    idem_replay = await client.post(
        "/api/v1/transport-bookings",
        headers={"Authorization": f"Bearer {coord_tok}", "Idempotency-Key": idem_key},
        json={"assignment_id": str(assignment.id)},
    )
    assert idem_replay.status_code == 201
    assert idem_replay.json()["id"] == bk_id

    # Duplicate active booking without same idempotency key -> 409 Conflict
    dup_res = await client.post(
        "/api/v1/transport-bookings",
        headers={"Authorization": f"Bearer {coord_tok}"},
        json={"assignment_id": str(assignment.id)},
    )
    assert dup_res.status_code == 409

    # 5. Confirm booking & reject invalid re-confirm
    conf_res = await client.post(
        f"/api/v1/transport-bookings/{bk_id}/confirm",
        headers={"Authorization": f"Bearer {coord_tok}"},
        json={"reason": "Sandbox confirmation"},
    )
    assert conf_res.status_code == 200
    assert conf_res.json()["status"] == "confirmed"

    bad_reconfirm = await client.post(
        f"/api/v1/transport-bookings/{bk_id}/confirm",
        headers={"Authorization": f"Bearer {coord_tok}"},
    )
    assert bad_reconfirm.status_code == 400

    # 6. Organisation isolation: authorised donor can view, outsider gets 403
    assert (
        await client.get(
            f"/api/v1/transport-bookings/{bk_id}",
            headers={"Authorization": f"Bearer {donor_tok}"},
        )
    ).status_code == 200
    assert (
        await client.get(
            f"/api/v1/transport-bookings/{bk_id}",
            headers={"Authorization": f"Bearer {outsider_tok}"},
        )
    ).status_code == 403

    # 7. Cancel booking -> preserved in DB, history updated, GPS preserved
    cancel_res = await client.post(
        f"/api/v1/transport-bookings/{bk_id}/cancel",
        headers={"Authorization": f"Bearer {coord_tok}"},
        json={"reason": "Testing cancellation flow"},
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "cancelled"
    assert cancel_res.json()["latest_gps_location"] is not None

    hist_res = await client.get(
        f"/api/v1/transport-bookings/{bk_id}/history",
        headers={"Authorization": f"Bearer {coord_tok}"},
    )
    assert hist_res.status_code == 200
    assert [h["to_status"] for h in hist_res.json()] == ["draft", "requested", "confirmed", "cancelled"]

    # 8. Simulated provider failure & retry
    fail_res = await client.post(
        "/api/v1/transport-bookings",
        headers={"Authorization": f"Bearer {coord_tok}"},
        json={"assignment_id": str(assignment.id), "simulate_outcome": "timeout"},
    )
    assert fail_res.status_code == 201
    failed_bk = fail_res.json()
    assert failed_bk["status"] == "failed"
    assert "timeout" in failed_bk["failure_reason"].lower()

    retry_res = await client.post(
        f"/api/v1/transport-bookings/{failed_bk['id']}/retry",
        headers={"Authorization": f"Bearer {coord_tok}"},
        json={"simulate_outcome": "ok", "reason": "Retry after timeout"},
    )
    assert retry_res.status_code == 200
    assert retry_res.json()["status"] == "requested"
    assert retry_res.json()["provider_booking_reference"].startswith("DEMO-SIM-")

    # 9. Admin stats & audit/notifications
    stats_res = await client.get(
        "/api/v1/transport-bookings/stats",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert stats_res.status_code == 200
    assert stats_res.json()["total_bookings"] >= 2

    audits = (
        await session.execute(select(AuditEvent).where(AuditEvent.entity_id == uuid.UUID(bk_id)))
    ).scalars().all()
    assert {"booking_requested", "booking_confirmed", "booking_cancelled"} <= {a.action for a in audits}

    notifs = (
        await session.execute(
            select(Notification).where(Notification.related_entity_id == uuid.UUID(bk_id))
        )
    ).scalars().all()
    assert len(notifs) >= 3
