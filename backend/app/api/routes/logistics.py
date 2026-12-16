"""Logistics, transport assignment, and simulation endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_current_user
from app.core.idempotency import get_idempotent_response, store_idempotent_response
from app.database.session import get_db
from app.schemas.common import PaginatedResponse
from app.schemas.logistics import (
    AssignmentStatusHistoryResponse,
    PickupPlanCreate,
    PickupPlanResponse,
    SimulationRecordCreate,
    SimulationRecordResponse,
    TransportAssignmentCreate,
    TransportAssignmentResponse,
    TransportAssignmentStatusUpdate,
    TransportPartnerCreate,
    TransportPartnerResponse,
    VehicleCreate,
    VehicleResponse,
)
from app.schemas.routing import RouteOptimizeRequest, RouteRecommendationResponse
from app.schemas.tracking import AssignmentTrackingResponse, TrackingEventCreate
from app.services.logistics import (
    add_simulation_record,
    create_pickup_plan,
    create_transport_assignment,
    create_transport_partner,
    create_vehicle,
    get_assignment_history,
    get_pickup_plan,
    get_transport_assignment,
    list_pickup_plans,
    list_simulation_records,
    list_transport_assignments,
    list_transport_partners,
    list_vehicles,
    update_assignment_status,
)
from app.services.routing import get_route_recommendation, optimize_route
from app.services.tracking import get_assignment_tracking, record_tracking_event

router = APIRouter(prefix="/logistics", tags=["Logistics & Simulation"])


@router.get("/partners", response_model=list[TransportPartnerResponse])
async def get_partners(
    is_demo: bool | None = Query(default=None),
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TransportPartnerResponse]:
    rows = await list_transport_partners(db, is_demo=is_demo)
    return [TransportPartnerResponse.model_validate(r) for r in rows]


@router.post("/partners", response_model=TransportPartnerResponse, status_code=status.HTTP_201_CREATED)
async def create_partner(
    payload: TransportPartnerCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TransportPartnerResponse:
    p = await create_transport_partner(db, current, payload)
    return TransportPartnerResponse.model_validate(p)


@router.get("/vehicles", response_model=list[VehicleResponse])
async def get_vehicles(
    partner_id: uuid.UUID | None = Query(default=None),
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[VehicleResponse]:
    rows = await list_vehicles(db, partner_id=partner_id)
    return [VehicleResponse.model_validate(r) for r in rows]


@router.post("/vehicles", response_model=VehicleResponse, status_code=status.HTTP_201_CREATED)
async def add_vehicle(
    payload: VehicleCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> VehicleResponse:
    v = await create_vehicle(db, current, payload)
    return VehicleResponse.model_validate(v)


@router.get("/pickup-plans", response_model=PaginatedResponse[PickupPlanResponse])
async def get_pickup_plans(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[PickupPlanResponse]:
    _ = current
    rows, total = await list_pickup_plans(db, limit=limit, offset=offset)
    return PaginatedResponse(
        items=[PickupPlanResponse.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/pickup-plans", response_model=PickupPlanResponse, status_code=status.HTTP_201_CREATED)
async def add_pickup_plan(
    payload: PickupPlanCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PickupPlanResponse:
    plan = await create_pickup_plan(db, current, payload)
    return PickupPlanResponse.model_validate(plan)


@router.get("/pickup-plans/{plan_id}", response_model=PickupPlanResponse)
async def read_pickup_plan(
    plan_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PickupPlanResponse:
    plan = await get_pickup_plan(db, current, plan_id)
    return PickupPlanResponse.model_validate(plan)


@router.get("/assignments", response_model=PaginatedResponse[TransportAssignmentResponse])
async def get_assignments(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[TransportAssignmentResponse]:
    _ = current
    rows, total = await list_transport_assignments(db, status_filter=status_filter, limit=limit, offset=offset)
    return PaginatedResponse(
        items=[TransportAssignmentResponse.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/assignments", response_model=TransportAssignmentResponse, status_code=status.HTTP_201_CREATED)
async def create_assignment(
    payload: TransportAssignmentCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TransportAssignmentResponse:
    scope = f"assignment_create:{payload.donation_id}"
    cached = await get_idempotent_response(scope, idempotency_key)
    if cached is not None:
        return TransportAssignmentResponse.model_validate(cached)
    a = await create_transport_assignment(db, current, payload)
    resp = TransportAssignmentResponse.model_validate(a)
    await store_idempotent_response(scope, idempotency_key, resp.model_dump(mode="json"))
    return resp


@router.get("/assignments/{assignment_id}", response_model=TransportAssignmentResponse)
async def read_assignment(
    assignment_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TransportAssignmentResponse:
    a = await get_transport_assignment(db, current, assignment_id)
    return TransportAssignmentResponse.model_validate(a)


@router.patch("/assignments/{assignment_id}/status", response_model=TransportAssignmentResponse)
async def patch_assignment_status(
    assignment_id: uuid.UUID,
    payload: TransportAssignmentStatusUpdate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TransportAssignmentResponse:
    a = await update_assignment_status(db, current, assignment_id, payload)
    return TransportAssignmentResponse.model_validate(a)


@router.get("/assignments/{assignment_id}/history", response_model=list[AssignmentStatusHistoryResponse])
async def read_assignment_history(
    assignment_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[AssignmentStatusHistoryResponse]:
    rows = await get_assignment_history(db, current, assignment_id)
    return [AssignmentStatusHistoryResponse.model_validate(r) for r in rows]


@router.post(
    "/assignments/{assignment_id}/simulations",
    response_model=SimulationRecordResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_simulation_event(
    assignment_id: uuid.UUID,
    payload: SimulationRecordCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SimulationRecordResponse:
    rec = await add_simulation_record(db, current, assignment_id, payload)
    return SimulationRecordResponse.model_validate(rec)


@router.get("/assignments/{assignment_id}/simulations", response_model=list[SimulationRecordResponse])
async def read_simulation_events(
    assignment_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SimulationRecordResponse]:
    rows = await list_simulation_records(db, current, assignment_id)
    return [SimulationRecordResponse.model_validate(r) for r in rows]


@router.post("/routes/optimize", response_model=RouteRecommendationResponse)
async def optimize_logistics_route(
    payload: RouteOptimizeRequest,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RouteRecommendationResponse:
    return await optimize_route(db, current, payload)


@router.get("/routes/{route_id}", response_model=RouteRecommendationResponse)
async def read_route_recommendation(
    route_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
) -> RouteRecommendationResponse:
    _ = current
    return await get_route_recommendation(route_id)


@router.post("/assignments/{assignment_id}/tracking", response_model=AssignmentTrackingResponse)
async def add_tracking_event(
    assignment_id: uuid.UUID,
    payload: TrackingEventCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AssignmentTrackingResponse:
    return await record_tracking_event(db, current, assignment_id, payload)


@router.get("/assignments/{assignment_id}/tracking", response_model=AssignmentTrackingResponse)
async def read_assignment_tracking(
    assignment_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AssignmentTrackingResponse:
    return await get_assignment_tracking(db, current, assignment_id)
