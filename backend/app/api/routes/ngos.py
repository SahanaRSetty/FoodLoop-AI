"""NGO network, verification, service areas, capacity, and availability endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_current_user, require_org_access
from app.database.models import NgoAcceptedCategory, NgoAvailability, NgoCapacity, NgoServiceArea
from app.database.session import get_db
from app.schemas.common import PaginatedResponse
from app.schemas.ngos import (
    NgoAcceptedCategoryCreate,
    NgoAcceptedCategoryResponse,
    NgoAvailabilityCreate,
    NgoAvailabilityResponse,
    NgoCapacityResponse,
    NgoCapacityUpsert,
    NgoProfileCreate,
    NgoProfileResponse,
    NgoProfileUpdate,
    NgoServiceAreaCreate,
    NgoServiceAreaResponse,
    NgoVerificationCreate,
    NgoVerificationResponse,
    NgoVerificationUpdate,
)
from app.services.ngos import (
    _get_ngo_or_404,
    add_ngo_accepted_category,
    add_ngo_availability,
    add_ngo_service_area,
    get_ngo_detail,
    list_ngo_verifications,
    list_ngos,
    register_ngo_profile,
    serialize_ngo_profile,
    submit_ngo_verification,
    update_ngo_profile,
    update_ngo_verification_status,
    upsert_ngo_capacity,
)

router = APIRouter(tags=["NGO Network"])


@router.post("/ngos", response_model=NgoProfileResponse, status_code=status.HTTP_201_CREATED)
async def create_ngo(
    payload: NgoProfileCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NgoProfileResponse:
    ngo = await register_ngo_profile(db, current, payload)
    return serialize_ngo_profile(ngo)


@router.get("/ngos", response_model=PaginatedResponse[NgoProfileResponse])
async def get_ngos(
    is_verified: bool | None = Query(default=True),
    include_unverified: bool = Query(default=False),
    has_cold_storage: bool | None = Query(default=None),
    city: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[NgoProfileResponse]:
    effective_verified = None if include_unverified else is_verified
    rows, total = await list_ngos(
        db,
        is_verified=effective_verified,
        has_cold_storage=has_cold_storage,
        city=city,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse(
        items=[serialize_ngo_profile(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/ngos/{ngo_id}", response_model=NgoProfileResponse)
async def read_ngo_detail(
    ngo_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NgoProfileResponse:
    ngo = await get_ngo_detail(db, current, ngo_id)
    return serialize_ngo_profile(ngo)


@router.patch("/ngos/{ngo_id}", response_model=NgoProfileResponse)
async def patch_ngo(
    ngo_id: uuid.UUID,
    payload: NgoProfileUpdate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NgoProfileResponse:
    ngo = await update_ngo_profile(db, current, ngo_id, payload)
    return serialize_ngo_profile(ngo)


@router.post("/ngos/{ngo_id}/verifications", response_model=NgoVerificationResponse, status_code=status.HTTP_201_CREATED)
async def create_ngo_verification(
    ngo_id: uuid.UUID,
    payload: NgoVerificationCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NgoVerificationResponse:
    v = await submit_ngo_verification(db, current, ngo_id, payload)
    return NgoVerificationResponse.model_validate(v)


@router.get("/ngos/{ngo_id}/verifications", response_model=list[NgoVerificationResponse])
async def read_ngo_verifications(
    ngo_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[NgoVerificationResponse]:
    rows = await list_ngo_verifications(db, current, ngo_id)
    return [NgoVerificationResponse.model_validate(r) for r in rows]


@router.patch("/ngo-verifications/{verification_id}", response_model=NgoVerificationResponse)
async def patch_ngo_verification(
    verification_id: uuid.UUID,
    payload: NgoVerificationUpdate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NgoVerificationResponse:
    v = await update_ngo_verification_status(db, current, verification_id, payload)
    return NgoVerificationResponse.model_validate(v)


@router.post("/ngos/{ngo_id}/service-areas", response_model=NgoServiceAreaResponse, status_code=status.HTTP_201_CREATED)
async def create_service_area(
    ngo_id: uuid.UUID,
    payload: NgoServiceAreaCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NgoServiceAreaResponse:
    area = await add_ngo_service_area(db, current, ngo_id, payload)
    return NgoServiceAreaResponse.model_validate(area)


@router.get("/ngos/{ngo_id}/service-areas", response_model=list[NgoServiceAreaResponse])
async def get_service_areas(
    ngo_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[NgoServiceAreaResponse]:
    await _get_ngo_or_404(db, ngo_id)
    rows = (
        await db.execute(select(NgoServiceArea).where(NgoServiceArea.ngo_profile_id == ngo_id))
    ).scalars().all()
    return [NgoServiceAreaResponse.model_validate(r) for r in rows]


@router.post(
    "/ngos/{ngo_id}/accepted-categories",
    response_model=NgoAcceptedCategoryResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_accepted_category(
    ngo_id: uuid.UUID,
    payload: NgoAcceptedCategoryCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NgoAcceptedCategoryResponse:
    cat = await add_ngo_accepted_category(db, current, ngo_id, payload)
    return NgoAcceptedCategoryResponse.model_validate(cat)


@router.get("/ngos/{ngo_id}/accepted-categories", response_model=list[NgoAcceptedCategoryResponse])
async def get_accepted_categories(
    ngo_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[NgoAcceptedCategoryResponse]:
    await _get_ngo_or_404(db, ngo_id)
    rows = (
        await db.execute(select(NgoAcceptedCategory).where(NgoAcceptedCategory.ngo_profile_id == ngo_id))
    ).scalars().all()
    return [NgoAcceptedCategoryResponse.model_validate(r) for r in rows]


@router.put("/ngos/{ngo_id}/capacity", response_model=NgoCapacityResponse)
async def put_ngo_capacity(
    ngo_id: uuid.UUID,
    payload: NgoCapacityUpsert,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NgoCapacityResponse:
    cap = await upsert_ngo_capacity(db, current, ngo_id, payload)
    return NgoCapacityResponse.model_validate(cap)


@router.get("/ngos/{ngo_id}/capacity", response_model=list[NgoCapacityResponse])
async def get_ngo_capacity(
    ngo_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[NgoCapacityResponse]:
    ngo = await _get_ngo_or_404(db, ngo_id)
    await require_org_access(db, current, ngo.organisation_id, allow_platform_roles=("admin", "operator"))
    rows = (await db.execute(select(NgoCapacity).where(NgoCapacity.ngo_profile_id == ngo_id))).scalars().all()
    return [NgoCapacityResponse.model_validate(r) for r in rows]


@router.post("/ngos/{ngo_id}/availability", response_model=NgoAvailabilityResponse, status_code=status.HTTP_201_CREATED)
async def create_ngo_availability(
    ngo_id: uuid.UUID,
    payload: NgoAvailabilityCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NgoAvailabilityResponse:
    avail = await add_ngo_availability(db, current, ngo_id, payload)
    return NgoAvailabilityResponse.model_validate(avail)


@router.get("/ngos/{ngo_id}/availability", response_model=list[NgoAvailabilityResponse])
async def get_ngo_availability(
    ngo_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[NgoAvailabilityResponse]:
    ngo = await _get_ngo_or_404(db, ngo_id)
    await require_org_access(db, current, ngo.organisation_id, allow_platform_roles=("admin", "operator"))
    rows = (
        await db.execute(select(NgoAvailability).where(NgoAvailability.ngo_profile_id == ngo_id))
    ).scalars().all()
    return [NgoAvailabilityResponse.model_validate(r) for r in rows]
