"""Controlled, one-time local-demo bootstrap for the initial `platform_admin` user."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import BadRequestError, ConflictError
from app.core.security import hash_password
from app.database.models import AuditEvent, Role, User, UserPlatformRole


async def has_active_platform_admin(db: AsyncSession) -> bool:
    """Return True if at least one active user holds an active `platform_admin` role."""
    stmt = (
        select(func.count(UserPlatformRole.id))
        .join(Role, Role.id == UserPlatformRole.role_id)
        .join(User, User.id == UserPlatformRole.user_id)
        .where(
            Role.name == "platform_admin",
            UserPlatformRole.is_active.is_(True),
            User.is_active.is_(True),
        )
    )
    return int((await db.execute(stmt)).scalar_one() or 0) > 0


async def bootstrap_platform_admin(
    db: AsyncSession,
    *,
    email: str,
    full_name: str | None = None,
    password: str | None = None,
    is_demo: bool = True,
) -> User:
    """Provision the initial `platform_admin` account once when none exists.

    Refuses repeated execution once an active `platform_admin` is present.
    Never logs or returns password hashes or credentials.
    """
    normalized_email = email.strip().lower()
    if not normalized_email or "@" not in normalized_email:
        raise BadRequestError("A valid email address is required for platform_admin bootstrap.")

    if await has_active_platform_admin(db):
        raise ConflictError(
            "An active platform_admin already exists. Repeated bootstrap is disabled.",
            code="bootstrap_already_completed",
        )

    role = (
        await db.execute(select(Role).where(Role.name == "platform_admin"))
    ).scalar_one_or_none()
    if role is None:
        raise BadRequestError(
            "The platform_admin role is not seeded. Run Alembic migrations before bootstrapping."
        )

    user = (
        await db.execute(select(User).where(func.lower(User.email) == normalized_email))
    ).scalar_one_or_none()

    now = datetime.now(timezone.utc)
    created_user = False

    if user is None:
        if not password or len(password) < 12:
            raise BadRequestError(
                "Creating a new platform_admin requires a password of at least 12 characters."
            )
        cleaned_name = (full_name or "").strip()
        if not cleaned_name:
            raise BadRequestError("Creating a new platform_admin requires a non-empty full_name.")
        user = User(
            email=normalized_email,
            password_hash=hash_password(password),
            full_name=cleaned_name,
            is_active=True,
            is_verified=True,
            email_verified=True,
            email_verified_at=now,
            is_demo=is_demo,
        )
        db.add(user)
        await db.flush()
        created_user = True
    else:
        if not user.is_active:
            raise ConflictError("Cannot bootstrap platform_admin onto a suspended user account.")
        if not user.email_verified:
            raise ConflictError(
                "Existing user must have a verified email before receiving platform_admin."
            )

    existing_assignment = (
        await db.execute(
            select(UserPlatformRole).where(
                UserPlatformRole.user_id == user.id,
                UserPlatformRole.role_id == role.id,
            )
        )
    ).scalar_one_or_none()
    if existing_assignment is None:
        db.add(
            UserPlatformRole(
                user_id=user.id,
                role_id=role.id,
                granted_by_user_id=None,
                is_active=True,
            )
        )
    else:
        existing_assignment.is_active = True

    db.add(
        AuditEvent(
            entity_type="user",
            entity_id=user.id,
            action="platform_admin_bootstrapped",
            actor_type="system",
            actor_user_id=None,
            reason="Controlled one-time initial platform_admin bootstrap",
            before_state={"created_user": created_user},
            after_state={
                "user_id": str(user.id),
                "email": user.email,
                "role": "platform_admin",
                "is_demo": user.is_demo,
            },
        )
    )
    await db.commit()
    await db.refresh(user)
    return user
