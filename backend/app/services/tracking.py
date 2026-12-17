"""Event-based pickup and delivery tracking service (Phase 11)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser
from app.core.errors import ConflictError, ForbiddenError
from app.database.actor import set_db_actor
from app.database.models import (
    AssignmentStatusHistory,
    AuditEvent,
    Donation,
    TransportSimulationRecord,
)
from app.schemas.tracking import (
    AssignmentTrackingResponse,
    TrackingEventCreate,
    TrackingTimelineItem,
)
from app.services.logistics import get_transport_assignment
from app.services.notifications import dispatch_notification_emails, notify_org_members

_EVENT_TO_STATUS: dict[str, str] = {
    "picked_up": "picked_up",
    "in_transit": "in_transit",
    "delivered": "delivered",
    "failed": "failed",
    "cancelled": "cancelled",
}


async def record_tracking_event(
    db: AsyncSession,
    current: AuthenticatedUser,
    assignment_id: uuid.UUID,
    payload: TrackingEventCreate,
) -> AssignmentTrackingResponse:
    if not current.has_any_role("admin", "operator", "logistics_coordinator", "volunteer"):
        raise ForbiddenError("Not authorized to record transport tracking events")

    assignment = await get_transport_assignment(db, current, assignment_id)
    now = datetime.now(timezone.utc)

    # Reject duplicate status-changing events
    target_status = _EVENT_TO_STATUS.get(payload.event_type)
    if target_status and assignment.status == target_status:
        raise ConflictError(f"Duplicate tracking event: assignment is already in '{target_status}' status")

    if payload.event_type == "driver_assigned" and payload.driver_user_id is not None:
        assignment.driver_user_id = payload.driver_user_id
    if payload.event_type == "vehicle_assigned" and payload.vehicle_id is not None:
        assignment.vehicle_id = payload.vehicle_id

    if target_status is not None:
        donation = (
            await db.execute(select(Donation).where(Donation.id == assignment.donation_id))
        ).scalar_one()
        await set_db_actor(
            db,
            actor_type="user",
            actor_user_id=current.user.id,
            reason=payload.reason or f"Tracking event: {payload.event_type}",
        )
        assignment.status = target_status
        if target_status == "picked_up" and assignment.picked_up_at is None:
            assignment.picked_up_at = now
        if target_status == "delivered" and assignment.delivered_at is None:
            assignment.delivered_at = now

        if target_status in ("picked_up", "in_transit") and donation.status == "pickup_scheduled":
            donation.status = "in_transit"
        elif target_status == "delivered" and donation.status == "in_transit":
            donation.status = "delivered"

    if assignment.execution_mode == "simulation":
        db.add(
            TransportSimulationRecord(
                assignment_id=assignment.id,
                simulation_label="SIMULATION",
                event_type=payload.event_type,
                simulated_at=now,
                payload={"reason": payload.reason, **(payload.metadata or {})},
            )
        )

    db.add(
        AuditEvent(
            entity_type="transport_tracking",
            entity_id=assignment.id,
            action=payload.event_type,
            actor_type="user",
            actor_user_id=current.user.id,
            reason=payload.reason,
            after_state={"status": assignment.status, "execution_mode": assignment.execution_mode},
        )
    )

    try:
        await db.flush()
        notif_ids: list[uuid.UUID] = []
        if payload.event_type in ("picked_up", "delivered"):
            sim_prefix = "SIMULATION: " if assignment.execution_mode == "simulation" else ""
            notif_ids = await notify_org_members(
                db,
                organisation_id=donation.donor_organisation_id,
                notification_type=f"transport_{payload.event_type}",
                category="logistics",
                title=f"{sim_prefix}Shipment {payload.event_type.replace('_', ' ')}: {donation.title}",
                message=f"{sim_prefix}Tracking event '{payload.event_type}' recorded for '{donation.title}'.",
                event_key=f"tracking:{assignment.id}:{payload.event_type}",
                related_entity_type="transport_assignment",
                related_entity_id=assignment.id,
                action_url="/logistics",
                metadata={
                    "donation_id": str(donation.id),
                    "assignment_id": str(assignment.id),
                    "execution_mode": assignment.execution_mode,
                },
            )
        await db.commit()
    except DBAPIError as exc:
        await db.rollback()
        raise ConflictError(f"Invalid tracking transition: {exc.orig}") from exc

    await dispatch_notification_emails(db, notif_ids)
    return await get_assignment_tracking(db, current, assignment.id)


async def get_assignment_tracking(
    db: AsyncSession,
    current: AuthenticatedUser,
    assignment_id: uuid.UUID,
) -> AssignmentTrackingResponse:
    assignment = await get_transport_assignment(db, current, assignment_id)
    sim_label = "SIMULATION" if assignment.execution_mode == "simulation" else "LIVE"

    hist_rows = (
        await db.execute(
            select(AssignmentStatusHistory)
            .where(AssignmentStatusHistory.assignment_id == assignment.id)
            .order_by(AssignmentStatusHistory.created_at)
        )
    ).scalars().all()

    audit_rows = (
        await db.execute(
            select(AuditEvent)
            .where(AuditEvent.entity_type == "transport_tracking", AuditEvent.entity_id == assignment.id)
            .order_by(AuditEvent.created_at)
        )
    ).scalars().all()

    timeline: list[TrackingTimelineItem] = []
    for h in hist_rows:
        timeline.append(
            TrackingTimelineItem(
                event_id=h.id,
                event_type=f"status_{h.to_status}",
                from_status=h.from_status,
                to_status=h.to_status,
                actor_type=h.actor_type,
                actor_user_id=h.actor_user_id,
                reason=h.reason,
                simulation_label=sim_label,
                occurred_at=h.created_at,
            )
        )
    for a in audit_rows:
        if a.action not in _EVENT_TO_STATUS:
            timeline.append(
                TrackingTimelineItem(
                    event_id=a.id,
                    event_type=a.action,
                    actor_type=a.actor_type,
                    actor_user_id=a.actor_user_id,
                    reason=a.reason,
                    simulation_label=sim_label,
                    occurred_at=a.created_at,
                )
            )
    timeline.sort(key=lambda item: item.occurred_at)

    return AssignmentTrackingResponse(
        assignment_id=assignment.id,
        donation_id=assignment.donation_id,
        current_status=assignment.status,
        execution_mode=assignment.execution_mode,
        simulation_label=sim_label,
        assigned_at=assignment.assigned_at,
        picked_up_at=assignment.picked_up_at,
        delivered_at=assignment.delivered_at,
        timeline=timeline,
    )
