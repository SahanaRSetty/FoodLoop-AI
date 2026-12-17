"""Platform-wide administration API routes (Phase 20)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, require_platform_admin
from app.database.session import get_db
from app.schemas.admin import (
    AdminActionReasonRequest,
    AdminOrganisationDetail,
    AdminOrganisationMemberItem,
    AdminOrganisationSummary,
    AdminOverviewResponse,
    AdminRoleAssignmentItem,
    AdminRoleInfo,
    AdminUserDetail,
    AdminUserSummary,
    AssignRoleRequest,
    UpdateMembershipRoleRequest,
)
from app.schemas.audit import AuditEventResponse
from app.schemas.common import PaginatedResponse
from app.services.admin import (
    assign_platform_role,
    get_admin_organisation_detail,
    get_admin_overview,
    get_admin_user_detail,
    list_admin_audit_events,
    list_admin_organisations,
    list_admin_roles,
    list_admin_users,
    list_user_role_assignments,
    reactivate_organisation,
    reactivate_user_account,
    revoke_platform_role,
    suspend_organisation,
    suspend_user_account,
    update_organisation_membership_role,
)

router = APIRouter(prefix="/admin", tags=["Platform Administration"])


@router.get("/overview", response_model=AdminOverviewResponse)
async def admin_overview(
    current: AuthenticatedUser = Depends(require_platform_admin("platform_admin:overview:read")),
    db: AsyncSession = Depends(get_db),
) -> AdminOverviewResponse:
    """Platform-wide administrative metrics and recent governance activity."""
    _ = current
    return await get_admin_overview(db)


@router.get("/users", response_model=PaginatedResponse[AdminUserSummary])
async def admin_list_users(
    q: str | None = Query(default=None, max_length=120),
    is_active: bool | None = Query(default=None),
    email_verified: bool | None = Query(default=None),
    role: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current: AuthenticatedUser = Depends(require_platform_admin("platform_admin:users:read")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AdminUserSummary]:
    """List and filter platform user accounts without exposing secret fields."""
    _ = current
    return await list_admin_users(
        db,
        q=q,
        is_active=is_active,
        email_verified=email_verified,
        role=role,
        limit=limit,
        offset=offset,
    )


@router.get("/users/{user_id}", response_model=AdminUserDetail)
async def admin_get_user(
    user_id: uuid.UUID,
    current: AuthenticatedUser = Depends(require_platform_admin("platform_admin:users:read")),
    db: AsyncSession = Depends(get_db),
) -> AdminUserDetail:
    """Inspect a user account, its organisation memberships, and role assignments."""
    _ = current
    return await get_admin_user_detail(db, user_id)


@router.patch("/users/{user_id}/suspend", response_model=AdminUserDetail)
async def admin_suspend_user(
    user_id: uuid.UUID,
    payload: AdminActionReasonRequest,
    current: AuthenticatedUser = Depends(require_platform_admin("platform_admin:users:suspend")),
    db: AsyncSession = Depends(get_db),
) -> AdminUserDetail:
    """Suspend a user account, revoke active sessions, record audit, and notify user."""
    return await suspend_user_account(db, current, user_id, payload.reason)


@router.patch("/users/{user_id}/reactivate", response_model=AdminUserDetail)
async def admin_reactivate_user(
    user_id: uuid.UUID,
    payload: AdminActionReasonRequest,
    current: AuthenticatedUser = Depends(require_platform_admin("platform_admin:users:suspend")),
    db: AsyncSession = Depends(get_db),
) -> AdminUserDetail:
    """Reactivate a suspended user account while preserving email verification state."""
    return await reactivate_user_account(db, current, user_id, payload.reason)


@router.get("/organisations", response_model=PaginatedResponse[AdminOrganisationSummary])
async def admin_list_organisations(
    q: str | None = Query(default=None, max_length=120),
    org_type: str | None = Query(default=None, max_length=32),
    is_active: bool | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current: AuthenticatedUser = Depends(require_platform_admin("platform_admin:organisations:read")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AdminOrganisationSummary]:
    """List and filter organisations with NGO verification and profile summary."""
    _ = current
    return await list_admin_organisations(
        db,
        q=q,
        org_type=org_type,
        is_active=is_active,
        limit=limit,
        offset=offset,
    )


@router.get("/organisations/{organisation_id}", response_model=AdminOrganisationDetail)
async def admin_get_organisation(
    organisation_id: uuid.UUID,
    current: AuthenticatedUser = Depends(require_platform_admin("platform_admin:organisations:read")),
    db: AsyncSession = Depends(get_db),
) -> AdminOrganisationDetail:
    """Inspect an organisation, its members, verification status, and audit history."""
    _ = current
    return await get_admin_organisation_detail(db, organisation_id)


@router.patch("/organisations/{organisation_id}/suspend", response_model=AdminOrganisationDetail)
async def admin_suspend_organisation(
    organisation_id: uuid.UUID,
    payload: AdminActionReasonRequest,
    current: AuthenticatedUser = Depends(require_platform_admin("platform_admin:organisations:suspend")),
    db: AsyncSession = Depends(get_db),
) -> AdminOrganisationDetail:
    """Suspend an organisation without altering NGO verification history."""
    return await suspend_organisation(db, current, organisation_id, payload.reason)


@router.patch("/organisations/{organisation_id}/reactivate", response_model=AdminOrganisationDetail)
async def admin_reactivate_organisation(
    organisation_id: uuid.UUID,
    payload: AdminActionReasonRequest,
    current: AuthenticatedUser = Depends(require_platform_admin("platform_admin:organisations:suspend")),
    db: AsyncSession = Depends(get_db),
) -> AdminOrganisationDetail:
    """Reactivate a suspended organisation without bypassing NGO verification."""
    return await reactivate_organisation(db, current, organisation_id, payload.reason)


@router.patch(
    "/organisations/{organisation_id}/memberships/{membership_id}",
    response_model=AdminOrganisationMemberItem,
)
async def admin_update_org_membership(
    organisation_id: uuid.UUID,
    membership_id: uuid.UUID,
    payload: UpdateMembershipRoleRequest,
    current: AuthenticatedUser = Depends(require_platform_admin("platform_admin:memberships:manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminOrganisationMemberItem:
    """Update an organisation-level membership role (separate from platform roles)."""
    return await update_organisation_membership_role(
        db, current, organisation_id, membership_id, payload
    )


@router.get("/roles", response_model=list[AdminRoleInfo])
async def admin_list_roles(
    current: AuthenticatedUser = Depends(require_platform_admin("platform_admin:roles:read")),
    db: AsyncSession = Depends(get_db),
) -> list[AdminRoleInfo]:
    """List platform roles and their explicit permission descriptions."""
    _ = current
    return await list_admin_roles(db)


@router.get("/users/{user_id}/roles", response_model=list[AdminRoleAssignmentItem])
async def admin_list_user_roles(
    user_id: uuid.UUID,
    current: AuthenticatedUser = Depends(require_platform_admin("platform_admin:roles:read")),
    db: AsyncSession = Depends(get_db),
) -> list[AdminRoleAssignmentItem]:
    """List active and historical platform role assignments for a user."""
    _ = current
    return await list_user_role_assignments(db, user_id)


@router.post("/users/{user_id}/roles", response_model=AdminRoleAssignmentItem)
async def admin_assign_user_role(
    user_id: uuid.UUID,
    payload: AssignRoleRequest,
    current: AuthenticatedUser = Depends(require_platform_admin("platform_admin:roles:manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminRoleAssignmentItem:
    """Assign an allowlisted platform role to another user with audit logging."""
    return await assign_platform_role(db, current, user_id, payload)


@router.delete("/users/{user_id}/roles/{role_id}", response_model=AdminRoleAssignmentItem)
async def admin_revoke_user_role(
    user_id: uuid.UUID,
    role_id: uuid.UUID,
    reason: str = Query(default="Revoked by platform administrator", min_length=5, max_length=500),
    current: AuthenticatedUser = Depends(require_platform_admin("platform_admin:roles:manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminRoleAssignmentItem:
    """Revoke a platform role from another user while protecting the last platform_admin."""
    return await revoke_platform_role(db, current, user_id, role_id, reason.strip())


@router.get("/audit", response_model=PaginatedResponse[AuditEventResponse])
async def admin_audit_history(
    entity_type: str | None = Query(default=None, max_length=64),
    action: str | None = Query(default=None, max_length=120),
    actor_user_id: uuid.UUID | None = Query(default=None),
    entity_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current: AuthenticatedUser = Depends(require_platform_admin("platform_admin:audit:read")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AuditEventResponse]:
    """Query append-only platform audit history with filters and pagination."""
    _ = current
    return await list_admin_audit_events(
        db,
        entity_type=entity_type,
        action=action,
        actor_user_id=actor_user_id,
        entity_id=entity_id,
        limit=limit,
        offset=offset,
    )
