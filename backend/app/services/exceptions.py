"""Service layer for operational exception management with audit logging."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.database.models import AuditEvent, OperationalException
from app.schemas.exceptions import (
    OperationalExceptionCreate,
    OperationalExceptionResolve,
)
from app.services.donations import get_donation


async def create_operational_exception(
    db: AsyncSession,
    current: AuthenticatedUser,
    payload: OperationalExceptionCreate,
) -> OperationalException:
    if payload.donation_id is not None:
        await get_donation(db, current, payload.donation_id)

    exc_row = OperationalException(
        donation_id=payload.donation_id,
        assignment_id=payload.assignment_id,
        exception_type=payload.exception_type,
        severity=payload.severity,
        description=payload.description,
        current_status="open",
        responsible_actor=payload.responsible_actor,
        recommended_action=payload.recommended_action,
    )
    db.add(exc_row)
    await db.flush()

    db.add(
        AuditEvent(
            entity_type="operational_exception",
            entity_id=exc_row.id,
            action="exception_created",
            actor_type="user",
            actor_user_id=current.user.id,
            after_state={"exception_type": exc_row.exception_type, "severity": exc_row.severity},
        )
    )
    await db.commit()
    await db.refresh(exc_row)
    return exc_row


async def list_operational_exceptions(
    db: AsyncSession,
    *,
    status_filter: str | None = None,
    severity_filter: str | None = None,
    donation_id: uuid.UUID | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[OperationalException], int]:
    stmt = select(OperationalException)
    count_stmt = select(func.count(OperationalException.id))

    if status_filter:
        stmt = stmt.where(OperationalException.current_status == status_filter)
        count_stmt = count_stmt.where(OperationalException.current_status == status_filter)
    if severity_filter:
        stmt = stmt.where(OperationalException.severity == severity_filter)
        count_stmt = count_stmt.where(OperationalException.severity == severity_filter)
    if donation_id is not None:
        stmt = stmt.where(OperationalException.donation_id == donation_id)
        count_stmt = count_stmt.where(OperationalException.donation_id == donation_id)

    total = (await db.execute(count_stmt)).scalar_one()
    rows = (
        await db.execute(stmt.order_by(OperationalException.detected_at.desc()).limit(limit).offset(offset))
    ).scalars().all()
    return list(rows), int(total)


async def get_operational_exception(
    db: AsyncSession, exception_id: uuid.UUID
) -> OperationalException:
    row = (
        await db.execute(select(OperationalException).where(OperationalException.id == exception_id))
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Operational exception not found")
    return row


async def resolve_operational_exception(
    db: AsyncSession,
    current: AuthenticatedUser,
    exception_id: uuid.UUID,
    payload: OperationalExceptionResolve,
) -> OperationalException:
    if not current.has_any_role("admin", "operator", "logistics_coordinator", "verifier", "human_reviewer"):
        raise ForbiddenError("Not authorized to resolve operational exceptions")

    row = await get_operational_exception(db, exception_id)
    if row.current_status == "resolved":
        raise ConflictError("Operational exception is already resolved")

    if (
        row.severity == "critical"
        and row.exception_type in ("unauthorised_verification_attempt", "weight_discrepancy")
        and not current.has_any_role("admin", "verifier", "human_reviewer")
    ):
        raise ForbiddenError("Critical verification exceptions require admin, verifier, or human_reviewer")

    prev_status = row.current_status
    row.current_status = payload.status
    row.resolution_notes = payload.resolution_notes
    if payload.status == "resolved":
        row.resolved_by_user_id = current.user.id
        row.resolved_at = datetime.now(timezone.utc)

    db.add(
        AuditEvent(
            entity_type="operational_exception",
            entity_id=row.id,
            action=f"exception_{payload.status}",
            actor_type="user",
            actor_user_id=current.user.id,
            reason=payload.resolution_notes,
            before_state={"current_status": prev_status},
            after_state={"current_status": row.current_status},
        )
    )
    await db.commit()
    await db.refresh(row)
    return row
