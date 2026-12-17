"""Authentication endpoints: register, email verification, login, logout, and current-user."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_current_user
from app.database.session import get_db
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    RegisterResponse,
    ResendVerificationRequest,
    ResendVerificationResponse,
    TokenResponse,
    UserProfileResponse,
    VerificationStatusResponse,
    VerifyEmailRequest,
    VerifyEmailResponse,
)
from app.schemas.common import MessageResponse
from app.services.auth import (
    authenticate_user,
    get_verification_status,
    logout_user_token,
    register_user,
    resend_verification_email,
    to_user_profile,
    verify_email_token,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> RegisterResponse:
    """Register a new platform user account with email verification pending."""
    return await register_user(db, payload)


@router.post("/verify-email", response_model=VerifyEmailResponse)
async def verify_email(
    payload: VerifyEmailRequest,
    db: AsyncSession = Depends(get_db),
) -> VerifyEmailResponse:
    """Verify a user's email address using a single-use verification token."""
    return await verify_email_token(db, payload.token)


@router.post("/resend-verification", response_model=ResendVerificationResponse)
async def resend_verification(
    payload: ResendVerificationRequest,
    db: AsyncSession = Depends(get_db),
) -> ResendVerificationResponse:
    """Resend an email verification link with rate limiting and anti-enumeration."""
    return await resend_verification_email(db, payload.email)


@router.get("/verification-status", response_model=VerificationStatusResponse)
async def verification_status(
    current: AuthenticatedUser = Depends(get_current_user),
) -> VerificationStatusResponse:
    """Return the authenticated user's email verification status."""
    return await get_verification_status(current.user)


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
    return to_user_profile(current.user, sorted(current.roles))
