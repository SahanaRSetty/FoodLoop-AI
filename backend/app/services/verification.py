"""Service layer for delivery confirmations and human-gated distribution verification."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser
from app.core.config import get_settings
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.database.actor import set_db_actor
from app.database.models import (
    DeliveryConfirmation,
    DistributionVerification,
    Donation,
    TransportAssignment,
    VerificationStatusHistory,
    VerifiedDistribution,
)
from app.schemas.verification import (
    DeliveryConfirmationCreate,
    DistributionVerificationCreate,
    DistributionVerificationReview,
)
from app.services.donations import get_donation
from app.services.notifications import (
    dispatch_notification_emails,
    notify_org_members,
    notify_role_holders,
)


async def create_delivery_confirmation(
    db: AsyncSession, current: AuthenticatedUser, payload: DeliveryConfirmationCreate
) -> DeliveryConfirmation:
    donation = await get_donation(db, current, payload.donation_id)
    if payload.assignment_id is not None:
        assignment = (
            await db.execute(
                select(TransportAssignment).where(TransportAssignment.id == payload.assignment_id)
            )
        ).scalar_one_or_none()
        if assignment is None or assignment.donation_id != payload.donation_id:
            raise ConflictError("Transport assignment does not belong to the specified donation")

    # Prevent duplicate confirmations of the same type for the same donation & assignment
    existing_confs = (
        await db.execute(
            select(DeliveryConfirmation).where(
                DeliveryConfirmation.donation_id == payload.donation_id,
                DeliveryConfirmation.assignment_id == payload.assignment_id,
            )
        )
    ).scalars().all()
    for c in existing_confs:
        meta = c.evidence_metadata or {}
        if meta.get("confirmation_type", "delivery") == payload.confirmation_type:
            raise ConflictError(
                f"A '{payload.confirmation_type}' confirmation already exists for this donation and assignment",
                code="duplicate_confirmation",
            )

    merged_metadata = {
        **(payload.evidence_metadata or {}),
        "confirmation_type": payload.confirmation_type,
        "recipient_representative": payload.recipient_representative,
        "evidence_description": payload.evidence_description,
        "attachment_references": payload.attachment_references,
        "attachment_storage_note": "Metadata-only references; binary file upload storage is deferred.",
    }

    conf = DeliveryConfirmation(
        donation_id=payload.donation_id,
        assignment_id=payload.assignment_id,
        ngo_profile_id=payload.ngo_profile_id,
        confirmed_by_user_id=current.user.id,
        received_weight_kg=payload.received_weight_kg,
        condition_notes=payload.condition_notes,
        evidence_metadata=merged_metadata,
        confirmed_at=payload.confirmed_at,
    )
    db.add(conf)
    await db.flush()
    notif_ids = await notify_org_members(
        db,
        organisation_id=donation.donor_organisation_id,
        notification_type="delivery_confirmation_submitted",
        category="verification",
        title=f"Delivery confirmation submitted: {donation.title}",
        message=f"Delivery confirmation ({payload.received_weight_kg} kg) recorded for '{donation.title}'.",
        event_key=f"delivery_confirmation:{conf.id}:submitted",
        related_entity_type="delivery_confirmation",
        related_entity_id=conf.id,
        action_url="/logistics",
        metadata={"donation_id": str(donation.id), "confirmation_id": str(conf.id)},
    )
    await db.commit()
    await dispatch_notification_emails(db, notif_ids)
    await db.refresh(conf)
    return conf


async def create_distribution_verification(
    db: AsyncSession, current: AuthenticatedUser, payload: DistributionVerificationCreate
) -> DistributionVerification:
    donation = await get_donation(db, current, payload.donation_id)
    await set_db_actor(
        db,
        actor_type="user",
        actor_user_id=current.user.id,
        reason="Submitted distribution verification",
    )
    verif = DistributionVerification(
        donation_id=payload.donation_id,
        assignment_id=payload.assignment_id,
        delivery_confirmation_id=payload.delivery_confirmation_id,
        status="pending",
        verified_weight_kg=payload.verified_weight_kg,
        counts_toward_verified_metrics=False,
        verification_notes=payload.verification_notes,
    )
    db.add(verif)
    await db.flush()
    notif_ids = await notify_role_holders(
        db,
        role_names=("verifier",),
        exclude_user_id=current.user.id,
        organisation_id=donation.donor_organisation_id,
        notification_type="distribution_verification_pending",
        category="verification",
        title=f"Distribution verification pending: {donation.title}",
        message=f"Distribution verification for '{donation.title}' is awaiting human verifier review.",
        event_key=f"dist_verification:{verif.id}:pending",
        related_entity_type="distribution_verification",
        related_entity_id=verif.id,
        action_url="/logistics",
        metadata={"donation_id": str(donation.id), "verification_id": str(verif.id)},
    )
    try:
        await db.commit()
    except DBAPIError as exc:
        await db.rollback()
        raise ConflictError(f"Distribution verification rejected: {exc.orig}") from exc
    await dispatch_notification_emails(db, notif_ids)
    await db.refresh(verif)
    return verif


async def get_distribution_verification(
    db: AsyncSession, current: AuthenticatedUser, verification_id: uuid.UUID
) -> DistributionVerification:
    verif = (
        await db.execute(
            select(DistributionVerification).where(DistributionVerification.id == verification_id)
        )
    ).scalar_one_or_none()
    if verif is None:
        raise NotFoundError("Distribution verification not found")
    await get_donation(db, current, verif.donation_id)
    return verif


async def review_distribution_verification(
    db: AsyncSession,
    current: AuthenticatedUser,
    verification_id: uuid.UUID,
    payload: DistributionVerificationReview,
) -> DistributionVerification:
    if not current.has_any_role("admin", "verifier", "human_reviewer"):
        raise ForbiddenError("Human verification requires admin, verifier, or human_reviewer role")

    verif = await get_distribution_verification(db, current, verification_id)
    donation = (
        await db.execute(select(Donation).where(Donation.id == verif.donation_id))
    ).scalar_one()

    assignment_mode: str | None = None
    assignment_status: str | None = None
    if verif.assignment_id is not None:
        assignment = (
            await db.execute(
                select(TransportAssignment).where(TransportAssignment.id == verif.assignment_id)
            )
        ).scalar_one()
        assignment_mode = assignment.execution_mode
        assignment_status = assignment.status

    eligible_for_metrics = (
        payload.status == "verified"
        and not donation.is_demo
        and assignment_mode != "simulation"
    )

    await set_db_actor(
        db,
        actor_type="user",
        actor_user_id=current.user.id,
        reason=payload.verification_notes or f"Verification reviewed -> {payload.status}",
    )
    verif.status = payload.status
    verif.verified_by_user_id = current.user.id
    verif.verified_weight_kg = payload.verified_weight_kg
    if donation.total_estimated_weight_kg > 0:
        diff_pct = (
            abs(donation.total_estimated_weight_kg - payload.verified_weight_kg)
            / donation.total_estimated_weight_kg
        ) * 100
        verif.discrepancy_pct = round(diff_pct, 2)
    verif.verification_notes = payload.verification_notes
    verif.counts_toward_verified_metrics = eligible_for_metrics
    if payload.status == "verified":
        verif.verified_at = datetime.now(timezone.utc)

    try:
        await db.flush()
        if eligible_for_metrics and payload.ngo_profile_id is not None and payload.verified_weight_kg > 0:
            db.add(
                VerifiedDistribution(
                    donation_id=donation.id,
                    verification_id=verif.id,
                    ngo_profile_id=payload.ngo_profile_id,
                    verified_weight_kg=payload.verified_weight_kg,
                    beneficiaries_reached=payload.beneficiaries_reached,
                    distributed_at=verif.verified_at or datetime.now(timezone.utc),
                )
            )
            await db.flush()

        # Coordinate donation completion status with DB integrity rules
        if donation.status == "delivered" and payload.status == "verified":
            if eligible_for_metrics:
                donation.status = "verified"
            elif assignment_mode == "simulation" and assignment_status == "delivered":
                donation.status = "completed_simulated"
        sim_note = " (SIMULATION)" if assignment_mode == "simulation" else ""
        notif_ids = await notify_org_members(
            db,
            organisation_id=donation.donor_organisation_id,
            notification_type="distribution_verification_reviewed",
            category="verification",
            title=f"Distribution verification {payload.status}{sim_note}: {donation.title}",
            message=f"Human verifier marked distribution '{donation.title}' as '{payload.status}'{sim_note}.",
            event_key=f"dist_verification:{verif.id}:reviewed:{payload.status}",
            related_entity_type="distribution_verification",
            related_entity_id=verif.id,
            action_url="/logistics",
            metadata={"donation_id": str(donation.id), "status": payload.status},
        )
        await db.commit()
    except DBAPIError as exc:
        await db.rollback()
        raise ConflictError(f"Distribution verification review rejected: {exc.orig}") from exc

    await dispatch_notification_emails(db, notif_ids)
    await db.refresh(verif)
    return verif


async def get_verification_history(
    db: AsyncSession, current: AuthenticatedUser, verification_id: uuid.UUID
) -> list[VerificationStatusHistory]:
    await get_distribution_verification(db, current, verification_id)
    stmt = (
        select(VerificationStatusHistory)
        .where(VerificationStatusHistory.verification_id == verification_id)
        .order_by(VerificationStatusHistory.created_at)
    )
    return list((await db.execute(stmt)).scalars().all())


async def list_distribution_verifications(
    db: AsyncSession,
    *,
    status_filter: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[DistributionVerification], int]:
    stmt = select(DistributionVerification)
    count_stmt = select(func.count(DistributionVerification.id))
    if status_filter:
        stmt = stmt.where(DistributionVerification.status == status_filter)
        count_stmt = count_stmt.where(DistributionVerification.status == status_filter)
    total = (await db.execute(count_stmt)).scalar_one()
    rows = (
        await db.execute(stmt.order_by(DistributionVerification.created_at.desc()).limit(limit).offset(offset))
    ).scalars().all()
    return list(rows), int(total)


async def list_verified_distributions(
    db: AsyncSession, *, limit: int = 20, offset: int = 0
) -> tuple[list[VerifiedDistribution], int]:
    total = (await db.execute(select(func.count(VerifiedDistribution.id)))).scalar_one()
    rows = (
        await db.execute(
            select(VerifiedDistribution)
            .order_by(VerifiedDistribution.distributed_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()
    return list(rows), int(total)
