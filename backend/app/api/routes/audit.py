"""Audit event query endpoints (read-only)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, require_roles
from app.database.models import AuditEvent
from app.database.session import get_db
from app.schemas.audit import AuditEventResponse
from app.schemas.common import PaginatedResponse

router = APIRouter(prefix="/audit-events", tags=["Audit"])


@router.get("", response_model=PaginatedResponse[AuditEventResponse])
async def list_audit_events(
    entity_type: str | None = Query(default=None),
    entity_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current: AuthenticatedUser = Depends(require_roles("admin", "operator", "human_reviewer", "verifier")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AuditEventResponse]:
    stmt = select(AuditEvent)
    count_stmt = select(func.count(AuditEvent.id))

    if entity_type:
        stmt = stmt.where(AuditEvent.entity_type == entity_type)
        count_stmt = count_stmt.where(AuditEvent.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AuditEvent.entity_id == entity_id)
        count_stmt = count_stmt.where(AuditEvent.entity_id == entity_id)

    total = (await db.execute(count_stmt)).scalar_one()
    rows = (
        await db.execute(stmt.order_by(AuditEvent.created_at.desc()).limit(limit).offset(offset))
    ).scalars().all()
    return PaginatedResponse(
        items=[AuditEventResponse.model_validate(r) for r in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )
