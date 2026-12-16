"""Operational exception management endpoints (Phase 11)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_current_user, require_roles
from app.database.session import get_db
from app.schemas.common import PaginatedResponse
from app.schemas.exceptions import (
    OperationalExceptionCreate,
    OperationalExceptionResolve,
    OperationalExceptionResponse,
)
from app.services.exceptions import (
    create_operational_exception,
    get_operational_exception,
    list_operational_exceptions,
    resolve_operational_exception,
)

router = APIRouter(prefix="/exceptions", tags=["Operational Exceptions"])


@router.get("", response_model=PaginatedResponse[OperationalExceptionResponse])
async def get_exceptions(
    status_filter: str | None = Query(default=None, alias="status"),
    severity: str | None = Query(default=None),
    donation_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current: AuthenticatedUser = Depends(
        require_roles("admin", "operator", "logistics_coordinator", "verifier", "human_reviewer")
    ),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[OperationalExceptionResponse]:
    _ = current
    rows, total = await list_operational_exceptions(
        db,
        status_filter=status_filter,
        severity_filter=severity,
        donation_id=donation_id,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse(
        items=[OperationalExceptionResponse.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=OperationalExceptionResponse, status_code=status.HTTP_201_CREATED)
async def add_exception(
    payload: OperationalExceptionCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OperationalExceptionResponse:
    row = await create_operational_exception(db, current, payload)
    return OperationalExceptionResponse.model_validate(row)


@router.get("/{exception_id}", response_model=OperationalExceptionResponse)
async def read_exception(
    exception_id: uuid.UUID,
    current: AuthenticatedUser = Depends(
        require_roles("admin", "operator", "logistics_coordinator", "verifier", "human_reviewer")
    ),
    db: AsyncSession = Depends(get_db),
) -> OperationalExceptionResponse:
    _ = current
    row = await get_operational_exception(db, exception_id)
    return OperationalExceptionResponse.model_validate(row)


@router.post("/{exception_id}/resolve", response_model=OperationalExceptionResponse)
async def resolve_exception(
    exception_id: uuid.UUID,
    payload: OperationalExceptionResolve,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OperationalExceptionResponse:
    row = await resolve_operational_exception(db, current, exception_id, payload)
    return OperationalExceptionResponse.model_validate(row)
