"""Service layer for food safety assessments, evidence, and human-gated reviews."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.dependencies.auth import AuthenticatedUser
from app.core.errors import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.database.actor import set_db_actor
from app.database.models import (
    AuditEvent,
    Donation,
    SafetyAssessment,
    SafetyAssessmentRule,
    SafetyEvidence,
    SafetyReview,
    SafetyRule,
    SafetyRuleSource,
)
from app.schemas.safety import (
    SafetyAssessmentCreate,
    SafetyAssessmentResponse,
    SafetyAssessmentRuleDetail,
    SafetyEvidenceCreate,
    SafetyReviewCreate,
)
from app.services.donations import get_donation
from app.services.notifications import (
    dispatch_notification_emails,
    notify_org_members,
)


async def list_safety_rule_sources(db: AsyncSession) -> list[SafetyRuleSource]:
    stmt = select(SafetyRuleSource).where(SafetyRuleSource.is_active.is_(True)).order_by(SafetyRuleSource.name)
    return list((await db.execute(stmt)).scalars().all())


async def list_safety_rules(db: AsyncSession) -> list[SafetyRule]:
    stmt = select(SafetyRule).where(SafetyRule.is_active.is_(True)).order_by(SafetyRule.rule_code)
    return list((await db.execute(stmt)).scalars().all())


async def create_safety_assessment(
    db: AsyncSession,
    current: AuthenticatedUser,
    donation_id: uuid.UUID,
    payload: SafetyAssessmentCreate,
) -> SafetyAssessment:
    await get_donation(db, current, donation_id)
    if payload.verdict == "safe":
        raise BadRequestError("Automated safety assessments cannot use verdict 'safe'")

    # Validate referenced safety rules exist and are active before inserting
    if payload.rule_evaluations:
        requested_rule_ids = {rule_eval.safety_rule_id for rule_eval in payload.rule_evaluations}
        active_rule_ids = set(
            (
                await db.execute(
                    select(SafetyRule.id).where(
                        SafetyRule.id.in_(requested_rule_ids),
                        SafetyRule.is_active.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        missing_ids = sorted(str(rid) for rid in (requested_rule_ids - active_rule_ids))
        if missing_ids:
            raise BadRequestError(
                "One or more safety_rule_id values do not exist or are inactive; "
                "query GET /api/v1/safety/rules for valid rule IDs.",
                code="invalid_safety_rule",
                details={"missing_rule_ids": missing_ids},
            )

    assessment = SafetyAssessment(
        donation_id=donation_id,
        verdict=payload.verdict,
        risk_score=payload.risk_score,
        agent_name=payload.agent_name,
        model_version=payload.model_version,
        rationale=payload.rationale,
        findings=payload.findings,
    )
    db.add(assessment)
    await db.flush()

    for rule_eval in payload.rule_evaluations:
        db.add(
            SafetyAssessmentRule(
                assessment_id=assessment.id,
                safety_rule_id=rule_eval.safety_rule_id,
                passed=rule_eval.passed,
                notes=rule_eval.notes,
            )
        )

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise BadRequestError(
            "Safety assessment could not be saved due to invalid rule reference or duplicate rule evaluation",
            code="invalid_safety_rule",
        ) from exc
    await db.refresh(assessment)
    return await get_safety_assessment(db, current, assessment.id)


def _assessment_load_options():
    return (
        selectinload(SafetyAssessment.rule_evaluations)
        .selectinload(SafetyAssessmentRule.safety_rule)
        .selectinload(SafetyRule.source)
    )


def serialize_safety_assessment(assessment: SafetyAssessment) -> SafetyAssessmentResponse:
    details: list[SafetyAssessmentRuleDetail] = []
    for rel in assessment.rule_evaluations:
        rule = rel.safety_rule
        src = rule.source if rule else None
        details.append(
            SafetyAssessmentRuleDetail(
                safety_rule_id=rel.safety_rule_id,
                rule_code=rule.rule_code if rule else None,
                title=rule.title if rule else None,
                passed=rel.passed,
                notes=rel.notes,
                source_name=src.name if src else None,
                authority=src.authority if src else None,
                jurisdiction=src.jurisdiction if src else None,
                document_url=src.document_url if src else None,
            )
        )
    return SafetyAssessmentResponse(
        id=assessment.id,
        donation_id=assessment.donation_id,
        assessment_seq=assessment.assessment_seq,
        verdict=assessment.verdict,
        risk_score=assessment.risk_score,
        agent_name=assessment.agent_name,
        model_version=assessment.model_version,
        rationale=assessment.rationale,
        findings=assessment.findings,
        rule_evaluations=details,
        created_at=assessment.created_at,
    )


async def list_safety_assessments(
    db: AsyncSession, current: AuthenticatedUser, donation_id: uuid.UUID
) -> list[SafetyAssessment]:
    await get_donation(db, current, donation_id)
    stmt = (
        select(SafetyAssessment)
        .options(_assessment_load_options())
        .where(SafetyAssessment.donation_id == donation_id)
        .order_by(SafetyAssessment.assessment_seq.desc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def get_safety_assessment(
    db: AsyncSession, current: AuthenticatedUser, assessment_id: uuid.UUID
) -> SafetyAssessment:
    assessment = (
        await db.execute(
            select(SafetyAssessment)
            .options(_assessment_load_options())
            .where(SafetyAssessment.id == assessment_id)
        )
    ).scalar_one_or_none()
    if assessment is None:
        raise NotFoundError("Safety assessment not found")
    await get_donation(db, current, assessment.donation_id)
    return assessment


async def add_safety_evidence(
    db: AsyncSession,
    current: AuthenticatedUser,
    donation_id: uuid.UUID,
    payload: SafetyEvidenceCreate,
) -> SafetyEvidence:
    await get_donation(db, current, donation_id)
    evidence = SafetyEvidence(
        donation_id=donation_id,
        assessment_id=payload.assessment_id,
        uploaded_by_user_id=current.user.id,
        evidence_type=payload.evidence_type,
        file_path=payload.file_path,
        content_hash=payload.content_hash,
        summary=payload.summary,
        extra_metadata=payload.extra_metadata,
    )
    db.add(evidence)
    await db.commit()
    await db.refresh(evidence)
    return evidence


async def list_safety_evidence(
    db: AsyncSession, current: AuthenticatedUser, donation_id: uuid.UUID
) -> list[SafetyEvidence]:
    await get_donation(db, current, donation_id)
    stmt = (
        select(SafetyEvidence)
        .where(SafetyEvidence.donation_id == donation_id)
        .order_by(SafetyEvidence.created_at.desc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def create_human_safety_review(
    db: AsyncSession,
    current: AuthenticatedUser,
    assessment_id: uuid.UUID,
    payload: SafetyReviewCreate,
) -> SafetyReview:
    if "human_reviewer" not in current.roles:
        raise ForbiddenError("Only an active human_reviewer can submit a safety review")

    assessment = (
        await db.execute(select(SafetyAssessment).where(SafetyAssessment.id == assessment_id))
    ).scalar_one_or_none()
    if assessment is None:
        raise NotFoundError("Safety assessment not found")

    donation = (
        await db.execute(select(Donation).where(Donation.id == assessment.donation_id))
    ).scalar_one_or_none()
    if donation is None:
        raise NotFoundError("Donation not found")

    if donation.created_by_user_id == current.user.id:
        raise ForbiddenError("Reviewers cannot review a donation they created", code="self_review_forbidden")

    review = SafetyReview(
        assessment_id=assessment.id,
        reviewer_user_id=current.user.id,
        decision=payload.decision,
        rationale=payload.rationale,
        conditions=payload.conditions,
    )
    db.add(review)
    try:
        await db.flush()
        db.add(
            AuditEvent(
                entity_type="safety_review",
                entity_id=review.id,
                action=f"review_{payload.decision}",
                actor_type="user",
                actor_user_id=current.user.id,
                reason=payload.rationale,
                after_state={
                    "assessment_id": str(assessment.id),
                    "donation_id": str(donation.id),
                    "decision": payload.decision,
                },
            )
        )
        # If human reviewer approves and donation is in safety_pending, transition donation to approved
        if payload.decision == "approved" and donation.status == "safety_pending":
            await set_db_actor(
                db,
                actor_type="user",
                actor_user_id=current.user.id,
                reason=f"Human safety review approved: {payload.rationale[:120]}",
            )
            donation.status = "approved"
        elif payload.decision == "rejected" and donation.status == "safety_pending":
            await set_db_actor(
                db,
                actor_type="user",
                actor_user_id=current.user.id,
                reason=f"Human safety review rejected: {payload.rationale[:120]}",
            )
            donation.status = "safety_rejected"
        notif_ids = await notify_org_members(
            db,
            organisation_id=donation.donor_organisation_id,
            notification_type="safety_review_completed",
            category="food_safety",
            title=f"Food safety review {payload.decision}: {donation.title}",
            message=f"Human reviewer recorded decision '{payload.decision}' for '{donation.title}'.",
            event_key=f"safety_review:{review.id}:{payload.decision}",
            related_entity_type="donation",
            related_entity_id=donation.id,
            action_url="/donations",
            metadata={"donation_id": str(donation.id), "decision": payload.decision},
        )
        await db.commit()
    except DBAPIError as exc:
        await db.rollback()
        raise ConflictError(f"Safety review rejected by database integrity rules: {exc.orig}") from exc

    await dispatch_notification_emails(db, notif_ids)
    await db.refresh(review)
    return review


async def list_safety_reviews(
    db: AsyncSession, current: AuthenticatedUser, assessment_id: uuid.UUID
) -> list[SafetyReview]:
    await get_safety_assessment(db, current, assessment_id)
    stmt = (
        select(SafetyReview)
        .where(SafetyReview.assessment_id == assessment_id)
        .order_by(SafetyReview.review_seq)
    )
    return list((await db.execute(stmt)).scalars().all())
