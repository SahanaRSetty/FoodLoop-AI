"""Authentication service: registration, login, role loading, and logout."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, ForbiddenError, UnauthorizedError
from app.core.security import (
    create_access_token,
    hash_password,
    revoke_token_jti,
    verify_password,
)
from app.database.models import Role, RolePermission, User, UserPlatformRole
from app.schemas.auth import RegisterRequest, TokenResponse, UserProfileResponse


async def get_active_user_roles(db: AsyncSession, user_id: uuid.UUID) -> list[str]:
    """Return active, non-expired platform role names for a user."""
    now = datetime.now(timezone.utc)
    stmt = (
        select(Role.name)
        .join(UserPlatformRole, UserPlatformRole.role_id == Role.id)
        .where(
            UserPlatformRole.user_id == user_id,
            UserPlatformRole.is_active.is_(True),
            or_(UserPlatformRole.expires_at.is_(None), UserPlatformRole.expires_at > now),
        )
        .order_by(Role.name)
    )
    rows = (await db.execute(stmt)).scalars().all()
    return list(rows)


async def get_active_user_permissions(db: AsyncSession, user_id: uuid.UUID) -> list[str]:
    """Return distinct permission_key values granted via active non-expired platform roles."""
    now = datetime.now(timezone.utc)
    stmt = (
        select(RolePermission.permission_key)
        .join(Role, Role.id == RolePermission.role_id)
        .join(UserPlatformRole, UserPlatformRole.role_id == Role.id)
        .where(
            UserPlatformRole.user_id == user_id,
            UserPlatformRole.is_active.is_(True),
            or_(UserPlatformRole.expires_at.is_(None), UserPlatformRole.expires_at > now),
        )
        .distinct()
        .order_by(RolePermission.permission_key)
    )
    return list((await db.execute(stmt)).scalars().all())


async def register_user(db: AsyncSession, payload: RegisterRequest) -> UserProfileResponse:
    """Register a new user account with Argon2 password hashing."""
    existing = (
        await db.execute(select(User).where(func.lower(User.email) == payload.email))
    ).scalar_one_or_none()
    if existing is not None:
        raise ConflictError("An account with this email already exists", code="email_exists")

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        phone=payload.phone,
        is_active=True,
        is_verified=False,
        is_demo=False,
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("An account with this email already exists", code="email_exists") from exc

    # Assign default 'donor' platform role if present in roles table
    default_role = (await db.execute(select(Role).where(Role.name == "donor"))).scalar_one_or_none()
    if default_role is not None:
        db.add(UserPlatformRole(user_id=user.id, role_id=default_role.id, is_active=True))
        await db.flush()

    roles = await get_active_user_roles(db, user.id)
    await db.commit()
    await db.refresh(user)
    return _to_user_profile(user, roles)


async def authenticate_user(db: AsyncSession, email: str, password: str) -> TokenResponse:
    """Validate credentials and issue a signed JWT access token."""
    user = (
        await db.execute(select(User).where(func.lower(User.email) == email.strip().lower()))
    ).scalar_one_or_none()

    if user is None or not verify_password(password, user.password_hash):
        raise UnauthorizedError("Invalid email or password", code="invalid_credentials")

    if not user.is_active:
        raise ForbiddenError("User account is disabled", code="account_disabled")

    user.last_login_at = datetime.now(timezone.utc)
    roles = await get_active_user_roles(db, user.id)
    await db.commit()

    token, _jti, expires_in = create_access_token(user.id, roles=roles)
    return TokenResponse(access_token=token, expires_in=expires_in)


async def logout_user_token(token_payload: dict) -> None:
    """Revoke the current JWT access token until its expiration."""
    jti = token_payload.get("jti")
    exp = token_payload.get("exp")
    if isinstance(jti, str) and isinstance(exp, int):
        ttl = max(1, exp - int(datetime.now(timezone.utc).timestamp()))
        await revoke_token_jti(jti, ttl)


def _to_user_profile(user: User, roles: list[str]) -> UserProfileResponse:
    return UserProfileResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        is_active=user.is_active,
        is_verified=user.is_verified,
        is_demo=user.is_demo,
        roles=roles,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )
