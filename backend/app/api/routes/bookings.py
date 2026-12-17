"""Transport provider status and sandbox booking lifecycle API routes (Phase 22)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_current_user, require_roles
from app.database.session import get_db
from app.schemas.bookings import (
    TransportBookingAdminStatsResponse,
    TransportBookingCancelRequest,
    TransportBookingConfirmRequest,
    TransportBookingCreateRequest,
    TransportBookingDetailResponse,
    TransportBookingResponse,
    TransportBookingRetryRequest,
    TransportBookingStatusHistoryResponse,
    TransportProviderItemResponse,
    TransportProviderStatusResponse,
)
from app.schemas.common import PaginatedResponse
from app.services.bookings import (
    cancel_transport_booking,
    confirm_transport_booking,
    get_admin_booking_stats,
    get_booking_history,
    get_provider_status_payload,
    get_transport_booking_detail,
    list_transport_bookings,
    request_transport_booking,
    retry_transport_booking,
)

router = APIRouter(tags=["Transport Providers & Bookings"])


@router.get("/transport-providers", response_model=list[TransportProviderItemResponse])
async def get_providers(
    current: AuthenticatedUser = Depends(get_current_user),
) -> list[TransportProviderItemResponse]:
    """List registered transport providers (only simulation_sandbox is active in DEMO mode)."""
    _ = current
    return get_provider_status_payload().providers


@router.get("/transport-providers/status", response_model=TransportProviderStatusResponse)
async def get_provider_status(
    current: AuthenticatedUser = Depends(get_current_user),
) -> TransportProviderStatusResponse:
    """Return active transport provider mode, sandbox health, and DEMO safety notice."""
    _ = current
    return get_provider_status_payload()


@router.post(
    "/transport-bookings",
    response_model=TransportBookingDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_booking(
    payload: TransportBookingCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TransportBookingDetailResponse:
    """Request a simulated transport booking for an assignment."""
    return await request_transport_booking(db, current, payload, idempotency_key=idempotency_key)


@router.get("/transport-bookings", response_model=PaginatedResponse[TransportBookingResponse])
async def get_bookings(
    assignment_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[TransportBookingResponse]:
    """List authorised transport bookings."""
    rows, total = await list_transport_bookings(
        db,
        current,
        assignment_id=assignment_id,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse(
        items=[TransportBookingResponse.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/transport-bookings/stats", response_model=TransportBookingAdminStatsResponse)
async def get_booking_stats(
    current: AuthenticatedUser = Depends(require_roles("platform_admin", "admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> TransportBookingAdminStatsResponse:
    """Return platform-wide simulated booking counts and recent failures."""
    _ = current
    return await get_admin_booking_stats(db)


@router.get("/transport-bookings/{booking_id}", response_model=TransportBookingDetailResponse)
async def get_booking_detail(
    booking_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TransportBookingDetailResponse:
    """Inspect booking details, GPS status, and status history."""
    return await get_transport_booking_detail(db, current, booking_id)


@router.post("/transport-bookings/{booking_id}/confirm", response_model=TransportBookingDetailResponse)
async def confirm_booking(
    booking_id: uuid.UUID,
    payload: TransportBookingConfirmRequest | None = None,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TransportBookingDetailResponse:
    """Confirm a requested simulated booking."""
    return await confirm_transport_booking(
        db, current, booking_id, reason=payload.reason if payload else None
    )


@router.post("/transport-bookings/{booking_id}/cancel", response_model=TransportBookingDetailResponse)
async def cancel_booking(
    booking_id: uuid.UUID,
    payload: TransportBookingCancelRequest,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TransportBookingDetailResponse:
    """Cancel an active simulated booking with an audited reason."""
    return await cancel_transport_booking(db, current, booking_id, payload.reason)


@router.post("/transport-bookings/{booking_id}/retry", response_model=TransportBookingDetailResponse)
async def retry_booking(
    booking_id: uuid.UUID,
    payload: TransportBookingRetryRequest,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TransportBookingDetailResponse:
    """Retry a failed simulated booking."""
    return await retry_transport_booking(db, current, booking_id, payload)


@router.get(
    "/transport-bookings/{booking_id}/history",
    response_model=list[TransportBookingStatusHistoryResponse],
)
async def booking_history(
    booking_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TransportBookingStatusHistoryResponse]:
    """Return append-only booking status transition history."""
    return await get_booking_history(db, current, booking_id)
