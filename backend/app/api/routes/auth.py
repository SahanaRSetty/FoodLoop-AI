"""Authentication endpoints: register, login, logout, and current-user."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_current_user
from app.database.session import get_db
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserProfileResponse,
)
from app.schemas.common import MessageResponse
from app.services.auth import authenticate_user, logout_user_token, register_user

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=UserProfileResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    """Register a new platform user account."""
    return await register_user(db, payload)


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Authenticate with email and password to receive a JWT access token."""
    return await authenticate_user(db, payload.email, payload.password)


@router.post("/logout", response_model=MessageResponse)
async def logout(
    current: AuthenticatedUser = Depends(get_current_user),
) -> MessageResponse:
    """Invalidate the current JWT access token."""
    await logout_user_token(current.token_payload)
    return MessageResponse(message="Logged out successfully")


@router.get("/me", response_model=UserProfileResponse)
async def get_me(
    current: AuthenticatedUser = Depends(get_current_user),
) -> UserProfileResponse:
    """Return the authenticated user's profile and active roles."""
    user = current.user
    return UserProfileResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        is_active=user.is_active,
        is_verified=user.is_verified,
        is_demo=user.is_demo,
        roles=sorted(current.roles),
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )
