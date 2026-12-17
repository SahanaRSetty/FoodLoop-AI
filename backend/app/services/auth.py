"""Authentication service: registration, email verification, login, role loading, and logout."""

from __future__ import annotations

import hashlib
import logging
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    ServiceUnavailableError,
    TooManyRequestsError,
    UnauthorizedError,
)
from app.core.redis import create_redis_client
from app.core.security import (
    create_access_token,
    hash_password,
    revoke_token_jti,
    verify_password,
)
from app.database.models import (
    AuditEvent,
    EmailVerificationToken,
    Role,
    RolePermission,
    User,
    UserPlatformRole,
)
from app.schemas.auth import (
    RegisterRequest,
    RegisterResponse,
    ResendVerificationResponse,
    TokenResponse,
    UserProfileResponse,
    VerificationStatusResponse,
    VerifyEmailResponse,
)
from app.services.email import EmailDeliveryError, build_verification_url, send_verification_email
from app.services.notifications import create_notifications_for_users, dispatch_notification_emails

logger = logging.getLogger(__name__)

_RESEND_COOLDOWN_PREFIX = "auth:email_verify_cooldown:"
_RESEND_COUNT_PREFIX = "auth:email_verify_count:"
_local_resend_cooldowns: dict[str, float] = {}
_local_resend_counts: dict[str, list[float]] = {}


def hash_verification_token(raw_token: str) -> str:
    """Return the SHA-256 hex digest of a raw email verification token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_verification_token() -> tuple[str, str]:
    """Generate a cryptographically random (raw_token, sha256_hex_hash) pair."""
    raw_token = secrets.token_urlsafe(32)
    return raw_token, hash_verification_token(raw_token)


async def _enforce_resend_rate_limit(normalized_email: str) -> None:
    """Enforce per-email cooldown and hourly rate limit for verification resends."""
    settings = get_settings()
    cooldown_s = settings.email_verification_resend_cooldown_seconds
    max_per_hour = settings.email_verification_resend_max_attempts_per_hour
    cooldown_key = f"{_RESEND_COOLDOWN_PREFIX}{normalized_email}"
    count_key = f"{_RESEND_COUNT_PREFIX}{normalized_email}"

    client = create_redis_client()
    try:
        if cooldown_s > 0 and await client.exists(cooldown_key):
            raise TooManyRequestsError(
                f"Please wait {cooldown_s} seconds before requesting another verification email.",
                code="verification_cooldown",
            )
        current_count = int(await client.incr(count_key))
        if current_count == 1:
            await client.expire(count_key, 3600)
        if current_count > max_per_hour:
            raise TooManyRequestsError(
                "Too many verification email requests. Please try again later.",
                code="rate_limited",
            )
        if cooldown_s > 0:
            await client.setex(cooldown_key, cooldown_s, "1")
        return
    except TooManyRequestsError:
        raise
    except Exception:
        logger.debug("Redis unavailable for resend rate limiting; using process-local fallback")
    finally:
        await client.aclose()

    now_ts = time.monotonic()
    if cooldown_s > 0:
        last_ts = _local_resend_cooldowns.get(normalized_email)
        if last_ts is not None and (now_ts - last_ts) < cooldown_s:
            raise TooManyRequestsError(
                f"Please wait {cooldown_s} seconds before requesting another verification email.",
                code="verification_cooldown",
            )

    recent = [t for t in _local_resend_counts.get(normalized_email, []) if (now_ts - t) < 3600]
    if len(recent) >= max_per_hour:
        _local_resend_counts[normalized_email] = recent
        raise TooManyRequestsError(
            "Too many verification email requests. Please try again later.",
            code="rate_limited",
        )
    recent.append(now_ts)
    _local_resend_counts[normalized_email] = recent
    if cooldown_s > 0:
        _local_resend_cooldowns[normalized_email] = now_ts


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


async def _issue_verification_token(
    db: AsyncSession,
    user: User,
) -> tuple[str, EmailVerificationToken]:
    """Revoke prior unused tokens for `user` and create a new single-use token."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    await db.execute(
        update(EmailVerificationToken)
        .where(
            EmailVerificationToken.user_id == user.id,
            EmailVerificationToken.used_at.is_(None),
            EmailVerificationToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    raw_token, token_hash = generate_verification_token()
    token_row = EmailVerificationToken(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=now + timedelta(hours=settings.email_verification_token_expire_hours),
    )
    db.add(token_row)
    await db.flush()
    return raw_token, token_row


async def register_user(db: AsyncSession, payload: RegisterRequest) -> RegisterResponse:
    """Register a new user account with Argon2 password hashing and email verification pending."""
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
        email_verified=False,
        email_verified_at=None,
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

    raw_token, _ = await _issue_verification_token(db, user)
    db.add(
        AuditEvent(
            entity_type="user",
            entity_id=user.id,
            action="user_registered",
            actor_type="user",
            actor_user_id=user.id,
            reason="User registered with email verification pending",
            after_state={"email_verified": False},
        )
    )

    roles = await get_active_user_roles(db, user.id)
    await db.commit()
    await db.refresh(user)

    settings = get_settings()
    verification_url = build_verification_url(raw_token)
    email_sent = True
    message = (
        "Registration successful. Please check your email and click the verification link "
        "to activate sign-in access."
    )
    try:
        await send_verification_email(
            to_email=user.email,
            full_name=user.full_name,
            verification_url=verification_url,
            expires_hours=settings.email_verification_token_expire_hours,
        )
    except EmailDeliveryError:
        email_sent = False
        message = (
            "Account created, but we could not deliver the verification email right now. "
            "Please use the resend option to request a new verification link."
        )

    return RegisterResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        is_active=user.is_active,
        is_verified=user.is_verified,
        email_verified=user.email_verified,
        email_verified_at=user.email_verified_at,
        is_demo=user.is_demo,
        roles=roles,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
        verification_required=True,
        verification_email_sent=email_sent,
        message=message,
    )


