"""Service layer for logistics, pickup plans, assignments, and simulation records."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, require_org_access
from app.core.config import get_settings
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.database.actor import set_db_actor
from app.database.models import (
    AssignmentStatusHistory,
    Donation,
    PickupPlan,
    TransportAssignment,
    TransportPartner,
    TransportSimulationRecord,
    Vehicle,
)
from app.schemas.logistics import (
    PickupPlanCreate,
    SimulationRecordCreate,
    TransportAssignmentCreate,
    TransportAssignmentStatusUpdate,
    TransportPartnerCreate,
    VehicleCreate,
)
from app.services.donations import get_donation
from app.services.notifications import dispatch_notification_emails, notify_org_members


async def list_transport_partners(db: AsyncSession, *, is_demo: bool | None = None) -> list[TransportPartner]:
    stmt = select(TransportPartner).where(TransportPartner.is_active.is_(True))
    if is_demo is not None:
        stmt = stmt.where(TransportPartner.is_demo.is_(is_demo))
    return list((await db.execute(stmt.order_by(TransportPartner.name))).scalars().all())


async def create_transport_partner(
    db: AsyncSession, current: AuthenticatedUser, payload: TransportPartnerCreate
) -> TransportPartner:
    if not current.has_any_role("admin", "operator", "logistics_coordinator"):
        raise ForbiddenError("Requires admin, operator, or logistics_coordinator role")
    partner = TransportPartner(**payload.model_dump(), is_active=True)
    db.add(partner)
    await db.commit()
    await db.refresh(partner)
    return partner


async def list_vehicles(db: AsyncSession, *, partner_id: uuid.UUID | None = None) -> list[Vehicle]:
    stmt = select(Vehicle).where(Vehicle.is_active.is_(True))
    if partner_id is not None:
        stmt = stmt.where(Vehicle.partner_id == partner_id)
    return list((await db.execute(stmt.order_by(Vehicle.created_at.desc()))).scalars().all())


async def create_vehicle(
    db: AsyncSession, current: AuthenticatedUser, payload: VehicleCreate
) -> Vehicle:
    if not current.has_any_role("admin", "operator", "logistics_coordinator"):
        raise ForbiddenError("Requires admin, operator, or logistics_coordinator role")
    partner = (
        await db.execute(select(TransportPartner).where(TransportPartner.id == payload.partner_id))
    ).scalar_one_or_none()
    if partner is None:
        raise NotFoundError("Transport partner not found")

    vehicle = Vehicle(**payload.model_dump(), is_active=True)
    db.add(vehicle)
    await db.commit()
    await db.refresh(vehicle)
    return vehicle


async def list_pickup_plans(
    db: AsyncSession, *, limit: int = 20, offset: int = 0
) -> tuple[list[PickupPlan], int]:
    total = (await db.execute(select(func.count(PickupPlan.id)))).scalar_one()
    rows = (
        await db.execute(select(PickupPlan).order_by(PickupPlan.created_at.desc()).limit(limit).offset(offset))
    ).scalars().all()
    return list(rows), int(total)


async def list_transport_assignments(
    db: AsyncSession, *, status_filter: str | None = None, limit: int = 20, offset: int = 0
) -> tuple[list[TransportAssignment], int]:
    stmt = select(TransportAssignment)
    count_stmt = select(func.count(TransportAssignment.id))
    if status_filter:
        stmt = stmt.where(TransportAssignment.status == status_filter)
        count_stmt = count_stmt.where(TransportAssignment.status == status_filter)
    total = (await db.execute(count_stmt)).scalar_one()
    rows = (
        await db.execute(stmt.order_by(TransportAssignment.created_at.desc()).limit(limit).offset(offset))
    ).scalars().all()
    return list(rows), int(total)


async def create_pickup_plan(
    db: AsyncSession, current: AuthenticatedUser, payload: PickupPlanCreate
) -> PickupPlan:
    donation = await get_donation(db, current, payload.donation_id)
    plan = PickupPlan(**payload.model_dump(), status="scheduled")
    db.add(plan)
    if donation.status == "matched":
        await set_db_actor(
            db,
            actor_type="user",
            actor_user_id=current.user.id,
            reason="Pickup plan scheduled",
        )
        donation.status = "pickup_scheduled"
    notif_ids = await notify_org_members(
        db,
        organisation_id=donation.donor_organisation_id,
        notification_type="pickup_plan_created",
        category="logistics",
        title=f"Pickup plan scheduled: {donation.title}",
        message=f"Pickup plan created for donation '{donation.title}'.",
        event_key=f"pickup_plan:{plan.id}:created",
        related_entity_type="pickup_plan",
        related_entity_id=plan.id,
        action_url="/logistics",
        metadata={"donation_id": str(donation.id), "pickup_plan_id": str(plan.id)},
    )
    await db.commit()
    await dispatch_notification_emails(db, notif_ids)
    await db.refresh(plan)
    return plan


async def get_pickup_plan(
    db: AsyncSession, current: AuthenticatedUser, plan_id: uuid.UUID
) -> PickupPlan:
    plan = (await db.execute(select(PickupPlan).where(PickupPlan.id == plan_id))).scalar_one_or_none()
    if plan is None:
        raise NotFoundError("Pickup plan not found")
    await get_donation(db, current, plan.donation_id)
    return plan


async def create_transport_assignment(
    db: AsyncSession, current: AuthenticatedUser, payload: TransportAssignmentCreate
) -> TransportAssignment:
    if not current.has_any_role("admin", "operator", "logistics_coordinator"):
        raise ForbiddenError("Requires admin, operator, or logistics_coordinator role")

    settings = get_settings()
    if settings.transport_mode == "simulation" and payload.execution_mode != "simulation":
        raise ForbiddenError(
            "Platform is in SIMULATION transport mode; live transport assignments are disabled",
            code="simulation_mode_only",
        )

    donation = await get_donation(db, current, payload.donation_id)

    await set_db_actor(
        db,
        actor_type="user",
        actor_user_id=current.user.id,
        reason=f"Created {payload.execution_mode} transport assignment",
    )
    assignment = TransportAssignment(
        donation_id=payload.donation_id,
        pickup_plan_id=payload.pickup_plan_id,
        partner_id=payload.partner_id,
        vehicle_id=payload.vehicle_id,
        driver_user_id=payload.driver_user_id,
        execution_mode=payload.execution_mode,
        status="offered",
        assigned_at=datetime.now(timezone.utc),
        notes=payload.notes,
    )
    db.add(assignment)
    await db.flush()
    mode_label = "SIMULATION: " if payload.execution_mode == "simulation" else ""
    notif_ids = await notify_org_members(
        db,
        organisation_id=donation.donor_organisation_id,
        notification_type="transport_assignment_created",
        category="logistics",
        title=f"{mode_label}Transport assigned for {donation.title}",
        message=f"{mode_label}Transport assignment created ({payload.execution_mode} mode) for '{donation.title}'.",
        event_key=f"assignment:{assignment.id}:created",
        related_entity_type="transport_assignment",
        related_entity_id=assignment.id,
        action_url="/logistics",
        metadata={
            "donation_id": str(donation.id),
            "assignment_id": str(assignment.id),
            "execution_mode": payload.execution_mode,
        },
    )
    try:
        await db.commit()
    except DBAPIError as exc:
        await db.rollback()
        raise ConflictError(f"Transport assignment rejected by database rules: {exc.orig}") from exc
    await dispatch_notification_emails(db, notif_ids)
    await db.refresh(assignment)
    return assignment


async def get_transport_assignment(
    db: AsyncSession, current: AuthenticatedUser, assignment_id: uuid.UUID
) -> TransportAssignment:
    assignment = (
        await db.execute(select(TransportAssignment).where(TransportAssignment.id == assignment_id))
    ).scalar_one_or_none()
    if assignment is None:
        raise NotFoundError("Transport assignment not found")

    if not current.has_any_role("admin", "operator", "logistics_coordinator", "verifier"):
        donation = (
            await db.execute(select(Donation).where(Donation.id == assignment.donation_id))
        ).scalar_one()
        await require_org_access(db, current, donation.donor_organisation_id)
    return assignment


async def update_assignment_status(
    db: AsyncSession,
    current: AuthenticatedUser,
    assignment_id: uuid.UUID,
    payload: TransportAssignmentStatusUpdate,
) -> TransportAssignment:
    if not current.has_any_role("admin", "operator", "logistics_coordinator", "volunteer"):
        raise ForbiddenError("Not authorized to update transport assignment status")

    assignment = await get_transport_assignment(db, current, assignment_id)
    await set_db_actor(
        db,
        actor_type="user",
        actor_user_id=current.user.id,
        reason=payload.reason or f"Assignment status -> {payload.status}",
    )
    assignment.status = payload.status
    now = datetime.now(timezone.utc)
    if payload.status == "picked_up" and assignment.picked_up_at is None:
        assignment.picked_up_at = now
    if payload.status == "delivered" and assignment.delivered_at is None:
        assignment.delivered_at = now

    # Coordinate donation status alongside assignment progression
    donation = (
        await db.execute(select(Donation).where(Donation.id == assignment.donation_id))
    ).scalar_one()
    if payload.status in ("picked_up", "in_transit") and donation.status == "pickup_scheduled":
        donation.status = "in_transit"
    elif payload.status == "delivered" and donation.status == "in_transit":
        donation.status = "delivered"

    try:
        await db.commit()
    except DBAPIError as exc:
        await db.rollback()
        raise ConflictError(f"Invalid assignment status transition: {exc.orig}") from exc
    await db.refresh(assignment)
    return assignment


async def get_assignment_history(
    db: AsyncSession, current: AuthenticatedUser, assignment_id: uuid.UUID
) -> list[AssignmentStatusHistory]:
    await get_transport_assignment(db, current, assignment_id)
    stmt = (
        select(AssignmentStatusHistory)
        .where(AssignmentStatusHistory.assignment_id == assignment_id)
        .order_by(AssignmentStatusHistory.created_at)
    )
    return list((await db.execute(stmt)).scalars().all())


async def add_simulation_record(
    db: AsyncSession,
    current: AuthenticatedUser,
    assignment_id: uuid.UUID,
    payload: SimulationRecordCreate,
) -> TransportSimulationRecord:
    if not current.has_any_role("admin", "operator", "logistics_coordinator"):
        raise ForbiddenError("Requires admin, operator, or logistics_coordinator role")

    assignment = await get_transport_assignment(db, current, assignment_id)
    if assignment.execution_mode != "simulation":
        raise ConflictError("Simulation records may only belong to simulated assignments")

    rec = TransportSimulationRecord(
        assignment_id=assignment.id,
        simulation_label="SIMULATION",
        event_type=payload.event_type,
        simulated_at=payload.simulated_at,
        payload=payload.payload,
    )
    db.add(rec)
    try:
        await db.commit()
    except DBAPIError as exc:
        await db.rollback()
        raise ConflictError(f"Simulation record rejected: {exc.orig}") from exc
    await db.refresh(rec)
    return rec


async def list_simulation_records(
    db: AsyncSession, current: AuthenticatedUser, assignment_id: uuid.UUID
) -> list[TransportSimulationRecord]:
    await get_transport_assignment(db, current, assignment_id)
    stmt = (
        select(TransportSimulationRecord)
        .where(TransportSimulationRecord.assignment_id == assignment_id)
        .order_by(TransportSimulationRecord.simulated_at)
    )
    return list((await db.execute(stmt)).scalars().all())
