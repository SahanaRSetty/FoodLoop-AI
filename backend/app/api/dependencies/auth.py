"""FastAPI authentication, RBAC, and organisation-level authorization dependencies."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token, is_token_revoked, is_user_session_revoked
from app.database.models import OrganisationMembership, User
from app.database.session import get_db
from app.services.auth import get_active_user_permissions, get_active_user_roles

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedUser:
    """Resolved authenticated user and active platform roles for the current request."""

    user: User
    roles: frozenset[str]
    token_payload: dict
    permissions: frozenset[str] = frozenset()

    @property
    def is_admin(self) -> bool:
        return "admin" in self.roles

    @property
    def is_platform_admin(self) -> bool:
        return "platform_admin" in self.roles

    def has_any_role(self, *allowed_roles: str) -> bool:
        return self.is_admin or bool(self.roles & set(allowed_roles))

    def has_permission(self, permission_key: str) -> bool:
        return self.is_admin or permission_key in self.permissions


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> AuthenticatedUser:
    """Authenticate the request via Bearer JWT and load active user & roles."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Authentication credentials were not provided")

    payload = decode_access_token(credentials.credentials)
    jti = payload.get("jti")
    if isinstance(jti, str) and await is_token_revoked(jti):
        raise UnauthorizedError("Access token has been revoked", code="token_revoked")

    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except ValueError as exc:
        raise UnauthorizedError("Invalid token subject", code="invalid_token") from exc

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise UnauthorizedError("Authenticated user no longer exists", code="invalid_token")
    if not user.is_active:
        raise ForbiddenError("User account is disabled", code="account_disabled")
    if await is_user_session_revoked(user.id, payload.get("iat")):
        raise UnauthorizedError("User session has been revoked", code="session_revoked")
    if not user.email_verified:
        raise ForbiddenError(
            "Email verification is pending. Please verify your email address.",
            code="email_not_verified",
        )

    roles = frozenset(await get_active_user_roles(db, user.id))
    permissions = frozenset(await get_active_user_permissions(db, user.id))
    return AuthenticatedUser(user=user, roles=roles, token_payload=payload, permissions=permissions)


def require_roles(*allowed_roles: str):
    """Dependency factory requiring the user to hold at least one of the specified roles (or admin)."""

    async def _dependency(current: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
        if not current.has_any_role(*allowed_roles):
            raise ForbiddenError(
                f"Requires one of roles: {', '.join(allowed_roles)}",
                code="insufficient_role",
            )
        return current

    return _dependency


def require_human_reviewer():
    """Dependency strictly requiring an active `human_reviewer` role (not even admin bypasses)."""

    async def _dependency(current: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
        if "human_reviewer" not in current.roles:
            raise ForbiddenError(
                "Food safety review requires an active human_reviewer role",
                code="human_reviewer_required",
            )
        return current

    return _dependency


def require_permissions(*required_keys: str):
    """Dependency factory requiring all specified permission keys (or admin role)."""

    async def _dependency(current: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
        missing = [k for k in required_keys if not current.has_permission(k)]
        if missing:
            raise ForbiddenError(
                f"Missing required permission(s): {', '.join(missing)}",
                code="insufficient_permission",
            )
        return current

    return _dependency


def require_platform_admin(*required_permissions: str):
    """Strict dependency requiring the dedicated `platform_admin` role and optional permissions.

    Operators, legacy admins, and organisation-level admins do not implicitly gain access.
    """

    async def _dependency(current: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
        if not current.is_platform_admin:
            raise ForbiddenError(
                "Platform administration requires the dedicated platform_admin role",
                code="platform_admin_required",
            )
        missing = [p for p in required_permissions if p not in current.permissions]
        if missing:
            raise ForbiddenError(
                f"Missing required platform_admin permission(s): {', '.join(missing)}",
                code="insufficient_permission",
            )
        return current

    return _dependency


async def get_user_organisation_ids(db: AsyncSession, user_id: uuid.UUID) -> list[uuid.UUID]:
    """Return all organisation IDs where the user has an active membership."""
    stmt = select(OrganisationMembership.organisation_id).where(
        OrganisationMembership.user_id == user_id,
        OrganisationMembership.is_active.is_(True),
    )
    return list((await db.execute(stmt)).scalars().all())


async def require_org_access(
    db: AsyncSession,
    current: AuthenticatedUser,
    organisation_id: uuid.UUID,
    *,
    allowed_org_roles: tuple[str, ...] | None = None,
    allow_platform_roles: tuple[str, ...] = ("admin",),
) -> OrganisationMembership | None:
    """Verify the user has platform-level override or active organisation membership."""
    if any(r in current.roles for r in allow_platform_roles):
        return None

    membership = (
        await db.execute(
            select(OrganisationMembership).where(
                OrganisationMembership.organisation_id == organisation_id,
                OrganisationMembership.user_id == current.user.id,
                OrganisationMembership.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()

    if membership is None:
        raise ForbiddenError("You do not have access to this organisation", code="org_access_denied")

    if allowed_org_roles is not None and membership.role not in allowed_org_roles:
        raise ForbiddenError(
            f"Organisation action requires role: {', '.join(allowed_org_roles)}",
            code="org_role_denied",
        )
    return membership