async def verify_email_token(db: AsyncSession, raw_token: str) -> VerifyEmailResponse:
    """Verify a user's email address using a single-use hashed verification token."""
    token_hash = hash_verification_token(raw_token.strip())
    token_row = (
        await db.execute(
            select(EmailVerificationToken)
            .where(EmailVerificationToken.token_hash == token_hash)
            .with_for_update()
        )
    ).scalar_one_or_none()

    if token_row is None:
        raise BadRequestError(
            "Invalid verification link. Please request a new verification email.",
            code="invalid_verification_token",
        )

    if token_row.revoked_at is not None:
        raise BadRequestError(
            "This verification link has been superseded by a newer request. Please use the latest email.",
            code="token_revoked",
        )

    if token_row.used_at is not None:
        raise BadRequestError(
            "This verification link has already been used.",
            code="token_already_used",
        )

    now = datetime.now(timezone.utc)
    if token_row.expires_at <= now:
        raise BadRequestError(
            "This verification link has expired. Please request a new verification email.",
            code="token_expired",
        )

    user = (
        await db.execute(select(User).where(User.id == token_row.user_id).with_for_update())
    ).scalar_one_or_none()
    if user is None:
        raise BadRequestError("Invalid verification link.", code="invalid_verification_token")
    if not user.is_active:
        raise ForbiddenError("User account is disabled", code="account_disabled")

    token_row.used_at = now
    if not user.email_verified:
        user.email_verified = True
        user.email_verified_at = now
    user.is_verified = True

    # Revoke any other unused tokens for this user once verified.
    await db.execute(
        update(EmailVerificationToken)
        .where(
            EmailVerificationToken.user_id == user.id,
            EmailVerificationToken.id != token_row.id,
            EmailVerificationToken.used_at.is_(None),
            EmailVerificationToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )

    db.add(
        AuditEvent(
            entity_type="user",
            entity_id=user.id,
            action="email_verified",
            actor_type="user",
            actor_user_id=user.id,
            reason="User verified email address via single-use token",
            before_state={"email_verified": False},
            after_state={"email_verified": True},
        )
    )
    notif_ids = await create_notifications_for_users(
        db,
        recipient_user_ids=[user.id],
        notification_type="email_verified",
        category="account",
        title="Email address verified",
        message="Your FoodLoop AI email address has been verified. You can now sign in and access your account.",
        event_key=f"user:{user.id}:email_verified",
        related_entity_type="user",
        related_entity_id=user.id,
        action_url="/settings",
        is_security_critical=True,
    )
    await db.commit()
    await dispatch_notification_emails(db, notif_ids)

    return VerifyEmailResponse(
        verified=True,
        message="Email verified successfully. You can now sign in to FoodLoop AI.",
        email_verified_at=user.email_verified_at,
    )


async def resend_verification_email(db: AsyncSession, email: str) -> ResendVerificationResponse:
    """Issue a new verification token and send a fresh email without enumerating accounts."""
    normalized_email = email.strip().lower()
    await _enforce_resend_rate_limit(normalized_email)

    generic_message = (
        "If an unverified account exists for this email address, a new verification link has been sent."
    )

    user = (
        await db.execute(select(User).where(func.lower(User.email) == normalized_email))
    ).scalar_one_or_none()

    if user is None or not user.is_active or user.email_verified:
        return ResendVerificationResponse(email_sent=True, message=generic_message)

    raw_token, _ = await _issue_verification_token(db, user)
    db.add(
        AuditEvent(
            entity_type="user",
            entity_id=user.id,
            action="verification_email_resent",
            actor_type="user",
            actor_user_id=user.id,
            reason="Verification email resent",
        )
    )
    await db.commit()

    settings = get_settings()
    verification_url = build_verification_url(raw_token)
    try:
        await send_verification_email(
            to_email=user.email,
            full_name=user.full_name,
            verification_url=verification_url,
            expires_hours=settings.email_verification_token_expire_hours,
        )
    except EmailDeliveryError as exc:
        raise ServiceUnavailableError(
            "Unable to send verification email right now. Please try again shortly.",
            code="email_delivery_failed",
        ) from exc

    return ResendVerificationResponse(email_sent=True, message=generic_message)


async def get_verification_status(user: User) -> VerificationStatusResponse:
    """Return the authenticated user's current email verification status."""
    return VerificationStatusResponse(
        email=user.email,
        email_verified=user.email_verified,
        email_verified_at=user.email_verified_at,
    )


async def authenticate_user(db: AsyncSession, email: str, password: str) -> TokenResponse:
    """Validate credentials and issue a signed JWT access token for verified accounts."""
    user = (
        await db.execute(select(User).where(func.lower(User.email) == email.strip().lower()))
    ).scalar_one_or_none()

    if user is None or not verify_password(password, user.password_hash):
        raise UnauthorizedError("Invalid email or password", code="invalid_credentials")

    if not user.is_active:
        raise ForbiddenError("User account is disabled", code="account_disabled")

    if not user.email_verified:
        raise ForbiddenError(
            "Email verification is pending. Please verify your email address before signing in.",
            code="email_not_verified",
        )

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


def to_user_profile(user: User, roles: list[str]) -> UserProfileResponse:
    return UserProfileResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        is_active=user.is_active,
        is_verified=user.is_verified,
        email_verified=user.email_verified,
        email_verified_at=user.email_verified_at,
        is_demo=user.is_demo,
        roles=roles,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


_to_user_profile = to_user_profile
