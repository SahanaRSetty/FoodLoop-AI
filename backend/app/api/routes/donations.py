"""Food category and donation lifecycle endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_current_user
from app.core.idempotency import get_idempotent_response, store_idempotent_response
from app.database.session import get_db
from app.schemas.common import PaginatedResponse
from app.schemas.donations import (
    DonationActionRequest,
    DonationCreate,
    DonationItemSafetyUpdate,
    DonationResponse,
    DonationStatusHistoryResponse,
    DonationUpdate,
    FoodCategoryCreate,
    FoodCategoryResponse,
)
from app.services.donations import (
    create_donation,
    create_food_category,
    get_donation,
    get_donation_history,
    list_donations,
    list_food_categories,
    transition_donation_status,
    update_donation,
    update_donation_item_safety_metadata,
)
from app.workflows.donation_lifecycle import (
    DonationWorkflowSnapshot,
    get_donation_workflow_snapshot,
)

router = APIRouter(tags=["Food Categories & Donations"])


@router.get("/food-categories", response_model=list[FoodCategoryResponse])
async def get_food_categories(
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[FoodCategoryResponse]:
    rows = await list_food_categories(db)
    return [FoodCategoryResponse.model_validate(r) for r in rows]


@router.post("/food-categories", response_model=FoodCategoryResponse, status_code=status.HTTP_201_CREATED)
async def add_food_category(
    payload: FoodCategoryCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FoodCategoryResponse:
    cat = await create_food_category(db, current, payload)
    return FoodCategoryResponse.model_validate(cat)


@router.post("/donations", response_model=DonationResponse, status_code=status.HTTP_201_CREATED)
async def create_new_donation(
    payload: DonationCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DonationResponse:
    donation = await create_donation(db, current, payload)
    return DonationResponse.model_validate(donation)


@router.get("/donations", response_model=PaginatedResponse[DonationResponse])
async def get_donations(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[DonationResponse]:
    rows, total = await list_donations(db, current, status_filter=status_filter, limit=limit, offset=offset)
    return PaginatedResponse(
        items=[DonationResponse.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/donations/{donation_id}", response_model=DonationResponse)
async def get_donation_detail(
    donation_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DonationResponse:
    donation = await get_donation(db, current, donation_id)
    return DonationResponse.model_validate(donation)


@router.patch("/donations/{donation_id}", response_model=DonationResponse)
async def patch_donation(
    donation_id: uuid.UUID,
    payload: DonationUpdate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DonationResponse:
    donation = await update_donation(db, current, donation_id, payload)
    return DonationResponse.model_validate(donation)


@router.patch("/donations/{donation_id}/items/{item_id}", response_model=DonationResponse)
async def patch_donation_item_safety(
    donation_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: DonationItemSafetyUpdate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DonationResponse:
    donation = await update_donation_item_safety_metadata(db, current, donation_id, item_id, payload)
    return DonationResponse.model_validate(donation)


@router.post("/donations/{donation_id}/submit", response_model=DonationResponse)
async def submit_donation(
    donation_id: uuid.UUID,
    payload: DonationActionRequest | None = None,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DonationResponse:
    scope = f"donation_submit:{donation_id}"
    cached = await get_idempotent_response(scope, idempotency_key)
    if cached is not None:
        return DonationResponse.model_validate(cached)

    donation = await transition_donation_status(
        db,
        current,
        donation_id,
        target_status="submitted",
        reason=payload.reason if payload else "Submitted by donor",
    )
    resp = DonationResponse.model_validate(donation)
    await store_idempotent_response(scope, idempotency_key, resp.model_dump(mode="json"))
    return resp


@router.post("/donations/{donation_id}/cancel", response_model=DonationResponse)
async def cancel_donation(
    donation_id: uuid.UUID,
    payload: DonationActionRequest | None = None,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DonationResponse:
    donation = await transition_donation_status(
        db,
        current,
        donation_id,
        target_status="cancelled",
        reason=payload.reason if payload else "Cancelled",
    )
    return DonationResponse.model_validate(donation)


@router.get("/donations/{donation_id}/history", response_model=list[DonationStatusHistoryResponse])
async def read_donation_history(
    donation_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DonationStatusHistoryResponse]:
    rows = await get_donation_history(db, current, donation_id)
    return [DonationStatusHistoryResponse.model_validate(r) for r in rows]


@router.get("/donations/{donation_id}/workflow", response_model=DonationWorkflowSnapshot)
async def read_donation_workflow(
    donation_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DonationWorkflowSnapshot:
    return await get_donation_workflow_snapshot(db, current, donation_id)
