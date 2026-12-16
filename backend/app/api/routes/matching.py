"""NGO matching request, candidate, and decision endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_current_user
from app.database.session import get_db
from app.schemas.matching import (
    MatchDecisionCreate,
    MatchDecisionResponse,
    MatchingRequestCreate,
    MatchingRequestResponse,
)
from app.services.matching import (
    create_matching_request,
    get_matching_request,
    list_match_decisions,
    list_matching_requests_for_donation,
    record_match_decision,
)

router = APIRouter(tags=["NGO Matching"])


@router.post("/matching/requests", response_model=MatchingRequestResponse, status_code=status.HTTP_201_CREATED)
async def create_match_req(
    payload: MatchingRequestCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MatchingRequestResponse:
    req = await create_matching_request(db, current, payload)
    return MatchingRequestResponse.model_validate(req)


@router.get("/donations/{donation_id}/matching-requests", response_model=list[MatchingRequestResponse])
async def read_donation_matching_requests(
    donation_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MatchingRequestResponse]:
    rows = await list_matching_requests_for_donation(db, current, donation_id)
    return [MatchingRequestResponse.model_validate(r) for r in rows]


@router.get("/matching/requests/{request_id}", response_model=MatchingRequestResponse)
async def read_match_req(
    request_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MatchingRequestResponse:
    req = await get_matching_request(db, current, request_id)
    return MatchingRequestResponse.model_validate(req)


@router.post("/matching/requests/{request_id}/decisions", response_model=MatchDecisionResponse, status_code=status.HTTP_201_CREATED)
async def decide_match(
    request_id: uuid.UUID,
    payload: MatchDecisionCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MatchDecisionResponse:
    decision = await record_match_decision(db, current, request_id, payload)
    return MatchDecisionResponse.model_validate(decision)


@router.get("/matching/requests/{request_id}/decisions", response_model=list[MatchDecisionResponse])
async def read_match_decisions(
    request_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MatchDecisionResponse]:
    rows = await list_match_decisions(db, current, request_id)
    return [MatchDecisionResponse.model_validate(r) for r in rows]
