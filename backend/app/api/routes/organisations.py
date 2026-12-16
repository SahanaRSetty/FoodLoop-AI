"""Organisation, membership, location, and donor-profile endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_current_user
from app.database.session import get_db
from app.schemas.organisations import (
    DonorProfileResponse,
    DonorProfileUpsert,
    LocationCreate,
    LocationResponse,
    MembershipCreate,
    MembershipResponse,
    MembershipUpdate,
    OrganisationCreate,
    OrganisationResponse,
    OrganisationUpdate,
)
from app.services.organisations import (
    add_organisation_member,
    create_organisation,
    create_organisation_location,
    get_donor_profile,
    get_organisation_for_user,
    list_organisation_members,
    update_organisation,
    update_organisation_member,
    upsert_donor_profile,
)

router = APIRouter(prefix="/organisations", tags=["Organisations"])


@router.post("", response_model=OrganisationResponse, status_code=status.HTTP_201_CREATED)
async def create_org(
    payload: OrganisationCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrganisationResponse:
    org = await create_organisation(db, current, payload)
    return OrganisationResponse.model_validate(org)


@router.get("/{org_id}", response_model=OrganisationResponse)
async def get_org(
    org_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrganisationResponse:
    org = await get_organisation_for_user(db, current, org_id)
    return OrganisationResponse.model_validate(org)


@router.patch("/{org_id}", response_model=OrganisationResponse)
async def patch_org(
    org_id: uuid.UUID,
    payload: OrganisationUpdate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrganisationResponse:
    org = await update_organisation(db, current, org_id, payload)
    return OrganisationResponse.model_validate(org)


@router.get("/{org_id}/members", response_model=list[MembershipResponse])
async def get_org_members(
    org_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MembershipResponse]:
    rows = await list_organisation_members(db, current, org_id)
    return [MembershipResponse.model_validate(r) for r in rows]


@router.post("/{org_id}/members", response_model=MembershipResponse, status_code=status.HTTP_201_CREATED)
async def add_org_member(
    org_id: uuid.UUID,
    payload: MembershipCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MembershipResponse:
    m = await add_organisation_member(db, current, org_id, payload)
    return MembershipResponse.model_validate(m)


@router.patch("/{org_id}/members/{member_id}", response_model=MembershipResponse)
async def patch_org_member(
    org_id: uuid.UUID,
    member_id: uuid.UUID,
    payload: MembershipUpdate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MembershipResponse:
    m = await update_organisation_member(db, current, org_id, member_id, payload)
    return MembershipResponse.model_validate(m)


@router.post("/{org_id}/locations", response_model=LocationResponse, status_code=status.HTTP_201_CREATED)
async def add_org_location(
    org_id: uuid.UUID,
    payload: LocationCreate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LocationResponse:
    loc = await create_organisation_location(db, current, org_id, payload)
    return LocationResponse.model_validate(loc)


@router.get("/{org_id}/donor-profile", response_model=DonorProfileResponse)
async def read_donor_profile(
    org_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DonorProfileResponse:
    profile = await get_donor_profile(db, current, org_id)
    return DonorProfileResponse.model_validate(profile)


@router.put("/{org_id}/donor-profile", response_model=DonorProfileResponse)
async def write_donor_profile(
    org_id: uuid.UUID,
    payload: DonorProfileUpsert,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DonorProfileResponse:
    profile = await upsert_donor_profile(db, current, org_id, payload)
    return DonorProfileResponse.model_validate(profile)
