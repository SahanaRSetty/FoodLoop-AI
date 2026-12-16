"""End-to-end donation lifecycle workflow state aggregator (Phase 2E/2F)."""

from __future__ import annotations

import uuid

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.dependencies.auth import AuthenticatedUser
from app.database.models import (
    DeliveryConfirmation,
    DistributionVerification,
    DonationStatusHistory,
    ImpactEstimate,
    MatchingRequest,
    PickupPlan,
    SafetyAssessment,
    SafetyReview,
    TransportAssignment,
    VerifiedDistribution,
)
from app.schemas.donations import DonationResponse, DonationStatusHistoryResponse
from app.schemas.impact import ImpactEstimateResponse
from app.schemas.logistics import PickupPlanResponse, TransportAssignmentResponse
from app.schemas.matching import MatchingRequestResponse
from app.schemas.safety import SafetyAssessmentResponse, SafetyReviewResponse
from app.schemas.verification import (
    DeliveryConfirmationResponse,
    DistributionVerificationResponse,
    VerifiedDistributionResponse,
)
from app.services.donations import get_donation


class DonationWorkflowSnapshot(BaseModel):
    """Unified view of a donation's progression across all Phase 2e business workflows."""

    donation: DonationResponse
    status_history: list[DonationStatusHistoryResponse]
    latest_safety_assessment: SafetyAssessmentResponse | None
    safety_reviews: list[SafetyReviewResponse]
    matching_requests: list[MatchingRequestResponse]
    pickup_plans: list[PickupPlanResponse]
    transport_assignments: list[TransportAssignmentResponse]
    delivery_confirmations: list[DeliveryConfirmationResponse]
    distribution_verifications: list[DistributionVerificationResponse]
    verified_distribution: VerifiedDistributionResponse | None
    impact_estimates: list[ImpactEstimateResponse]


async def get_donation_workflow_snapshot(
    db: AsyncSession, current: AuthenticatedUser, donation_id: uuid.UUID
) -> DonationWorkflowSnapshot:
    """Assemble the complete cross-domain workflow state for a donation."""
    donation = await get_donation(db, current, donation_id)

    history = (
        await db.execute(
            select(DonationStatusHistory)
            .where(DonationStatusHistory.donation_id == donation_id)
            .order_by(DonationStatusHistory.created_at)
        )
    ).scalars().all()

    latest_assessment = (
        await db.execute(
            select(SafetyAssessment)
            .where(SafetyAssessment.donation_id == donation_id)
            .order_by(SafetyAssessment.assessment_seq.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    reviews: list[SafetyReview] = []
    if latest_assessment is not None:
        reviews = list(
            (
                await db.execute(
                    select(SafetyReview)
                    .where(SafetyReview.assessment_id == latest_assessment.id)
                    .order_by(SafetyReview.review_seq)
                )
            )
            .scalars()
            .all()
        )

    match_reqs = (
        await db.execute(
            select(MatchingRequest)
            .options(selectinload(MatchingRequest.candidates))
            .where(MatchingRequest.donation_id == donation_id)
            .order_by(MatchingRequest.created_at.desc())
        )
    ).scalars().all()

    pickup_plans = (
        await db.execute(
            select(PickupPlan).where(PickupPlan.donation_id == donation_id).order_by(PickupPlan.created_at.desc())
        )
    ).scalars().all()

    assignments = (
        await db.execute(
            select(TransportAssignment)
            .where(TransportAssignment.donation_id == donation_id)
            .order_by(TransportAssignment.created_at.desc())
        )
    ).scalars().all()

    deliveries = (
        await db.execute(
            select(DeliveryConfirmation)
            .where(DeliveryConfirmation.donation_id == donation_id)
            .order_by(DeliveryConfirmation.confirmed_at.desc())
        )
    ).scalars().all()

    verifs = (
        await db.execute(
            select(DistributionVerification)
            .where(DistributionVerification.donation_id == donation_id)
            .order_by(DistributionVerification.created_at.desc())
        )
    ).scalars().all()

    verified_dist = (
        await db.execute(
            select(VerifiedDistribution).where(VerifiedDistribution.donation_id == donation_id)
        )
    ).scalar_one_or_none()

    estimates = (
        await db.execute(
            select(ImpactEstimate)
            .where(ImpactEstimate.donation_id == donation_id)
            .order_by(ImpactEstimate.created_at.desc())
        )
    ).scalars().all()

    return DonationWorkflowSnapshot(
        donation=DonationResponse.model_validate(donation),
        status_history=[DonationStatusHistoryResponse.model_validate(h) for h in history],
        latest_safety_assessment=(
            SafetyAssessmentResponse.model_validate(latest_assessment) if latest_assessment else None
        ),
        safety_reviews=[SafetyReviewResponse.model_validate(r) for r in reviews],
        matching_requests=[MatchingRequestResponse.model_validate(m) for m in match_reqs],
        pickup_plans=[PickupPlanResponse.model_validate(p) for p in pickup_plans],
        transport_assignments=[TransportAssignmentResponse.model_validate(a) for a in assignments],
        delivery_confirmations=[DeliveryConfirmationResponse.model_validate(d) for d in deliveries],
        distribution_verifications=[DistributionVerificationResponse.model_validate(v) for v in verifs],
        verified_distribution=(
            VerifiedDistributionResponse.model_validate(verified_dist) if verified_dist else None
        ),
        impact_estimates=[ImpactEstimateResponse.model_validate(e) for e in estimates],
    )
