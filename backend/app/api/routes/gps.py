"""GPS device administration, location ingestion, tracking queries, and SSE stream (Phase 21)."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_current_user
from app.database.models import GpsDevice
from app.database.session import get_db
from app.schemas.common import PaginatedResponse
from app.schemas.gps import (
    GpsAssignmentProgressResponse,
    GpsDeviceRegisterRequest,
    GpsDeviceResponse,
    GpsDeviceRevokeRequest,
    GpsDeviceStatusUpdate,
    GpsDeviceWithSecretResponse,
    GpsLocationBatchIngestRequest,
    GpsLocationBatchIngestResponse,
    GpsLocationIngestRequest,
    GpsLocationResponse,
    GpsTrackingStatusResponse,
)
from app.services.gps import (
    authenticate_gps_device,
    get_assignment_live_progress,
    get_assignment_location_history,
    get_gps_device,
    get_gps_tracking_status,
    get_latest_assignment_location,
    get_vehicle_tracking_summary,
    gps_stream_hub,
    ingest_device_location,
    ingest_device_location_batch,
    list_gps_devices,
    register_gps_device,
    require_assignment_view_access,
    revoke_gps_device,
    rotate_gps_device_credential,
    submit_manual_test_location,
    update_gps_device_status,
)

router = APIRouter(prefix="/gps", tags=["GPS Live Tracking"])


async def _get_authenticated_device(
    x_gps_device_id: str | None = Header(default=None, alias="X-GPS-Device-ID"),
    x_gps_device_token: str | None = Header(default=None, alias="X-GPS-Device-Token"),
    db: AsyncSession = Depends(get_db),
) -> GpsDevice:
    return await authenticate_gps_device(db, x_gps_device_id, x_gps_device_token)


@router.get("/status", response_model=GpsTrackingStatusResponse)
async def gps_status(
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GpsTrackingStatusResponse:
    """Return active GPS provider mode, tolerances, and device counts."""
    _ = current
    return await get_gps_tracking_status(db)


@router.post("/devices", response_model=GpsDeviceWithSecretResponse, status_code=status.HTTP_201_CREATED)
async def register_device(
    payload: GpsDeviceRegisterRequest,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GpsDeviceWithSecretResponse:
    """Register a GPS device for a transport partner vehicle and return its secret once."""
    return await register_gps_device(db, current, payload)


@router.get("/devices", response_model=list[GpsDeviceResponse])
async def get_devices(
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[GpsDeviceResponse]:
    rows = await list_gps_devices(db, current)
    return [GpsDeviceResponse.model_validate(r) for r in rows]


@router.get("/devices/{device_id}", response_model=GpsDeviceResponse)
async def get_device_detail(
    device_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GpsDeviceResponse:
    row = await get_gps_device(db, current, device_id)
    return GpsDeviceResponse.model_validate(row)


@router.patch("/devices/{device_id}/status", response_model=GpsDeviceResponse)
async def set_device_status(
    device_id: uuid.UUID,
    payload: GpsDeviceStatusUpdate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GpsDeviceResponse:
    row = await update_gps_device_status(
        db, current, device_id, is_active=payload.is_active, reason=payload.reason
    )
    return GpsDeviceResponse.model_validate(row)


@router.post("/devices/{device_id}/rotate-credential", response_model=GpsDeviceWithSecretResponse)
async def rotate_device_credential(
    device_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GpsDeviceWithSecretResponse:
    return await rotate_gps_device_credential(db, current, device_id)


@router.post("/devices/{device_id}/revoke", response_model=GpsDeviceResponse)
async def revoke_device(
    device_id: uuid.UUID,
    payload: GpsDeviceRevokeRequest,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GpsDeviceResponse:
    row = await revoke_gps_device(db, current, device_id, payload.reason)
    return GpsDeviceResponse.model_validate(row)


@router.post("/ingest", response_model=GpsLocationResponse, status_code=status.HTTP_201_CREATED)
async def ingest_location(
    payload: GpsLocationIngestRequest,
    device: GpsDevice = Depends(_get_authenticated_device),
    db: AsyncSession = Depends(get_db),
) -> GpsLocationResponse:
    """Authenticated GPS device single-location ingestion."""
    row = await ingest_device_location(db, device, payload)
    return GpsLocationResponse.model_validate(row)


@router.post("/ingest/batch", response_model=GpsLocationBatchIngestResponse)
async def ingest_location_batch(
    payload: GpsLocationBatchIngestRequest,
    device: GpsDevice = Depends(_get_authenticated_device),
    db: AsyncSession = Depends(get_db),
) -> GpsLocationBatchIngestResponse:
    """Authenticated GPS device batch location ingestion."""
    return await ingest_device_location_batch(db, device, payload.locations)


@router.post(
    "/assignments/{assignment_id}/manual-test",
    response_model=GpsLocationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_manual_test(
    assignment_id: uuid.UUID,
    payload: GpsLocationIngestRequest,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GpsLocationResponse:
    """Explicitly labelled local manual_test coordinate submission for demo verification."""
    row = await submit_manual_test_location(db, current, assignment_id, payload)
    return GpsLocationResponse.model_validate(row)


@router.get("/assignments/{assignment_id}/latest", response_model=GpsLocationResponse | None)
async def get_assignment_latest(
    assignment_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GpsLocationResponse | None:
    row = await get_latest_assignment_location(db, current, assignment_id)
    return GpsLocationResponse.model_validate(row) if row else None


@router.get(
    "/assignments/{assignment_id}/history",
    response_model=PaginatedResponse[GpsLocationResponse],
)
async def get_assignment_history(
    assignment_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[GpsLocationResponse]:
    rows, total = await get_assignment_location_history(
        db, current, assignment_id, limit=limit, offset=offset
    )
    return PaginatedResponse(
        items=[GpsLocationResponse.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/assignments/{assignment_id}/progress",
    response_model=GpsAssignmentProgressResponse,
)
async def get_assignment_progress(
    assignment_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GpsAssignmentProgressResponse:
    """Return latest GPS position, stop progress, and estimated remaining distance/ETA."""
    return await get_assignment_live_progress(db, current, assignment_id)


@router.get("/vehicles/{vehicle_id}/tracking")
async def get_vehicle_tracking(
    vehicle_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await get_vehicle_tracking_summary(db, current, vehicle_id)


async def _get_sse_user(
    request: Request,
    token: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> AuthenticatedUser:
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=auth_header[7:].strip())
    elif token:
        creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token.strip())
    else:
        creds = None
    return await get_current_user(credentials=creds, db=db)


@router.get("/assignments/{assignment_id}/stream")
async def stream_assignment_locations(
    assignment_id: uuid.UUID,
    request: Request,
    current: AuthenticatedUser = Depends(_get_sse_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Authenticated Server-Sent Events (SSE) stream for live assignment GPS updates."""
    await require_assignment_view_access(db, current, assignment_id)
    latest = await get_latest_assignment_location(db, current, assignment_id)
    initial_payload = (
        GpsLocationResponse.model_validate(latest).model_dump(mode="json") if latest else None
    )

    async def _event_generator() -> AsyncIterator[str]:
        queue = gps_stream_hub.subscribe(assignment_id)
        try:
            yield f"event: snapshot\ndata: {json.dumps(initial_payload)}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"event: location\ndata: {json.dumps(item)}\n\n"
                except TimeoutError:
                    yield ": heartbeat\n\n"
        finally:
            gps_stream_hub.unsubscribe(assignment_id, queue)

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
