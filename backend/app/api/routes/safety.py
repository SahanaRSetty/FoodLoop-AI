"""Food safety rules, assessments, evidence, and human-reviewer endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import (
    AuthenticatedUser,
    get_current_user,
    require_human_reviewer,
)
from app.database.session import get_db
from app.schemas.donations import DonationActionRequest, DonationResponse
from app.schemas.safety import (
    SafetyAssessmentCreate,
    SafetyAssessmentResponse,
    SafetyEvidenceCreate,
    SafetyEvidenceResponse,
    SafetyReviewCreate,
    SafetyReviewResponse,
    SafetyRuleResponse,
    SafetyRuleSourceResponse,
)
from app.services.donations import transition_donation_status
from app.services.safety import (
    add_safety_evidence,
    create_human_safety_review,
    create_safety_assessment,
    get_safety_assessment,
    list_safety_assessments,
    list_safety_evidence,
    list_safety_reviews,
    list_safety_rule_sources,
    list_safety_rules,
    serialize_safety_assessment,
)

router = APIRouter(tags=["Food Safety"])


@router.get("/safety/rule-sources", response_model=list[SafetyRuleSourceResponse])
async def get_rule_sources(
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SafetyRuleSourceResponse]:
    rows = await list_safety_rule_sources(db)
    return [SafetyRuleSourceResponse.model_validate(r) for r in rows]


@router.get("/safety/rules", response_model=list[SafetyRuleResponse])
async def get_rules(
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SafetyRuleResponse]:
    rows = await list_safety_rules(db)
    return [SafetyRuleResponse.model_validate(r) for r in rows]


@router.post(
    "/donations/{donation_id}/safety-assessments",
    response_model=SafetyAssessmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_assessment(
    donation_id: uuid.UUID,
    payload: SafetyAssessmentCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SafetyAssessmentResponse:
    row = await create_safety_assessment(db, current, donation_id, payload)
    return serialize_safety_assessment(row)


@router.get("/donations/{donation_id}/safety-assessments", response_model=list[SafetyAssessmentResponse])
async def get_donation_assessments(
    donation_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SafetyAssessmentResponse]:
    rows = await list_safety_assessments(db, current, donation_id)
    return [serialize_safety_assessment(r) for r in rows]


@router.get("/safety-assessments/{assessment_id}", response_model=SafetyAssessmentResponse)
async def get_assessment_detail(
    assessment_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SafetyAssessmentResponse:
    row = await get_safety_assessment(db, current, assessment_id)
    return serialize_safety_assessment(row)


@router.post(
    "/donations/{donation_id}/safety-evidence",
    response_model=SafetyEvidenceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_safety_evidence(
    donation_id: uuid.UUID,
    payload: SafetyEvidenceCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SafetyEvidenceResponse:
    row = await add_safety_evidence(db, current, donation_id, payload)
    return SafetyEvidenceResponse.model_validate(row)


@router.get("/donations/{donation_id}/safety-evidence", response_model=list[SafetyEvidenceResponse])
async def get_donation_safety_evidence(
    donation_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SafetyEvidenceResponse]:
    rows = await list_safety_evidence(db, current, donation_id)
    return [SafetyEvidenceResponse.model_validate(r) for r in rows]


@router.post("/donations/{donation_id}/safety-submit", response_model=DonationResponse)
async def submit_for_human_safety_review(
    donation_id: uuid.UUID,
    payload: DonationActionRequest | None = None,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DonationResponse:
    donation = await transition_donation_status(
        db,
        current,
        donation_id,
        target_status="safety_pending",
        reason=payload.reason if payload else "Submitted for human food safety review",
        require_donor_org=False,
    )
    return DonationResponse.model_validate(donation)


@router.post(
    "/safety-assessments/{assessment_id}/reviews",
    response_model=SafetyReviewResponse,
    status_code=status.HTTP_201_CREATED,
)
async def review_safety_assessment(
    assessment_id: uuid.UUID,
    payload: SafetyReviewCreate,
    current: AuthenticatedUser = Depends(require_human_reviewer()),
    db: AsyncSession = Depends(get_db),
) -> SafetyReviewResponse:
    row = await create_human_safety_review(db, current, assessment_id, payload)
    return SafetyReviewResponse.model_validate(row)


@router.get("/safety-assessments/{assessment_id}/reviews", response_model=list[SafetyReviewResponse])
async def get_assessment_reviews(
    assessment_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SafetyReviewResponse]:
    rows = await list_safety_reviews(db, current, assessment_id)
    return [SafetyReviewResponse.model_validate(r) for r in rows]
