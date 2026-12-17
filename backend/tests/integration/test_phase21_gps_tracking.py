"""Integration and security tests for Phase 21 live GPS tracking on foodloop_test."""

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
    Donation,
    GpsDevice,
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
async def p21_client() -> AsyncIterator[tuple[AsyncClient, AsyncSession]]:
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


async def test_phase21_gps_device_ingestion_progress_security_and_revocation(
    p21_client: tuple[AsyncClient, AsyncSession],
) -> None:
    client, session = p21_client
    coord_tok, coord_id = await _make_user(client, session, "p21_coord", roles=("logistics_coordinator",))
    donor_tok, donor_id = await _make_user(client, session, "p21_donor", roles=("donor",))
    outsider_tok, _ = await _make_user(client, session, "p21_outsider", roles=("donor",))

    # Build donor org, NGO org, locations, donation, pickup plan, partner, vehicles, assignment
    donor_org = Organisation(name="P21 Donor Org", org_type="donor", is_active=True, is_demo=True)
    ngo_org = Organisation(name="P21 NGO Org", org_type="ngo", is_active=True, is_demo=True)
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
    await set_db_actor(session, actor_type="user", actor_user_id=donor_id, reason="P21 test setup")
    donation = Donation(
        donor_organisation_id=donor_org.id,
        created_by_user_id=donor_id,
        pickup_location_id=pickup_loc.id,
        title="P21 Surplus",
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
    partner = TransportPartner(name="P21 Demo Fleet", partner_type="volunteer", is_active=True, is_demo=True)
    session.add_all([plan, partner])
    await session.flush()

    vehicle1 = Vehicle(partner_id=partner.id, vehicle_type="van", max_payload_kg=Decimal("500.00"))
    vehicle2 = Vehicle(partner_id=partner.id, vehicle_type="van", max_payload_kg=Decimal("30.00"))
    session.add_all([vehicle1, vehicle2])
    await session.flush()

    assignment = TransportAssignment(
        donation_id=donation.id,
        pickup_plan_id=plan.id,
        partner_id=partner.id,
        vehicle_id=vehicle1.id,
        driver_user_id=coord_id,
        execution_mode="simulation",
        status="offered",
    )
    await set_db_actor(session, actor_type="user", actor_user_id=coord_id, reason="P21 assignment setup")
    session.add(assignment)
    await session.commit()

    # 1. GPS status confirms simulation default remains intact
    status_res = await client.get("/api/v1/gps/status", headers={"Authorization": f"Bearer {coord_tok}"})
    assert status_res.status_code == 200
    assert status_res.json()["configured_mode"] == "simulation"

    # 2. Unauthorised donor cannot register GPS device (403)
    dev_identifier = f"dev-{uuid.uuid4().hex[:8]}"
    unauth_reg = await client.post(
        "/api/v1/gps/devices",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={
            "device_identifier": dev_identifier,
            "label": "Unauth Van",
            "partner_id": str(partner.id),
            "vehicle_id": str(vehicle1.id),
        },
    )
    assert unauth_reg.status_code == 403

    # 3. Coordinator registers device; secret shown once and stored as SHA-256 hash
    reg_res = await client.post(
        "/api/v1/gps/devices",
        headers={"Authorization": f"Bearer {coord_tok}"},
        json={
            "device_identifier": dev_identifier,
            "label": "Cold Van #1",
            "partner_id": str(partner.id),
            "vehicle_id": str(vehicle1.id),
        },
    )
    assert reg_res.status_code == 201
    dev_body = reg_res.json()
    dev_id = dev_body["id"]
    raw_secret = dev_body["device_secret"]
    assert raw_secret.startswith("flgps_")

    db_dev = (await session.execute(select(GpsDevice).where(GpsDevice.id == uuid.UUID(dev_id)))).scalar_one()
    assert db_dev.credential_hash != raw_secret

    list_res = await client.get("/api/v1/gps/devices", headers={"Authorization": f"Bearer {coord_tok}"})
    assert list_res.status_code == 200
    assert "credential_hash" not in list_res.json()[0]
    assert "device_secret" not in list_res.json()[0]

    # 4. Device auth & valid GPS ingestion
    t1 = now - timedelta(seconds=20)
    bad_auth = await client.post(
        "/api/v1/gps/ingest",
        headers={"X-GPS-Device-ID": dev_identifier, "X-GPS-Device-Token": "wrong-secret"},
        json={
            "assignment_id": str(assignment.id),
            "latitude": 12.972,
            "longitude": 77.600,
            "recorded_at": t1.isoformat(),
        },
    )
    assert bad_auth.status_code == 401

    ing_res = await client.post(
        "/api/v1/gps/ingest",
        headers={"X-GPS-Device-ID": dev_identifier, "X-GPS-Device-Token": raw_secret},
        json={
            "assignment_id": str(assignment.id),
            "latitude": 12.972,
            "longitude": 77.600,
            "recorded_at": t1.isoformat(),
            "speed_kmh": 32.5,
            "heading_deg": 90.0,
            "accuracy_m": 8.0,
        },
    )
    assert ing_res.status_code == 201
    assert ing_res.json()["provider_source"] == "device"

    # 5. Validation: duplicate, invalid coords, future, stale, impossible jump, cross-vehicle
    dup_res = await client.post(
        "/api/v1/gps/ingest",
        headers={"X-GPS-Device-ID": dev_identifier, "X-GPS-Device-Token": raw_secret},
        json={
            "assignment_id": str(assignment.id),
            "latitude": 12.972,
            "longitude": 77.600,
            "recorded_at": t1.isoformat(),
        },
    )
    assert dup_res.status_code == 409

    bad_lat = await client.post(
        "/api/v1/gps/ingest",
        headers={"X-GPS-Device-ID": dev_identifier, "X-GPS-Device-Token": raw_secret},
        json={
            "assignment_id": str(assignment.id),
            "latitude": 95.0,
            "longitude": 77.600,
            "recorded_at": now.isoformat(),
        },
    )
    assert bad_lat.status_code == 422

    future_res = await client.post(
        "/api/v1/gps/ingest",
        headers={"X-GPS-Device-ID": dev_identifier, "X-GPS-Device-Token": raw_secret},
        json={
            "assignment_id": str(assignment.id),
            "latitude": 12.973,
            "longitude": 77.601,
            "recorded_at": (now + timedelta(hours=1)).isoformat(),
        },
    )
    assert future_res.status_code == 400

    stale_res = await client.post(
        "/api/v1/gps/ingest",
        headers={"X-GPS-Device-ID": dev_identifier, "X-GPS-Device-Token": raw_secret},
        json={
            "assignment_id": str(assignment.id),
            "latitude": 12.973,
            "longitude": 77.601,
            "recorded_at": (now - timedelta(days=3)).isoformat(),
        },
    )
    assert stale_res.status_code == 400

    jump_res = await client.post(
        "/api/v1/gps/ingest",
        headers={"X-GPS-Device-ID": dev_identifier, "X-GPS-Device-Token": raw_secret},
        json={
            "assignment_id": str(assignment.id),
            "latitude": 28.6139,  # Delhi ~1700 km away 10s later
            "longitude": 77.2090,
            "recorded_at": (t1 + timedelta(seconds=10)).isoformat(),
        },
    )
    assert jump_res.status_code == 400

    # Cross-vehicle rejection
    dev2_id = f"dev2-{uuid.uuid4().hex[:8]}"
    reg2 = await client.post(
        "/api/v1/gps/devices",
        headers={"Authorization": f"Bearer {coord_tok}"},
        json={
            "device_identifier": dev2_id,
            "label": "Other Bike",
            "partner_id": str(partner.id),
            "vehicle_id": str(vehicle2.id),
        },
    )
    assert reg2.status_code == 201
    cross_veh = await client.post(
        "/api/v1/gps/ingest",
        headers={"X-GPS-Device-ID": dev2_id, "X-GPS-Device-Token": reg2.json()["device_secret"]},
        json={
            "assignment_id": str(assignment.id),
            "latitude": 12.973,
            "longitude": 77.601,
            "recorded_at": now.isoformat(),
        },
    )
    assert cross_veh.status_code == 403

    # 6. Batch ingestion
    batch_res = await client.post(
        "/api/v1/gps/ingest/batch",
        headers={"X-GPS-Device-ID": dev_identifier, "X-GPS-Device-Token": raw_secret},
        json={
            "locations": [
                {
                    "assignment_id": str(assignment.id),
                    "latitude": 12.972,
                    "longitude": 77.600,
                    "recorded_at": t1.isoformat(),
                },
                {
                    "assignment_id": str(assignment.id),
                    "latitude": 12.9725,
                    "longitude": 77.601,
                    "recorded_at": (t1 + timedelta(seconds=15)).isoformat(),
                },
            ]
        },
    )
    assert batch_res.status_code == 200
    assert batch_res.json()["accepted"] == 1, batch_res.json()
    assert batch_res.json()["duplicates_skipped"] == 1

    # 7. Access control & progress/ETA
    latest_donor = await client.get(
        f"/api/v1/gps/assignments/{assignment.id}/latest",
        headers={"Authorization": f"Bearer {donor_tok}"},
    )
    assert latest_donor.status_code == 200
    assert float(latest_donor.json()["latitude"]) == pytest.approx(12.9725, abs=1e-4)

    outsider_latest = await client.get(
        f"/api/v1/gps/assignments/{assignment.id}/latest",
        headers={"Authorization": f"Bearer {outsider_tok}"},
    )
    assert outsider_latest.status_code == 403

    prog_res = await client.get(
        f"/api/v1/gps/assignments/{assignment.id}/progress",
        headers={"Authorization": f"Bearer {coord_tok}"},
    )
    assert prog_res.status_code == 200
    prog = prog_res.json()
    assert prog["tracking_source_badge"] == "LIVE GPS"
    assert prog["device_connected"] is True
    assert prog["delivery_confirmed"] is False
    assert prog["remaining_distance_km"] is not None

    # 8. Manual test location
    manual_res = await client.post(
        f"/api/v1/gps/assignments/{assignment.id}/manual-test",
        headers={"Authorization": f"Bearer {coord_tok}"},
        json={
            "assignment_id": str(assignment.id),
            "latitude": 12.973,
            "longitude": 77.602,
            "recorded_at": (now - timedelta(seconds=1)).isoformat(),
        },
    )
    assert manual_res.status_code == 201
    assert manual_res.json()["provider_source"] == "manual_test"

    # 9. Credential rotation & device revocation
    rot_res = await client.post(
        f"/api/v1/gps/devices/{dev_id}/rotate-credential",
        headers={"Authorization": f"Bearer {coord_tok}"},
    )
    assert rot_res.status_code == 200
    new_secret = rot_res.json()["device_secret"]
    assert new_secret != raw_secret

    old_secret_res = await client.post(
        "/api/v1/gps/ingest",
        headers={"X-GPS-Device-ID": dev_identifier, "X-GPS-Device-Token": raw_secret},
        json={
            "assignment_id": str(assignment.id),
            "latitude": 12.976,
            "longitude": 77.621,
            "recorded_at": now.isoformat(),
        },
    )
    assert old_secret_res.status_code == 401

    rev_res = await client.post(
        f"/api/v1/gps/devices/{dev_id}/revoke",
        headers={"Authorization": f"Bearer {coord_tok}"},
        json={"reason": "Test device decommissioned"},
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["is_revoked"] is True

    after_rev = await client.post(
        "/api/v1/gps/ingest",
        headers={"X-GPS-Device-ID": dev_identifier, "X-GPS-Device-Token": new_secret},
        json={
            "assignment_id": str(assignment.id),
            "latitude": 12.976,
            "longitude": 77.621,
            "recorded_at": now.isoformat(),
        },
    )
    assert after_rev.status_code == 403

    # Notification deduplication check
    notifs = (
        await session.execute(
            select(Notification).where(
                Notification.recipient_user_id == coord_id,
                Notification.notification_type == "gps_tracking_started",
            )
        )
    ).scalars().all()
    assert len(notifs) == 1
