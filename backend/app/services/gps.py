"""GPS provider architecture, device credential auth, location ingestion, and progress/ETA."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import secrets
import time
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Protocol

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_user_organisation_ids
from app.core.config import get_settings
from app.core.errors import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    TooManyRequestsError,
    UnauthorizedError,
)
from app.core.redis import create_redis_client
from app.database.models import (
    AuditEvent,
    Donation,
    GpsDevice,
    GpsLocationRecord,
    Location,
    NgoProfile,
    PickupPlan,
    TransportAssignment,
    TransportPartner,
    Vehicle,
)
from app.schemas.gps import (
    GpsAssignmentProgressResponse,
    GpsDeviceRegisterRequest,
    GpsDeviceResponse,
    GpsDeviceWithSecretResponse,
    GpsLocationBatchIngestResponse,
    GpsLocationIngestRequest,
    GpsLocationResponse,
    GpsRouteStopProgress,
    GpsTrackingStatusResponse,
)
from app.services.matching import _haversine_km
from app.services.notifications import create_notifications_for_users
from app.services.routing import HaversineFallbackProvider, OSRMProvider

logger = logging.getLogger(__name__)

_GPS_RATE_PREFIX = "gps:ingest_rate:"
_local_gps_rate: dict[str, list[float]] = {}


class GpsStreamHub:
    """In-process pub/sub hub for authenticated SSE assignment tracking streams."""

    def __init__(self) -> None:
        self._subscribers: dict[uuid.UUID, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)

    def subscribe(self, assignment_id: uuid.UUID) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=64)
        self._subscribers[assignment_id].add(q)
        return q

    def unsubscribe(self, assignment_id: uuid.UUID, q: asyncio.Queue[dict[str, Any]]) -> None:
        subs = self._subscribers.get(assignment_id)
        if not subs:
            return
        subs.discard(q)
        if not subs:
            self._subscribers.pop(assignment_id, None)

    def publish(self, assignment_id: uuid.UUID, payload: dict[str, Any]) -> None:
        for q in list(self._subscribers.get(assignment_id, ())):
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                try:
                    q.get_nowait()
                    q.put_nowait(payload)
                except asyncio.QueueEmpty:
                    pass


gps_stream_hub = GpsStreamHub()


class GpsTrackingProvider(Protocol):
    mode: str
    provider_name: str
    badge_label: str


class SimulationGpsProvider:
    mode = "simulation"
    provider_name = "deterministic_simulation"
    badge_label = "SIMULATION"


class DeviceGpsProvider:
    mode = "device"
    provider_name = "authenticated_device_ingestion"
    badge_label = "LIVE GPS"


class ManualTestGpsProvider:
    mode = "manual_test"
    provider_name = "manual_local_test"
    badge_label = "MANUAL TEST"


def get_gps_provider(mode: str | None = None) -> GpsTrackingProvider:
    selected = mode or get_settings().gps_tracking_mode
    if selected == "device":
        return DeviceGpsProvider()
    if selected == "manual_test":
        return ManualTestGpsProvider()
    return SimulationGpsProvider()


def _hash_device_secret(raw_secret: str) -> str:
    return hashlib.sha256(raw_secret.encode("utf-8")).hexdigest()


def _generate_device_secret() -> tuple[str, str, str]:
    raw_secret = f"flgps_{secrets.token_urlsafe(32)}"
    return raw_secret, _hash_device_secret(raw_secret), raw_secret[:12]


def _require_device_admin(current: AuthenticatedUser) -> None:
    if not current.has_any_role("platform_admin", "admin", "logistics_coordinator"):
        raise ForbiddenError(
            "GPS device management requires platform_admin, admin, or logistics_coordinator role",
            code="gps_device_admin_required",
        )


async def _enforce_device_rate_limit(device_id: uuid.UUID) -> None:
    limit = get_settings().gps_ingest_rate_limit_per_minute
    key = f"{_GPS_RATE_PREFIX}{device_id}"
    client = create_redis_client()
    try:
        cnt = int(await client.incr(key))
        if cnt == 1:
            await client.expire(key, 60)
        if cnt > limit:
            raise TooManyRequestsError(
                "GPS device ingestion rate limit exceeded", code="gps_rate_limited"
            )
        return
    except TooManyRequestsError:
        raise
    except Exception:
        logger.debug("Redis unavailable for GPS rate limit; using process-local fallback")
    finally:
        await client.aclose()

    now_ts = time.monotonic()
    uid_str = str(device_id)
    recent = [t for t in _local_gps_rate.get(uid_str, []) if (now_ts - t) < 60.0]
    if len(recent) >= limit:
        _local_gps_rate[uid_str] = recent
        raise TooManyRequestsError("GPS device ingestion rate limit exceeded", code="gps_rate_limited")
    recent.append(now_ts)
    _local_gps_rate[uid_str] = recent


async def register_gps_device(
    db: AsyncSession, current: AuthenticatedUser, payload: GpsDeviceRegisterRequest
) -> GpsDeviceWithSecretResponse:
    _require_device_admin(current)

    partner = (
        await db.execute(select(TransportPartner).where(TransportPartner.id == payload.partner_id))
    ).scalar_one_or_none()
    if partner is None:
        raise NotFoundError("Transport partner not found", code="partner_not_found")

    vehicle = (
        await db.execute(
            select(Vehicle).where(
                Vehicle.id == payload.vehicle_id,
                Vehicle.partner_id == payload.partner_id,
            )
        )
    ).scalar_one_or_none()
    if vehicle is None:
        raise NotFoundError(
            "Vehicle not found for the specified transport partner", code="vehicle_not_found"
        )

    existing = (
        await db.execute(
            select(GpsDevice).where(GpsDevice.device_identifier == payload.device_identifier)
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise ConflictError(
            f"GPS device identifier '{payload.device_identifier}' is already registered",
            code="duplicate_device_identifier",
        )

    raw_secret, secret_hash, prefix = _generate_device_secret()
    device = GpsDevice(
        device_identifier=payload.device_identifier,
        label=payload.label,
        partner_id=payload.partner_id,
        vehicle_id=payload.vehicle_id,
        credential_hash=secret_hash,
        credential_prefix=prefix,
        is_active=True,
        is_revoked=False,
        device_metadata=payload.device_metadata,
        created_by_user_id=current.user.id,
    )
    db.add(device)
    await db.flush()

    db.add(
        AuditEvent(
            entity_type="gps_device",
            entity_id=device.id,
            action="gps_device_registered",
            actor_type="user",
            actor_user_id=current.user.id,
            after_state={
                "device_identifier": device.device_identifier,
                "partner_id": str(device.partner_id),
                "vehicle_id": str(device.vehicle_id),
                "credential_prefix": device.credential_prefix,
            },
        )
    )
    await db.commit()
    await db.refresh(device)

    base = GpsDeviceResponse.model_validate(device).model_dump()
    return GpsDeviceWithSecretResponse(**base, device_secret=raw_secret)


async def list_gps_devices(db: AsyncSession, current: AuthenticatedUser) -> list[GpsDevice]:
    _require_device_admin(current)
    stmt = select(GpsDevice).order_by(GpsDevice.created_at.desc())
    return list((await db.execute(stmt)).scalars().all())


async def get_gps_device(
    db: AsyncSession, current: AuthenticatedUser, device_id: uuid.UUID
) -> GpsDevice:
    _require_device_admin(current)
    device = (await db.execute(select(GpsDevice).where(GpsDevice.id == device_id))).scalar_one_or_none()
    if device is None:
        raise NotFoundError("GPS device not found", code="gps_device_not_found")
    return device


async def update_gps_device_status(
    db: AsyncSession,
    current: AuthenticatedUser,
    device_id: uuid.UUID,
    *,
    is_active: bool,
    reason: str,
) -> GpsDevice:
    _require_device_admin(current)
    device = await get_gps_device(db, current, device_id)
    if device.is_revoked:
        raise ConflictError("Revoked GPS devices cannot be reactivated", code="gps_device_revoked")
    prev = device.is_active
    device.is_active = is_active
    db.add(
        AuditEvent(
            entity_type="gps_device",
            entity_id=device.id,
            action="gps_device_status_updated",
            actor_type="user",
            actor_user_id=current.user.id,
            reason=reason,
            before_state={"is_active": prev},
            after_state={"is_active": is_active},
        )
    )
    await db.commit()
    await db.refresh(device)
    return device


async def rotate_gps_device_credential(
    db: AsyncSession, current: AuthenticatedUser, device_id: uuid.UUID
) -> GpsDeviceWithSecretResponse:
    _require_device_admin(current)
    device = await get_gps_device(db, current, device_id)
    if device.is_revoked:
        raise ConflictError("Cannot rotate credential for a revoked GPS device", code="gps_device_revoked")

    raw_secret, secret_hash, prefix = _generate_device_secret()
    prev_prefix = device.credential_prefix
    device.credential_hash = secret_hash
    device.credential_prefix = prefix

    db.add(
        AuditEvent(
            entity_type="gps_device",
            entity_id=device.id,
            action="gps_device_credential_rotated",
            actor_type="user",
            actor_user_id=current.user.id,
            before_state={"credential_prefix": prev_prefix},
            after_state={"credential_prefix": prefix},
        )
    )
    await db.commit()
    await db.refresh(device)

    base = GpsDeviceResponse.model_validate(device).model_dump()
    return GpsDeviceWithSecretResponse(**base, device_secret=raw_secret)


async def revoke_gps_device(
    db: AsyncSession, current: AuthenticatedUser, device_id: uuid.UUID, reason: str
) -> GpsDevice:
    _require_device_admin(current)
    device = await get_gps_device(db, current, device_id)
    if device.is_revoked:
        raise ConflictError("GPS device is already revoked", code="gps_device_already_revoked")

    now = datetime.now(timezone.utc)
    device.is_active = False
    device.is_revoked = True
    device.revoked_at = now
    device.revoked_reason = reason

    db.add(
        AuditEvent(
            entity_type="gps_device",
            entity_id=device.id,
            action="gps_device_revoked",
            actor_type="user",
            actor_user_id=current.user.id,
            reason=reason,
            before_state={"is_revoked": False},
            after_state={"is_revoked": True, "revoked_at": now.isoformat()},
        )
    )
    await db.commit()
    await db.refresh(device)
    return device


async def authenticate_gps_device(
    db: AsyncSession, device_identifier: str | None, device_token: str | None
) -> GpsDevice:
    if not device_identifier or not device_token:
        raise UnauthorizedError("GPS device credentials required", code="gps_auth_required")

    device = (
        await db.execute(
            select(GpsDevice).where(GpsDevice.device_identifier == device_identifier.strip())
        )
    ).scalar_one_or_none()
    if device is None:
        raise UnauthorizedError("Invalid GPS device credentials", code="gps_auth_invalid")

    candidate_hash = _hash_device_secret(device_token.strip())
    if not hmac.compare_digest(candidate_hash, device.credential_hash):
        raise UnauthorizedError("Invalid GPS device credentials", code="gps_auth_invalid")

    if device.is_revoked:
        raise ForbiddenError("GPS device has been revoked", code="gps_device_revoked")
    if not device.is_active:
        raise ForbiddenError("GPS device is inactive", code="gps_device_inactive")
    return device


async def require_assignment_view_access(
    db: AsyncSession, current: AuthenticatedUser, assignment_id: uuid.UUID
) -> TransportAssignment:
    assignment = (
        await db.execute(select(TransportAssignment).where(TransportAssignment.id == assignment_id))
    ).scalar_one_or_none()
    if assignment is None:
        raise NotFoundError("Transport assignment not found", code="assignment_not_found")

    if current.has_any_role(
        "platform_admin",
        "admin",
        "operator",
        "logistics_coordinator",
        "verifier",
        "human_reviewer",
    ):
        return assignment

    if assignment.driver_user_id == current.user.id:
        return assignment

    user_org_ids = set(await get_user_organisation_ids(db, current.user.id))
    if not user_org_ids:
        raise ForbiddenError("Not authorized to access this assignment's tracking", code="gps_access_denied")

    donation = (
        await db.execute(select(Donation).where(Donation.id == assignment.donation_id))
    ).scalar_one_or_none()
    partner = (
        await db.execute(select(TransportPartner).where(TransportPartner.id == assignment.partner_id))
    ).scalar_one_or_none()

    allowed_orgs: set[uuid.UUID] = set()
    if donation is not None:
        allowed_orgs.add(donation.donor_organisation_id)
    if partner is not None and partner.organisation_id is not None:
        allowed_orgs.add(partner.organisation_id)
    if assignment.pickup_plan_id is not None:
        plan = (
            await db.execute(select(PickupPlan).where(PickupPlan.id == assignment.pickup_plan_id))
        ).scalar_one_or_none()
        if plan is not None:
            ngo = (
                await db.execute(select(NgoProfile).where(NgoProfile.id == plan.ngo_profile_id))
            ).scalar_one_or_none()
            if ngo is not None:
                allowed_orgs.add(ngo.organisation_id)

    if not (user_org_ids & allowed_orgs):
        raise ForbiddenError("Not authorized to access this assignment's tracking", code="gps_access_denied")
    return assignment


async def _validate_and_store_location(
    db: AsyncSession,
    *,
    assignment: TransportAssignment,
    payload: GpsLocationIngestRequest,
    provider_source: str,
    device: GpsDevice | None = None,
) -> GpsLocationRecord:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    recorded = payload.recorded_at.astimezone(timezone.utc)

    if recorded > now + timedelta(seconds=settings.gps_max_future_skew_seconds):
        raise BadRequestError("GPS timestamp is too far in the future", code="gps_future_timestamp")
    if recorded < now - timedelta(seconds=settings.gps_max_age_seconds):
        raise BadRequestError("GPS timestamp is too old", code="gps_stale_timestamp")

    if device is not None:
        if assignment.partner_id != device.partner_id:
            raise ForbiddenError(
                "GPS device is not associated with this assignment's transport partner",
                code="gps_partner_mismatch",
            )
        if assignment.vehicle_id is not None and assignment.vehicle_id != device.vehicle_id:
            raise ForbiddenError(
                "GPS device is not associated with this assignment's vehicle",
                code="gps_vehicle_mismatch",
            )

    source_tag = str(device.id) if device is not None else provider_source
    event_key = f"{assignment.id}:{source_tag}:{recorded.isoformat()}"
    dup = (
        await db.execute(select(GpsLocationRecord.id).where(GpsLocationRecord.event_key == event_key))
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError("Duplicate GPS location reading", code="duplicate_gps_location")

    # Impossible coordinate jump check against latest accepted record
    prev = (
        await db.execute(
            select(GpsLocationRecord)
            .where(
                GpsLocationRecord.assignment_id == assignment.id,
                GpsLocationRecord.validation_status == "accepted",
            )
            .order_by(GpsLocationRecord.recorded_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if prev is not None and recorded > prev.recorded_at:
        dist_km = _haversine_km(
            float(prev.latitude),
            float(prev.longitude),
            float(payload.latitude),
            float(payload.longitude),
        )
        elapsed_h = max((recorded - prev.recorded_at).total_seconds() / 3600.0, 1e-4)
        implied_speed = dist_km / elapsed_h
        if dist_km > 1.0 and implied_speed > settings.gps_max_speed_kmh:
            raise BadRequestError(
                f"Impossible coordinate jump detected ({dist_km:.1f} km at {implied_speed:.0f} km/h)",
                code="impossible_coordinate_jump",
            )

    record = GpsLocationRecord(
        device_id=device.id if device is not None else None,
        assignment_id=assignment.id,
        vehicle_id=device.vehicle_id if device is not None else assignment.vehicle_id,
        latitude=Decimal(f"{payload.latitude:.6f}"),
        longitude=Decimal(f"{payload.longitude:.6f}"),
        recorded_at=recorded,
        received_at=now,
        speed_kmh=Decimal(f"{payload.speed_kmh:.2f}") if payload.speed_kmh is not None else None,
        heading_deg=Decimal(f"{payload.heading_deg:.2f}") if payload.heading_deg is not None else None,
        accuracy_m=Decimal(f"{payload.accuracy_m:.2f}") if payload.accuracy_m is not None else None,
        provider_source=provider_source,
        validation_status="accepted",
        event_key=event_key,
    )
    db.add(record)
    if device is not None:
        device.last_seen_at = now

    if prev is None and assignment.driver_user_id is not None:
        await create_notifications_for_users(
            db,
            recipient_user_ids=[assignment.driver_user_id],
            notification_type="gps_tracking_started",
            category="logistics",
            title="Assignment tracking started",
            message=f"Location tracking started for assignment {assignment.id} ({provider_source}).",
            related_entity_type="transport_assignment",
            related_entity_id=assignment.id,
            action_url="/logistics",
            event_key=f"gps_started:{assignment.id}",
        )

    await db.commit()
    await db.refresh(record)

    gps_stream_hub.publish(
        assignment.id,
        GpsLocationResponse.model_validate(record).model_dump(mode="json"),
    )
    return record


async def ingest_device_location(
    db: AsyncSession, device: GpsDevice, payload: GpsLocationIngestRequest
) -> GpsLocationRecord:
    await _enforce_device_rate_limit(device.id)
    assignment = (
        await db.execute(select(TransportAssignment).where(TransportAssignment.id == payload.assignment_id))
    ).scalar_one_or_none()
    if assignment is None:
        raise NotFoundError("Transport assignment not found", code="assignment_not_found")
    return await _validate_and_store_location(
        db, assignment=assignment, payload=payload, provider_source="device", device=device
    )


async def ingest_device_location_batch(
    db: AsyncSession, device: GpsDevice, locations: list[GpsLocationIngestRequest]
) -> GpsLocationBatchIngestResponse:
    max_batch = get_settings().gps_max_batch_size
    if len(locations) > max_batch:
        raise BadRequestError(
            f"Batch exceeds maximum allowed size of {max_batch}",
            code="gps_batch_too_large",
        )
    await _enforce_device_rate_limit(device.id)

    accepted = 0
    duplicates = 0
    rejected = 0
    errors: list[str] = []

    for item in sorted(locations, key=lambda x: x.recorded_at):
        try:
            assignment = (
                await db.execute(
                    select(TransportAssignment).where(TransportAssignment.id == item.assignment_id)
                )
            ).scalar_one_or_none()
            if assignment is None:
                raise NotFoundError("Transport assignment not found", code="assignment_not_found")
            await _validate_and_store_location(
                db, assignment=assignment, payload=item, provider_source="device", device=device
            )
            accepted += 1
        except ConflictError:
            duplicates += 1
        except Exception as exc:
            rejected += 1
            errors.append(str(exc))

    return GpsLocationBatchIngestResponse(
        accepted=accepted,
        duplicates_skipped=duplicates,
        rejected=rejected,
        errors=errors[:10],
    )


async def submit_manual_test_location(
    db: AsyncSession,
    current: AuthenticatedUser,
    assignment_id: uuid.UUID,
    payload: GpsLocationIngestRequest,
) -> GpsLocationRecord:
    _require_device_admin(current)
    assignment = await require_assignment_view_access(db, current, assignment_id)
    override_payload = payload.model_copy(update={"assignment_id": assignment_id})
    return await _validate_and_store_location(
        db, assignment=assignment, payload=override_payload, provider_source="manual_test", device=None
    )


async def get_latest_assignment_location(
    db: AsyncSession, current: AuthenticatedUser, assignment_id: uuid.UUID
) -> GpsLocationRecord | None:
    await require_assignment_view_access(db, current, assignment_id)
    return (
        await db.execute(
            select(GpsLocationRecord)
            .where(GpsLocationRecord.assignment_id == assignment_id)
            .order_by(GpsLocationRecord.recorded_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def get_assignment_location_history(
    db: AsyncSession,
    current: AuthenticatedUser,
    assignment_id: uuid.UUID,
    *,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[GpsLocationRecord], int]:
    await require_assignment_view_access(db, current, assignment_id)
    total = int(
        (
            await db.execute(
                select(func.count(GpsLocationRecord.id)).where(
                    GpsLocationRecord.assignment_id == assignment_id
                )
            )
        ).scalar_one()
        or 0
    )
    rows = list(
        (
            await db.execute(
                select(GpsLocationRecord)
                .where(GpsLocationRecord.assignment_id == assignment_id)
                .order_by(GpsLocationRecord.recorded_at.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    return rows, total


async def get_vehicle_tracking_summary(
    db: AsyncSession, current: AuthenticatedUser, vehicle_id: uuid.UUID
) -> dict[str, Any]:
    _require_device_admin(current)
    vehicle = (await db.execute(select(Vehicle).where(Vehicle.id == vehicle_id))).scalar_one_or_none()
    if vehicle is None:
        raise NotFoundError("Vehicle not found", code="vehicle_not_found")
    device = (
        await db.execute(
            select(GpsDevice)
            .where(GpsDevice.vehicle_id == vehicle_id, GpsDevice.is_revoked.is_(False))
            .order_by(GpsDevice.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    latest = (
        await db.execute(
            select(GpsLocationRecord)
            .where(GpsLocationRecord.vehicle_id == vehicle_id)
            .order_by(GpsLocationRecord.recorded_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return {
        "vehicle_id": str(vehicle.id),
        "registration_plate": vehicle.registration_plate,
        "device": GpsDeviceResponse.model_validate(device).model_dump() if device else None,
        "latest_location": GpsLocationResponse.model_validate(latest).model_dump() if latest else None,
    }


async def get_gps_tracking_status(db: AsyncSession) -> GpsTrackingStatusResponse:
    settings = get_settings()
    provider = get_gps_provider()
    active_devices = int(
        (
            await db.execute(
                select(func.count(GpsDevice.id)).where(
                    GpsDevice.is_active.is_(True), GpsDevice.is_revoked.is_(False)
                )
            )
        ).scalar_one()
        or 0
    )
    revoked_devices = int(
        (
            await db.execute(
                select(func.count(GpsDevice.id)).where(GpsDevice.is_revoked.is_(True))
            )
        ).scalar_one()
        or 0
    )
    return GpsTrackingStatusResponse(
        configured_mode=settings.gps_tracking_mode,
        provider_name=provider.provider_name,
        stale_after_seconds=settings.gps_stale_after_seconds,
        max_speed_kmh=settings.gps_max_speed_kmh,
        active_devices=active_devices,
        revoked_devices=revoked_devices,
    )


async def get_assignment_live_progress(
    db: AsyncSession, current: AuthenticatedUser, assignment_id: uuid.UUID
) -> GpsAssignmentProgressResponse:
    assignment = await require_assignment_view_access(db, current, assignment_id)
    settings = get_settings()
    now = datetime.now(timezone.utc)

    latest = (
        await db.execute(
            select(GpsLocationRecord)
            .where(GpsLocationRecord.assignment_id == assignment.id)
            .order_by(GpsLocationRecord.recorded_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    device: GpsDevice | None = None
    if latest is not None and latest.device_id is not None:
        device = (
            await db.execute(select(GpsDevice).where(GpsDevice.id == latest.device_id))
        ).scalar_one_or_none()
    elif assignment.vehicle_id is not None:
        device = (
            await db.execute(
                select(GpsDevice)
                .where(
                    GpsDevice.vehicle_id == assignment.vehicle_id,
                    GpsDevice.is_revoked.is_(False),
                )
                .order_by(GpsDevice.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()

    if latest is not None:
        if latest.provider_source == "device":
            badge = "LIVE GPS"
        elif latest.provider_source == "manual_test":
            badge = "MANUAL TEST"
        else:
            badge = "SIMULATION"
        is_stale = (now - latest.recorded_at).total_seconds() > settings.gps_stale_after_seconds
    else:
        badge = "SIMULATION" if assignment.execution_mode == "simulation" else "LIVE GPS"
        is_stale = False

    device_connected = bool(
        device is not None
        and device.is_active
        and not device.is_revoked
        and device.last_seen_at is not None
        and (now - device.last_seen_at).total_seconds() <= settings.gps_stale_after_seconds
    )

    stops: list[GpsRouteStopProgress] = []
    if assignment.pickup_plan_id is not None:
        plan = (
            await db.execute(select(PickupPlan).where(PickupPlan.id == assignment.pickup_plan_id))
        ).scalar_one_or_none()
        if plan is not None:
            pickup_loc = (
                await db.execute(select(Location).where(Location.id == plan.pickup_location_id))
            ).scalar_one_or_none()
            dropoff_loc = (
                await db.execute(select(Location).where(Location.id == plan.dropoff_location_id))
            ).scalar_one_or_none()
            picked = assignment.status in ("picked_up", "in_transit", "delivered")
            delivered = assignment.status == "delivered"
            if pickup_loc and pickup_loc.latitude is not None and pickup_loc.longitude is not None:
                stops.append(
                    GpsRouteStopProgress(
                        stop_type="pickup",
                        location_id=pickup_loc.id,
                        label=pickup_loc.label or "Pickup Location",
                        city=pickup_loc.city,
                        latitude=pickup_loc.latitude,
                        longitude=pickup_loc.longitude,
                        status="completed" if picked else "pending",
                    )
                )
            if dropoff_loc and dropoff_loc.latitude is not None and dropoff_loc.longitude is not None:
                stops.append(
                    GpsRouteStopProgress(
                        stop_type="dropoff",
                        location_id=dropoff_loc.id,
                        label=dropoff_loc.label or "Dropoff NGO",
                        city=dropoff_loc.city,
                        latitude=dropoff_loc.latitude,
                        longitude=dropoff_loc.longitude,
                        status="completed" if delivered else "pending",
                    )
                )

    completed_stops = sum(1 for s in stops if s.status == "completed")
    total_stops = len(stops)
    progress_pct = int(round((completed_stops / total_stops) * 100)) if total_stops > 0 else 0

    remaining_km: float | None = None
    eta_min: int | None = None
    eta_at: datetime | None = None
    is_road = False
    estimate_note: str | None = None

    pending_stops = [s for s in stops if s.status == "pending"]
    if latest is not None and pending_stops:
        fallback = HaversineFallbackProvider(
            settings.routing_detour_factor, settings.routing_avg_speed_kmh
        )
        osrm_provider = (
            OSRMProvider(settings.osrm_base_url, settings.routing_timeout_s)
            if settings.routing_provider == "osrm"
            else None
        )
        cur_lat, cur_lon = float(latest.latitude), float(latest.longitude)
        total_d = 0.0
        total_m = 0
        is_road = osrm_provider is not None
        for stop in pending_stops:
            if osrm_provider is not None:
                try:
                    d_km, d_min = await osrm_provider.estimate_leg(
                        cur_lat, cur_lon, float(stop.latitude), float(stop.longitude)
                    )
                except Exception:
                    is_road = False
                    d_km, d_min = await fallback.estimate_leg(
                        cur_lat, cur_lon, float(stop.latitude), float(stop.longitude)
                    )
            else:
                is_road = False
                d_km, d_min = await fallback.estimate_leg(
                    cur_lat, cur_lon, float(stop.latitude), float(stop.longitude)
                )
            total_d += d_km
            total_m += d_min
            cur_lat, cur_lon = float(stop.latitude), float(stop.longitude)
        remaining_km = round(total_d, 2)
        eta_min = total_m
        eta_at = now + timedelta(minutes=total_m)
        estimate_note = (
            "Estimated road distance via OSRM; human delivery confirmation remains mandatory."
            if is_road
            else "Estimated geodesic distance (Haversine fallback, not measured road distance); human delivery confirmation remains mandatory."
        )

    return GpsAssignmentProgressResponse(
        assignment_id=assignment.id,
        assignment_status=assignment.status,
        execution_mode=assignment.execution_mode,
        tracking_source_badge=badge,  # type: ignore[arg-type]
        device_id=device.id if device else None,
        device_connected=device_connected,
        is_stale=is_stale,
        last_gps_update_at=latest.recorded_at if latest else None,
        latest_location=GpsLocationResponse.model_validate(latest) if latest else None,
        stops=stops,
        completed_stops=completed_stops,
        total_stops=total_stops,
        progress_pct=progress_pct,
        remaining_distance_km=remaining_km,
        estimated_duration_min=eta_min,
        estimated_arrival_at=eta_at,
        is_road_distance=is_road,
        estimate_note=estimate_note,
        delivery_confirmed=assignment.status == "delivered" and assignment.delivered_at is not None,
    )
