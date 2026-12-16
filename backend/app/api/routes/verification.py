"""Distribution verification and verified-distribution ledger endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_current_user
from app.database.session import get_db
from app.schemas.common import PaginatedResponse
from app.schemas.verification import (
    DeliveryConfirmationCreate,
    DeliveryConfirmationResponse,
    DistributionVerificationCreate,
    DistributionVerificationResponse,
    DistributionVerificationReview,
    VerificationStatusHistoryResponse,
    VerifiedDistributionResponse,
)
from app.services.verification import (
    create_delivery_confirmation,
    create_distribution_verification,
    get_distribution_verification,
    get_verification_history,
    list_distribution_verifications,
    list_verified_distributions,
    review_distribution_verification,
)

router = APIRouter(prefix="/verifications", tags=["Distribution Verification"])


@router.post(
    "/delivery-confirmations",
    response_model=DeliveryConfirmationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_delivery_confirmation(
    payload: DeliveryConfirmationCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DeliveryConfirmationResponse:
    conf = await create_delivery_confirmation(db, current, payload)
    return DeliveryConfirmationResponse.model_validate(conf)


@router.get("/verified-distributions", response_model=PaginatedResponse[VerifiedDistributionResponse])
async def get_verified_distributions(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[VerifiedDistributionResponse]:
    rows, total = await list_verified_distributions(db, limit=limit, offset=offset)
    return PaginatedResponse(
        items=[VerifiedDistributionResponse.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("", response_model=PaginatedResponse[DistributionVerificationResponse])
async def get_verifications(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[DistributionVerificationResponse]:
    _ = current
    rows, total = await list_distribution_verifications(db, status_filter=status_filter, limit=limit, offset=offset)
    return PaginatedResponse(
        items=[DistributionVerificationResponse.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=DistributionVerificationResponse, status_code=status.HTTP_201_CREATED)
async def submit_verification(
    payload: DistributionVerificationCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DistributionVerificationResponse:
    v = await create_distribution_verification(db, current, payload)
    return DistributionVerificationResponse.model_validate(v)


@router.get("/{verification_id}", response_model=DistributionVerificationResponse)
async def read_verification(
    verification_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DistributionVerificationResponse:
    v = await get_distribution_verification(db, current, verification_id)
    return DistributionVerificationResponse.model_validate(v)


@router.post("/{verification_id}/review", response_model=DistributionVerificationResponse)
async def review_verification(
    verification_id: uuid.UUID,
    payload: DistributionVerificationReview,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DistributionVerificationResponse:
    v = await review_distribution_verification(db, current, verification_id, payload)
    return DistributionVerificationResponse.model_validate(v)


@router.get("/{verification_id}/history", response_model=list[VerificationStatusHistoryResponse])
async def read_verification_history(
    verification_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[VerificationStatusHistoryResponse]:
    rows = await get_verification_history(db, current, verification_id)
    return [VerificationStatusHistoryResponse.model_validate(r) for r in rows]
