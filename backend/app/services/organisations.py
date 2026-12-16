"""Service layer for user profiles, organisations, memberships, locations, and donor profiles."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, require_org_access
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.database.models import DonorProfile, Location, Organisation, OrganisationMembership
from app.schemas.auth import UpdateProfileRequest, UserProfileResponse
from app.schemas.organisations import (
    DonorProfileUpsert,
    LocationCreate,
    MembershipCreate,
    MembershipUpdate,
    OrganisationCreate,
    OrganisationUpdate,
)
from app.services.auth import _to_user_profile


async def update_my_profile(
    db: AsyncSession, current: AuthenticatedUser, payload: UpdateProfileRequest
) -> UserProfileResponse:
    if payload.full_name is not None:
        current.user.full_name = payload.full_name
    if payload.phone is not None:
        current.user.phone = payload.phone
    await db.commit()
    await db.refresh(current.user)
    return _to_user_profile(current.user, sorted(current.roles))


async def list_my_memberships(db: AsyncSession, user_id: uuid.UUID) -> list[OrganisationMembership]:
    stmt = (
        select(OrganisationMembership)
        .where(OrganisationMembership.user_id == user_id)
        .order_by(OrganisationMembership.created_at.desc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def create_organisation(
    db: AsyncSession, current: AuthenticatedUser, payload: OrganisationCreate
) -> Organisation:
    org = Organisation(
        name=payload.name.strip(),
        org_type=payload.org_type,
        registration_number=payload.registration_number,
        contact_email=payload.contact_email,
        contact_phone=payload.contact_phone,
        website=payload.website,
        is_active=True,
        is_demo=False,
    )
    db.add(org)
    await db.flush()

    # Creator becomes active owner of the new organisation
    db.add(
        OrganisationMembership(
            organisation_id=org.id,
            user_id=current.user.id,
            role="owner",
            is_active=True,
        )
    )
    await db.commit()
    await db.refresh(org)
    return org


async def get_organisation_for_user(
    db: AsyncSession, current: AuthenticatedUser, org_id: uuid.UUID
) -> Organisation:
    await require_org_access(db, current, org_id, allow_platform_roles=("admin", "operator"))
    org = (await db.execute(select(Organisation).where(Organisation.id == org_id))).scalar_one_or_none()
    if org is None:
        raise NotFoundError("Organisation not found")
    return org


async def update_organisation(
    db: AsyncSession, current: AuthenticatedUser, org_id: uuid.UUID, payload: OrganisationUpdate
) -> Organisation:
    await require_org_access(db, current, org_id, allowed_org_roles=("owner", "admin"))
    org = (await db.execute(select(Organisation).where(Organisation.id == org_id))).scalar_one_or_none()
    if org is None:
        raise NotFoundError("Organisation not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(org, field, value)
    await db.commit()
    await db.refresh(org)
    return org


async def list_organisation_members(
    db: AsyncSession, current: AuthenticatedUser, org_id: uuid.UUID
) -> list[OrganisationMembership]:
    await require_org_access(db, current, org_id, allow_platform_roles=("admin", "operator"))
    stmt = (
        select(OrganisationMembership)
        .where(OrganisationMembership.organisation_id == org_id)
        .order_by(OrganisationMembership.created_at)
    )
    return list((await db.execute(stmt)).scalars().all())


async def add_organisation_member(
    db: AsyncSession, current: AuthenticatedUser, org_id: uuid.UUID, payload: MembershipCreate
) -> OrganisationMembership:
    await require_org_access(db, current, org_id, allowed_org_roles=("owner", "admin"))
    membership = OrganisationMembership(
        organisation_id=org_id,
        user_id=payload.user_id,
        role=payload.role,
        is_active=True,
    )
    db.add(membership)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("User is already a member of this organisation") from exc
    await db.refresh(membership)
    return membership


async def update_organisation_member(
    db: AsyncSession,
    current: AuthenticatedUser,
    org_id: uuid.UUID,
    member_id: uuid.UUID,
    payload: MembershipUpdate,
) -> OrganisationMembership:
    await require_org_access(db, current, org_id, allowed_org_roles=("owner", "admin"))
    membership = (
        await db.execute(
            select(OrganisationMembership).where(
                OrganisationMembership.id == member_id,
                OrganisationMembership.organisation_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if membership is None:
        raise NotFoundError("Organisation membership not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(membership, field, value)
    await db.commit()
    await db.refresh(membership)
    return membership


async def create_organisation_location(
    db: AsyncSession, current: AuthenticatedUser, org_id: uuid.UUID, payload: LocationCreate
) -> Location:
    await require_org_access(db, current, org_id, allowed_org_roles=("owner", "admin", "manager"))
    loc = Location(organisation_id=org_id, **payload.model_dump())
    db.add(loc)
    await db.commit()
    await db.refresh(loc)
    return loc


async def get_donor_profile(
    db: AsyncSession, current: AuthenticatedUser, org_id: uuid.UUID
) -> DonorProfile:
    await require_org_access(db, current, org_id, allow_platform_roles=("admin", "operator"))
    profile = (
        await db.execute(select(DonorProfile).where(DonorProfile.organisation_id == org_id))
    ).scalar_one_or_none()
    if profile is None:
        raise NotFoundError("Donor profile not found")
    return profile


async def upsert_donor_profile(
    db: AsyncSession, current: AuthenticatedUser, org_id: uuid.UUID, payload: DonorProfileUpsert
) -> DonorProfile:
    await require_org_access(db, current, org_id, allowed_org_roles=("owner", "admin", "manager"))
    org = (await db.execute(select(Organisation).where(Organisation.id == org_id))).scalar_one_or_none()
    if org is None:
        raise NotFoundError("Organisation not found")
    if org.org_type != "donor":
        raise ForbiddenError("Donor profile can only be managed for donor organisations")

    profile = (
        await db.execute(select(DonorProfile).where(DonorProfile.organisation_id == org_id))
    ).scalar_one_or_none()
    if profile is None:
        profile = DonorProfile(organisation_id=org_id, **payload.model_dump())
        db.add(profile)
    else:
        for field, value in payload.model_dump().items():
            setattr(profile, field, value)
    await db.commit()
    await db.refresh(profile)
    return profile
