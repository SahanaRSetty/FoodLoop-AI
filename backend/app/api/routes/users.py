"""User profile and membership endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_current_user
from app.database.session import get_db
from app.schemas.auth import UpdateProfileRequest, UserProfileResponse
from app.schemas.organisations import MembershipResponse
from app.services.auth import _to_user_profile
from app.services.organisations import list_my_memberships, update_my_profile

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserProfileResponse)
async def get_my_profile(
    current: AuthenticatedUser = Depends(get_current_user),
) -> UserProfileResponse:
    return _to_user_profile(current.user, sorted(current.roles))


@router.patch("/me", response_model=UserProfileResponse)
async def patch_my_profile(
    payload: UpdateProfileRequest,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    return await update_my_profile(db, current, payload)


@router.get("/me/memberships", response_model=list[MembershipResponse])
async def get_my_memberships(
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MembershipResponse]:
    rows = await list_my_memberships(db, current.user.id)
    return [MembershipResponse.model_validate(r) for r in rows]
