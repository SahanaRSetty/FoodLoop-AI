"""Service layer for NGO profiles, verifications, service areas, categories, capacity, and availability."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.dependencies.auth import AuthenticatedUser, require_org_access
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.database.actor import set_db_actor
from app.database.models import (
    NgoAcceptedCategory,
    NgoAvailability,
    NgoCapacity,
    NgoProfile,
    NgoServiceArea,
    NgoVerification,
    Organisation,
)
from app.schemas.ngos import (
    NgoAcceptedCategoryCreate,
    NgoAvailabilityCreate,
    NgoCapacityUpsert,
    NgoProfileCreate,
    NgoProfileResponse,
    NgoProfileUpdate,
    NgoServiceAreaCreate,
    NgoVerificationCreate,
    NgoVerificationUpdate,
)
from app.services.notifications import (
    dispatch_notification_emails,
    notify_org_members,
    notify_role_holders,
)


async def _get_ngo_or_404(db: AsyncSession, ngo_id: uuid.UUID) -> NgoProfile:
    ngo = (
        await db.execute(
            select(NgoProfile)
            .options(selectinload(NgoProfile.organisation))
            .execution_options(populate_existing=True)
            .where(NgoProfile.id == ngo_id)
        )
    ).scalar_one_or_none()
    if ngo is None:
        raise NotFoundError("NGO profile not found")
    return ngo


def serialize_ngo_profile(ngo: NgoProfile) -> NgoProfileResponse:
    org = ngo.__dict__.get("organisation")
    return NgoProfileResponse(
        id=ngo.id,
        organisation_id=ngo.organisation_id,
        organisation_name=org.name if org else None,
        is_demo=bool(org.is_demo) if org else False,
        ngo_type=ngo.ngo_type,
        primary_location_id=ngo.primary_location_id,
        beneficiaries_served_daily=ngo.beneficiaries_served_daily,
        has_cold_storage=ngo.has_cold_storage,
        has_freezer_storage=ngo.has_freezer_storage,
        accepts_prepared_food=ngo.accepts_prepared_food,
        is_verified=ngo.is_verified,
        created_at=ngo.created_at,
        updated_at=ngo.updated_at,
    )


async def register_ngo_profile(
    db: AsyncSession, current: AuthenticatedUser, payload: NgoProfileCreate
) -> NgoProfile:
    await require_org_access(db, current, payload.organisation_id, allowed_org_roles=("owner", "admin", "manager"))
    org = (await db.execute(select(Organisation).where(Organisation.id == payload.organisation_id))).scalar_one_or_none()
    if org is None:
        raise NotFoundError("Organisation not found")
    if org.org_type != "ngo":
        raise ForbiddenError("NGO profile can only be created for an ngo organisation")

    ngo = NgoProfile(**payload.model_dump(), is_verified=False)
    ngo.organisation = org
    db.add(ngo)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("NGO profile already exists for this organisation") from exc
    await db.refresh(ngo)
    ngo.organisation = org
    return ngo


async def list_ngos(
    db: AsyncSession,
    *,
    is_verified: bool | None = None,
    has_cold_storage: bool | None = None,
    city: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[NgoProfile], int]:
    stmt = select(NgoProfile).options(selectinload(NgoProfile.organisation))
    count_stmt = select(func.count(NgoProfile.id))

    if is_verified is not None:
        stmt = stmt.where(NgoProfile.is_verified.is_(is_verified))
        count_stmt = count_stmt.where(NgoProfile.is_verified.is_(is_verified))
    if has_cold_storage is not None:
        stmt = stmt.where(NgoProfile.has_cold_storage.is_(has_cold_storage))
        count_stmt = count_stmt.where(NgoProfile.has_cold_storage.is_(has_cold_storage))
    if city:
        subq = select(NgoServiceArea.ngo_profile_id).where(
            func.lower(NgoServiceArea.city) == city.strip().lower(),
            NgoServiceArea.is_active.is_(True),
        )
        stmt = stmt.where(NgoProfile.id.in_(subq))
        count_stmt = count_stmt.where(NgoProfile.id.in_(subq))

    total = (await db.execute(count_stmt)).scalar_one()
    rows = (
        await db.execute(stmt.order_by(NgoProfile.created_at.desc()).limit(limit).offset(offset))
    ).scalars().all()
    return list(rows), int(total)


async def get_ngo_detail(db: AsyncSession, current: AuthenticatedUser, ngo_id: uuid.UUID) -> NgoProfile:
    ngo = await _get_ngo_or_404(db, ngo_id)
    if not ngo.is_verified:
        await require_org_access(
            db,
            current,
            ngo.organisation_id,
            allow_platform_roles=("admin", "operator", "verifier", "human_reviewer"),
        )
    return ngo


async def update_ngo_profile(
    db: AsyncSession, current: AuthenticatedUser, ngo_id: uuid.UUID, payload: NgoProfileUpdate
) -> NgoProfile:
    ngo = await _get_ngo_or_404(db, ngo_id)
    await require_org_access(db, current, ngo.organisation_id, allowed_org_roles=("owner", "admin", "manager"))
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(ngo, field, value)
    await db.commit()
    await db.refresh(ngo, attribute_names=["organisation"])
    return ngo


async def submit_ngo_verification(
    db: AsyncSession, current: AuthenticatedUser, ngo_id: uuid.UUID, payload: NgoVerificationCreate
) -> NgoVerification:
    ngo = await _get_ngo_or_404(db, ngo_id)
    await require_org_access(db, current, ngo.organisation_id, allowed_org_roles=("owner", "admin", "manager"))

    await set_db_actor(
        db,
        actor_type="user",
        actor_user_id=current.user.id,
        reason="Submitted NGO verification request",
    )
    verif = NgoVerification(
        ngo_profile_id=ngo.id,
        status="pending",
        submitted_by_user_id=current.user.id,
        document_reference=payload.document_reference,
        review_notes=payload.review_notes,
    )
    db.add(verif)
    await db.flush()
    notif_ids = await notify_role_holders(
        db,
        role_names=("verifier",),
        exclude_user_id=current.user.id,
        organisation_id=ngo.organisation_id,
        notification_type="ngo_verification_submitted",
        category="ngo_matching",
        title="NGO verification submitted",
        message="A new NGO verification request has been submitted for review.",
        event_key=f"ngo_verification:{verif.id}:submitted",
        related_entity_type="ngo_verification",
        related_entity_id=verif.id,
        action_url="/ngo-network",
        metadata={"ngo_profile_id": str(ngo.id), "verification_id": str(verif.id)},
    )
    await db.commit()
    await dispatch_notification_emails(db, notif_ids)
    await db.refresh(verif)
    return verif


async def list_ngo_verifications(
    db: AsyncSession, current: AuthenticatedUser, ngo_id: uuid.UUID
) -> list[NgoVerification]:
    ngo = await _get_ngo_or_404(db, ngo_id)
    await require_org_access(
        db,
        current,
        ngo.organisation_id,
        allow_platform_roles=("admin", "operator", "verifier"),
    )
    stmt = (
        select(NgoVerification)
        .where(NgoVerification.ngo_profile_id == ngo.id)
        .order_by(NgoVerification.created_at.desc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def update_ngo_verification_status(
    db: AsyncSession,
    current: AuthenticatedUser,
    verification_id: uuid.UUID,
    payload: NgoVerificationUpdate,
) -> NgoVerification:
    if not current.has_any_role("admin", "operator", "verifier"):
        raise ForbiddenError("Requires admin, operator, or verifier role")

    verif = (
        await db.execute(select(NgoVerification).where(NgoVerification.id == verification_id))
    ).scalar_one_or_none()
    if verif is None:
        raise NotFoundError("NGO verification record not found")

    ngo = await _get_ngo_or_404(db, verif.ngo_profile_id)
    await set_db_actor(
        db,
        actor_type="user",
        actor_user_id=current.user.id,
        reason=f"NGO verification status updated to {payload.status}",
    )
    verif.status = payload.status
    verif.reviewed_by_user_id = current.user.id
    if payload.review_notes is not None:
        verif.review_notes = payload.review_notes
    if payload.expires_at is not None:
        verif.expires_at = payload.expires_at
    if payload.status == "verified":
        verif.verified_at = datetime.now(timezone.utc)
        ngo.is_verified = True
    elif payload.status in ("rejected", "suspended", "expired"):
        ngo.is_verified = False

    notif_ids = await notify_org_members(
        db,
        organisation_id=ngo.organisation_id,
        notification_type="ngo_verification_reviewed",
        category="ngo_matching",
        title=f"NGO verification {payload.status}",
        message=f"Your NGO verification status was updated to '{payload.status}'.",
        event_key=f"ngo_verification:{verif.id}:status:{payload.status}",
        related_entity_type="ngo_verification",
        related_entity_id=verif.id,
        action_url="/ngo-network",
        metadata={"ngo_profile_id": str(ngo.id), "status": payload.status},
    )
    await db.commit()
    await dispatch_notification_emails(db, notif_ids)
    await db.refresh(verif)
    return verif


async def add_ngo_service_area(
    db: AsyncSession, current: AuthenticatedUser, ngo_id: uuid.UUID, payload: NgoServiceAreaCreate
) -> NgoServiceArea:
    ngo = await _get_ngo_or_404(db, ngo_id)
    await require_org_access(db, current, ngo.organisation_id, allowed_org_roles=("owner", "admin", "manager"))
    area = NgoServiceArea(ngo_profile_id=ngo.id, **payload.model_dump(), is_active=True)
    db.add(area)
    await db.commit()
    await db.refresh(area)
    return area


async def add_ngo_accepted_category(
    db: AsyncSession, current: AuthenticatedUser, ngo_id: uuid.UUID, payload: NgoAcceptedCategoryCreate
) -> NgoAcceptedCategory:
    ngo = await _get_ngo_or_404(db, ngo_id)
    await require_org_access(db, current, ngo.organisation_id, allowed_org_roles=("owner", "admin", "manager"))
    cat = NgoAcceptedCategory(ngo_profile_id=ngo.id, **payload.model_dump())
    db.add(cat)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Food category already accepted by this NGO") from exc
    await db.refresh(cat)
    return cat


async def upsert_ngo_capacity(
    db: AsyncSession, current: AuthenticatedUser, ngo_id: uuid.UUID, payload: NgoCapacityUpsert
) -> NgoCapacity:
    ngo = await _get_ngo_or_404(db, ngo_id)
    await require_org_access(db, current, ngo.organisation_id, allowed_org_roles=("owner", "admin", "manager"))
    existing = (
        await db.execute(
            select(NgoCapacity).where(
                NgoCapacity.ngo_profile_id == ngo.id,
                NgoCapacity.storage_type == payload.storage_type,
                NgoCapacity.effective_date == payload.effective_date,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        cap = NgoCapacity(ngo_profile_id=ngo.id, **payload.model_dump())
        db.add(cap)
    else:
        existing.max_capacity_kg = payload.max_capacity_kg
        existing.available_capacity_kg = payload.available_capacity_kg
        cap = existing
    await db.commit()
    await db.refresh(cap)
    return cap


async def add_ngo_availability(
    db: AsyncSession, current: AuthenticatedUser, ngo_id: uuid.UUID, payload: NgoAvailabilityCreate
) -> NgoAvailability:
    ngo = await _get_ngo_or_404(db, ngo_id)
    await require_org_access(db, current, ngo.organisation_id, allowed_org_roles=("owner", "admin", "manager"))
    avail = NgoAvailability(ngo_profile_id=ngo.id, **payload.model_dump(), is_active=True)
    db.add(avail)
    await db.commit()
    await db.refresh(avail)
    return avail
