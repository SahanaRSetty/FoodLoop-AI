"""Transport booking lifecycle, idempotency, cancellation, retry, and GPS integration."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_user_organisation_ids
from app.core.errors import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.database.models import (
    AuditEvent,
    Donation,
    GpsLocationRecord,
    NgoProfile,
    PickupPlan,
    TransportAssignment,
    TransportBooking,
    TransportBookingStatusHistory,
    TransportPartner,
    Vehicle,
)
from app.database.models.constants import BOOKING_TERMINAL_STATUSES, BOOKING_TRANSITIONS
from app.schemas.bookings import (
    TransportBookingAdminStatsResponse,
    TransportBookingCreateRequest,
    TransportBookingDetailResponse,
    TransportBookingResponse,
    TransportBookingRetryRequest,
    TransportBookingStatusHistoryResponse,
    TransportProviderItemResponse,
    TransportProviderStatusResponse,
)
from app.schemas.gps import GpsLocationResponse
from app.services.gps import require_assignment_view_access
from app.services.notifications import create_notifications_for_users
from app.services.transport_providers import (
    TransportProviderError,
    get_transport_provider,
    list_transport_providers,
)

_ACTIVE_EXCLUDE = ("cancelled", "failed", "completed")


def _require_booking_operator(current: AuthenticatedUser) -> None:
    if not current.has_any_role("platform_admin", "admin", "operator", "logistics_coordinator"):
        raise ForbiddenError(
            "Transport booking operations require platform_admin, admin, operator, or logistics_coordinator role",
            code="booking_permission_denied",
        )


def _validate_transition(from_status: str, to_status: str) -> None:
    allowed = BOOKING_TRANSITIONS.get(from_status, ())
    if to_status not in allowed:
        raise BadRequestError(
            f"Invalid booking transition from '{from_status}' to '{to_status}'",
            code="invalid_booking_transition",
        )


async def _notify_booking_stakeholders(
    db: AsyncSession,
    *,
    booking: TransportBooking,
    assignment: TransportAssignment,
    actor_user_id: uuid.UUID,
    notification_type: str,
    title: str,
    message: str,
    event_key: str,
) -> None:
    recipients: list[uuid.UUID] = [actor_user_id]
    if assignment.driver_user_id is not None:
        recipients.append(assignment.driver_user_id)
    if booking.created_by_user_id is not None:
        recipients.append(booking.created_by_user_id)
    await create_notifications_for_users(
        db,
        recipient_user_ids=recipients,
        notification_type=notification_type,
        category="logistics",
        title=f"[SIMULATION] {title}",
        message=message,
        related_entity_type="transport_booking",
        related_entity_id=booking.id,
        action_url="/logistics",
        event_key=event_key,
    )


def get_provider_status_payload() -> TransportProviderStatusResponse:
    providers = [
        TransportProviderItemResponse(
            provider_id=p.provider_id,
            name=p.name,
            provider_mode=p.provider_mode,
            is_available=p.is_available,
            is_default=p.is_default,
            description=p.description,
        )
        for p in list_transport_providers()
    ]
    return TransportProviderStatusResponse(
        active_provider_id="simulation_sandbox",
        active_mode="simulation",
        live_booking_enabled=False,
        sandbox_healthy=True,
        providers=providers,
    )


async def request_transport_booking(
    db: AsyncSession,
    current: AuthenticatedUser,
    payload: TransportBookingCreateRequest,
    *,
    idempotency_key: str | None = None,
) -> TransportBookingDetailResponse:
    _require_booking_operator(current)

    # Reject live provider explicitly
    provider = get_transport_provider(payload.provider_id)
    if provider.provider_mode != "simulation" or not provider.is_available:
        raise ForbiddenError(
            "Live external transport booking is disabled in DEMO mode.",
            code="live_transport_disabled",
        )

    if idempotency_key:
        existing_idem = (
            await db.execute(
                select(TransportBooking).where(TransportBooking.idempotency_key == idempotency_key)
            )
        ).scalar_one_or_none()
        if existing_idem is not None:
            return await get_transport_booking_detail(db, current, existing_idem.id)

    assignment = (
        await db.execute(
            select(TransportAssignment)
            .where(TransportAssignment.id == payload.assignment_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if assignment is None:
        raise NotFoundError("Transport assignment not found", code="assignment_not_found")

    active_existing = (
        await db.execute(
            select(TransportBooking).where(
                TransportBooking.assignment_id == assignment.id,
                TransportBooking.status.not_in(_ACTIVE_EXCLUDE),
            )
        )
    ).scalar_one_or_none()
    if active_existing is not None:
        raise ConflictError(
            f"An active booking ({active_existing.internal_reference}) already exists for this assignment.",
            code="duplicate_active_booking",
        )

    partner = (
        await db.execute(select(TransportPartner).where(TransportPartner.id == assignment.partner_id))
    ).scalar_one()
    if not partner.is_active:
        raise ConflictError("Transport partner is inactive", code="partner_inactive")

    target_vehicle_id = payload.vehicle_id or assignment.vehicle_id
    if target_vehicle_id is not None:
        vehicle = (
            await db.execute(
                select(Vehicle).where(
                    Vehicle.id == target_vehicle_id,
                    Vehicle.partner_id == partner.id,
                )
            )
        ).scalar_one_or_none()
        if vehicle is None or not vehicle.is_active:
            raise BadRequestError(
                "Selected vehicle is unavailable or does not belong to the assignment partner",
                code="vehicle_unavailable",
            )

    pickup_loc_id = None
    delivery_loc_id = None
    sched_pickup = None
    est_delivery = None
    if assignment.pickup_plan_id is not None:
        plan = (
            await db.execute(select(PickupPlan).where(PickupPlan.id == assignment.pickup_plan_id))
        ).scalar_one_or_none()
        if plan is not None:
            pickup_loc_id = plan.pickup_location_id
            delivery_loc_id = plan.dropoff_location_id
            sched_pickup = plan.scheduled_pickup_at
            est_delivery = plan.scheduled_dropoff_at

    internal_ref = f"BK-DEMO-{uuid.uuid4().hex[:8].upper()}"
    booking = TransportBooking(
        assignment_id=assignment.id,
        partner_id=partner.id,
        vehicle_id=target_vehicle_id,
        provider_id=provider.provider_id,
        provider_mode="simulation",
        internal_reference=internal_ref,
        status="draft",
        simulation_label="SIMULATION",
        pickup_location_id=pickup_loc_id,
        delivery_location_id=delivery_loc_id,
        scheduled_pickup_at=sched_pickup,
        estimated_delivery_at=est_delivery,
        idempotency_key=idempotency_key,
        request_metadata={
            "simulate_outcome": payload.simulate_outcome,
            "notes": payload.notes,
        },
        created_by_user_id=current.user.id,
    )
    db.add(booking)
    await db.flush()

    db.add(
        TransportBookingStatusHistory(
            booking_id=booking.id,
            from_status=None,
            to_status="draft",
            actor_type="user",
            actor_user_id=current.user.id,
            reason="Booking draft created",
            simulation_label="SIMULATION",
        )
    )

    try:
        res = await provider.create_booking(
            internal_reference=internal_ref,
            assignment_id=assignment.id,
            partner_name=partner.name,
            vehicle_id=target_vehicle_id,
            simulate_outcome=payload.simulate_outcome,
        )
        booking.status = "requested"
        booking.provider_booking_reference = res.provider_booking_reference
        booking.response_metadata = res.normalized_payload
        db.add(
            TransportBookingStatusHistory(
                booking_id=booking.id,
                from_status="draft",
                to_status="requested",
                actor_type="user",
                actor_user_id=current.user.id,
                reason=f"Sandbox booking requested ({res.provider_booking_reference})",
                simulation_label="SIMULATION",
            )
        )
        db.add(
            AuditEvent(
                entity_type="transport_booking",
                entity_id=booking.id,
                action="booking_requested",
                actor_type="user",
                actor_user_id=current.user.id,
                after_state={
                    "internal_reference": booking.internal_reference,
                    "provider_booking_reference": booking.provider_booking_reference,
                    "status": booking.status,
                    "simulation_label": "SIMULATION",
                },
            )
        )
        await _notify_booking_stakeholders(
            db,
            booking=booking,
            assignment=assignment,
            actor_user_id=current.user.id,
            notification_type="transport_booking_requested",
            title=f"Booking requested ({booking.internal_reference})",
            message=f"Simulated booking {booking.provider_booking_reference} requested. No real vehicle booked.",
            event_key=f"booking_requested:{booking.id}",
        )
    except TransportProviderError as exc:
        booking.status = "failed"
        booking.failure_reason = exc.message
        booking.response_metadata = {"error_code": exc.code, "message": exc.message, "simulation": True}
        db.add(
            TransportBookingStatusHistory(
                booking_id=booking.id,
                from_status="draft",
                to_status="failed",
                actor_type="system",
                actor_user_id=current.user.id,
                reason=exc.message,
                simulation_label="SIMULATION",
            )
        )
        db.add(
            AuditEvent(
                entity_type="transport_booking",
                entity_id=booking.id,
                action="booking_failed",
                actor_type="system",
                actor_user_id=current.user.id,
                reason=exc.message,
                after_state={"status": "failed", "failure_reason": exc.message},
            )
        )
        await _notify_booking_stakeholders(
            db,
            booking=booking,
            assignment=assignment,
            actor_user_id=current.user.id,
            notification_type="transport_booking_failed",
            title=f"Booking failed ({booking.internal_reference})",
            message=f"Simulated booking failed: {exc.message}",
            event_key=f"booking_failed:{booking.id}",
        )

    await db.commit()
    return await get_transport_booking_detail(db, current, booking.id)


async def confirm_transport_booking(
    db: AsyncSession,
    current: AuthenticatedUser,
    booking_id: uuid.UUID,
    reason: str | None = None,
) -> TransportBookingDetailResponse:
    _require_booking_operator(current)
    booking = (
        await db.execute(
            select(TransportBooking).where(TransportBooking.id == booking_id).with_for_update()
        )
    ).scalar_one_or_none()
    if booking is None:
        raise NotFoundError("Transport booking not found", code="booking_not_found")

    _validate_transition(booking.status, "confirmed")
    provider = get_transport_provider(booking.provider_id)
    res = await provider.confirm_booking(
        provider_booking_reference=booking.provider_booking_reference or booking.internal_reference
    )
    prev_status = booking.status
    booking.status = "confirmed"
    booking.response_metadata = {**(booking.response_metadata or {}), **res.normalized_payload}

    db.add(
        TransportBookingStatusHistory(
            booking_id=booking.id,
            from_status=prev_status,
            to_status="confirmed",
            actor_type="user",
            actor_user_id=current.user.id,
            reason=reason or "Confirmed in local simulation sandbox",
            simulation_label="SIMULATION",
        )
    )
    db.add(
        AuditEvent(
            entity_type="transport_booking",
            entity_id=booking.id,
            action="booking_confirmed",
            actor_type="user",
            actor_user_id=current.user.id,
            reason=reason,
            before_state={"status": prev_status},
            after_state={"status": "confirmed", "simulation_label": "SIMULATION"},
        )
    )
    assignment = (
        await db.execute(select(TransportAssignment).where(TransportAssignment.id == booking.assignment_id))
    ).scalar_one()
    await _notify_booking_stakeholders(
        db,
        booking=booking,
        assignment=assignment,
        actor_user_id=current.user.id,
        notification_type="transport_booking_confirmed",
        title=f"Booking confirmed ({booking.internal_reference})",
        message=f"Simulated booking {booking.provider_booking_reference} confirmed. No real vehicle dispatched.",
        event_key=f"booking_confirmed:{booking.id}",
    )
    await db.commit()
    return await get_transport_booking_detail(db, current, booking.id)


async def cancel_transport_booking(
    db: AsyncSession,
    current: AuthenticatedUser,
    booking_id: uuid.UUID,
    reason: str,
) -> TransportBookingDetailResponse:
    _require_booking_operator(current)
    booking = (
        await db.execute(
            select(TransportBooking).where(TransportBooking.id == booking_id).with_for_update()
        )
    ).scalar_one_or_none()
    if booking is None:
        raise NotFoundError("Transport booking not found", code="booking_not_found")
    if booking.status in BOOKING_TERMINAL_STATUSES:
        raise ConflictError(
            f"Booking in terminal status '{booking.status}' cannot be cancelled.",
            code="booking_terminal_status",
        )

    _validate_transition(booking.status, "cancelled")
    provider = get_transport_provider(booking.provider_id)
    res = await provider.cancel_booking(
        provider_booking_reference=booking.provider_booking_reference or booking.internal_reference,
        reason=reason,
    )
    now = datetime.now(timezone.utc)
    prev_status = booking.status
    booking.status = "cancelled"
    booking.cancelled_at = now
    booking.cancellation_reason = reason
    booking.response_metadata = {**(booking.response_metadata or {}), **res.normalized_payload}

    db.add(
        TransportBookingStatusHistory(
            booking_id=booking.id,
            from_status=prev_status,
            to_status="cancelled",
            actor_type="user",
            actor_user_id=current.user.id,
            reason=reason,
            simulation_label="SIMULATION",
        )
    )
    db.add(
        AuditEvent(
            entity_type="transport_booking",
            entity_id=booking.id,
            action="booking_cancelled",
            actor_type="user",
            actor_user_id=current.user.id,
            reason=reason,
            before_state={"status": prev_status},
            after_state={"status": "cancelled", "cancelled_at": now.isoformat()},
        )
    )
    assignment = (
        await db.execute(select(TransportAssignment).where(TransportAssignment.id == booking.assignment_id))
    ).scalar_one()
    await _notify_booking_stakeholders(
        db,
        booking=booking,
        assignment=assignment,
        actor_user_id=current.user.id,
        notification_type="transport_booking_cancelled",
        title=f"Booking cancelled ({booking.internal_reference})",
        message=f"Simulated booking {booking.internal_reference} was cancelled. Reason: {reason}",
        event_key=f"booking_cancelled:{booking.id}",
    )
    await db.commit()
    return await get_transport_booking_detail(db, current, booking.id)


async def retry_transport_booking(
    db: AsyncSession,
    current: AuthenticatedUser,
    booking_id: uuid.UUID,
    payload: TransportBookingRetryRequest,
) -> TransportBookingDetailResponse:
    _require_booking_operator(current)
    booking = (
        await db.execute(
            select(TransportBooking).where(TransportBooking.id == booking_id).with_for_update()
        )
    ).scalar_one_or_none()
    if booking is None:
        raise NotFoundError("Transport booking not found", code="booking_not_found")
    if booking.status != "failed":
        raise BadRequestError(
            "Only bookings in 'failed' status can be retried.",
            code="booking_not_retryable",
        )

    provider = get_transport_provider(booking.provider_id)
    partner = (
        await db.execute(select(TransportPartner).where(TransportPartner.id == booking.partner_id))
    ).scalar_one()
    assignment = (
        await db.execute(select(TransportAssignment).where(TransportAssignment.id == booking.assignment_id))
    ).scalar_one()

    now_ts = int(datetime.now(timezone.utc).timestamp())
    try:
        res = await provider.create_booking(
            internal_reference=booking.internal_reference,
            assignment_id=booking.assignment_id,
            partner_name=partner.name,
            vehicle_id=booking.vehicle_id,
            simulate_outcome=payload.simulate_outcome,
        )
        booking.status = "requested"
        booking.failure_reason = None
        booking.provider_booking_reference = res.provider_booking_reference
        booking.response_metadata = res.normalized_payload
        db.add(
            TransportBookingStatusHistory(
                booking_id=booking.id,
                from_status="failed",
                to_status="requested",
                actor_type="user",
                actor_user_id=current.user.id,
                reason=payload.reason or "Retry succeeded in simulation sandbox",
                simulation_label="SIMULATION",
            )
        )
        db.add(
            AuditEvent(
                entity_type="transport_booking",
                entity_id=booking.id,
                action="booking_retry_succeeded",
                actor_type="user",
                actor_user_id=current.user.id,
                reason=payload.reason,
                after_state={"status": "requested", "provider_booking_reference": res.provider_booking_reference},
            )
        )
        await _notify_booking_stakeholders(
            db,
            booking=booking,
            assignment=assignment,
            actor_user_id=current.user.id,
            notification_type="transport_booking_retried",
            title=f"Booking retry succeeded ({booking.internal_reference})",
            message=f"Simulated retry succeeded: {res.provider_booking_reference}",
            event_key=f"booking_retry_ok:{booking.id}:{now_ts}",
        )
    except TransportProviderError as exc:
        booking.failure_reason = exc.message
        booking.response_metadata = {"error_code": exc.code, "message": exc.message, "simulation": True}
        db.add(
            AuditEvent(
                entity_type="transport_booking",
                entity_id=booking.id,
                action="booking_retry_failed",
                actor_type="system",
                actor_user_id=current.user.id,
                reason=exc.message,
                after_state={"status": "failed", "failure_reason": exc.message},
            )
        )
        await _notify_booking_stakeholders(
            db,
            booking=booking,
            assignment=assignment,
            actor_user_id=current.user.id,
            notification_type="transport_booking_retried",
            title=f"Booking retry failed ({booking.internal_reference})",
            message=f"Simulated retry failed: {exc.message}",
            event_key=f"booking_retry_fail:{booking.id}:{now_ts}",
        )

    await db.commit()
    return await get_transport_booking_detail(db, current, booking.id)


async def list_transport_bookings(
    db: AsyncSession,
    current: AuthenticatedUser,
    *,
    assignment_id: uuid.UUID | None = None,
    status_filter: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[TransportBooking], int]:
    stmt = select(TransportBooking)
    count_stmt = select(func.count(TransportBooking.id))

    if not current.has_any_role(
        "platform_admin",
        "admin",
        "operator",
        "logistics_coordinator",
        "verifier",
        "human_reviewer",
    ):
        user_org_ids = await get_user_organisation_ids(db, current.user.id)
        if not user_org_ids:
            return [], 0
        # Filter bookings whose assignment belongs to donor org, NGO org, or partner org
        donor_assign = (
            select(TransportAssignment.id)
            .join(Donation, Donation.id == TransportAssignment.donation_id)
            .where(Donation.donor_organisation_id.in_(user_org_ids))
        )
        ngo_assign = (
            select(TransportAssignment.id)
            .join(PickupPlan, PickupPlan.id == TransportAssignment.pickup_plan_id)
            .join(NgoProfile, NgoProfile.id == PickupPlan.ngo_profile_id)
            .where(NgoProfile.organisation_id.in_(user_org_ids))
        )
        partner_assign = (
            select(TransportAssignment.id)
            .join(TransportPartner, TransportPartner.id == TransportAssignment.partner_id)
            .where(TransportPartner.organisation_id.in_(user_org_ids))
        )
        allowed_ids = donor_assign.union(ngo_assign, partner_assign)
        stmt = stmt.where(TransportBooking.assignment_id.in_(allowed_ids))
        count_stmt = count_stmt.where(TransportBooking.assignment_id.in_(allowed_ids))

    if assignment_id is not None:
        stmt = stmt.where(TransportBooking.assignment_id == assignment_id)
        count_stmt = count_stmt.where(TransportBooking.assignment_id == assignment_id)
    if status_filter:
        stmt = stmt.where(TransportBooking.status == status_filter)
        count_stmt = count_stmt.where(TransportBooking.status == status_filter)

    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    rows = list(
        (
            await db.execute(
                stmt.order_by(TransportBooking.created_at.desc()).limit(limit).offset(offset)
            )
        )
        .scalars()
        .all()
    )
    return rows, total


async def get_transport_booking_detail(
    db: AsyncSession, current: AuthenticatedUser, booking_id: uuid.UUID
) -> TransportBookingDetailResponse:
    booking = (
        await db.execute(select(TransportBooking).where(TransportBooking.id == booking_id))
    ).scalar_one_or_none()
    if booking is None:
        raise NotFoundError("Transport booking not found", code="booking_not_found")

    assignment = await require_assignment_view_access(db, current, booking.assignment_id)
    partner = (
        await db.execute(select(TransportPartner).where(TransportPartner.id == booking.partner_id))
    ).scalar_one_or_none()
    vehicle = (
        await db.execute(select(Vehicle).where(Vehicle.id == booking.vehicle_id))
        if booking.vehicle_id
        else None
    )
    vehicle_row = vehicle.scalar_one_or_none() if vehicle is not None else None

    history_rows = (
        await db.execute(
            select(TransportBookingStatusHistory)
            .where(TransportBookingStatusHistory.booking_id == booking.id)
            .order_by(TransportBookingStatusHistory.created_at.asc())
        )
    ).scalars().all()

    latest_gps = (
        await db.execute(
            select(GpsLocationRecord)
            .where(GpsLocationRecord.assignment_id == booking.assignment_id)
            .order_by(GpsLocationRecord.recorded_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    gps_badge: str | None = None
    if latest_gps is not None:
        if latest_gps.provider_source == "device":
            gps_badge = "LIVE GPS"
        elif latest_gps.provider_source == "manual_test":
            gps_badge = "MANUAL TEST"
        else:
            gps_badge = "SIMULATION"

    base = TransportBookingResponse.model_validate(booking).model_dump()
    return TransportBookingDetailResponse(
        **base,
        partner_name=partner.name if partner else None,
        vehicle_type=vehicle_row.vehicle_type if vehicle_row else None,
        donation_id=assignment.donation_id,
        latest_gps_location=GpsLocationResponse.model_validate(latest_gps) if latest_gps else None,
        gps_source_badge=gps_badge,
        history=[TransportBookingStatusHistoryResponse.model_validate(h) for h in history_rows],
    )


async def get_booking_history(
    db: AsyncSession, current: AuthenticatedUser, booking_id: uuid.UUID
) -> list[TransportBookingStatusHistoryResponse]:
    detail = await get_transport_booking_detail(db, current, booking_id)
    return detail.history


async def get_admin_booking_stats(db: AsyncSession) -> TransportBookingAdminStatsResponse:
    total = int((await db.execute(select(func.count(TransportBooking.id)))).scalar_one() or 0)
    active = int(
        (
            await db.execute(
                select(func.count(TransportBooking.id)).where(
                    TransportBooking.status.not_in(_ACTIVE_EXCLUDE)
                )
            )
        ).scalar_one()
        or 0
    )
    confirmed = int(
        (
            await db.execute(
                select(func.count(TransportBooking.id)).where(TransportBooking.status == "confirmed")
            )
        ).scalar_one()
        or 0
    )
    cancelled = int(
        (
            await db.execute(
                select(func.count(TransportBooking.id)).where(TransportBooking.status == "cancelled")
            )
        ).scalar_one()
        or 0
    )
    failed = int(
        (
            await db.execute(
                select(func.count(TransportBooking.id)).where(TransportBooking.status == "failed")
            )
        ).scalar_one()
        or 0
    )
    recent_failed = (
        await db.execute(
            select(TransportBooking)
            .where(TransportBooking.status == "failed")
            .order_by(TransportBooking.created_at.desc())
            .limit(10)
        )
    ).scalars().all()
    return TransportBookingAdminStatsResponse(
        total_bookings=total,
        active_bookings=active,
        confirmed_bookings=confirmed,
        cancelled_bookings=cancelled,
        failed_bookings=failed,
        recent_failed_bookings=[TransportBookingResponse.model_validate(r) for r in recent_failed],
    )
