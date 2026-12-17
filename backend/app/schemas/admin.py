"""Pydantic schemas for Phase 20 platform-wide administration APIs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.database.models.constants import ORG_MEMBERSHIP_ROLES, PLATFORM_ROLES
from app.schemas.audit import AuditEventResponse
from app.schemas.common import ORMModel


class AdminActionReasonRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=1000)

    @field_validator("reason")
    @classmethod
    def _validate_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 5:
            raise ValueError("Reason must be at least 5 characters")
        return cleaned


class AssignRoleRequest(BaseModel):
    role_name: str = Field(min_length=2, max_length=64)
    reason: str = Field(min_length=5, max_length=1000)
    confirm: bool = True

    @field_validator("role_name")
    @classmethod
    def _validate_role_name(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned not in PLATFORM_ROLES:
            raise ValueError(f"Invalid platform role '{cleaned}'")
        return cleaned

    @field_validator("reason")
    @classmethod
    def _validate_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 5:
            raise ValueError("Reason must be at least 5 characters")
        return cleaned


class UpdateMembershipRoleRequest(BaseModel):
    role: str = Field(min_length=2, max_length=32)
    is_active: bool = True
    reason: str = Field(min_length=5, max_length=1000)

    @field_validator("role")
    @classmethod
    def _validate_membership_role(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned not in ORG_MEMBERSHIP_ROLES:
            raise ValueError(f"Invalid organisation membership role '{cleaned}'")
        return cleaned


class AdminPermissionInfo(ORMModel):
    permission_key: str
    description: str | None


class AdminRoleInfo(ORMModel):
    id: uuid.UUID
    name: str
    description: str | None
    is_system: bool
    permissions: list[AdminPermissionInfo] = Field(default_factory=list)


class AdminRoleAssignmentItem(BaseModel):
    id: uuid.UUID
    role_id: uuid.UUID
    role_name: str
    is_active: bool
    granted_by_user_id: uuid.UUID | None
    created_at: datetime
    expires_at: datetime | None


class AdminUserMembershipItem(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    organisation_name: str
    org_type: str
    role: str
    is_active: bool
    created_at: datetime


class AdminUserSummary(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    is_active: bool
    is_verified: bool
    email_verified: bool
    is_demo: bool
    roles: list[str] = Field(default_factory=list)
    last_login_at: datetime | None
    suspended_at: datetime | None
    suspended_reason: str | None
    created_at: datetime


class AdminUserDetail(AdminUserSummary):
    email_verified_at: datetime | None
    suspended_by_user_id: uuid.UUID | None
    updated_at: datetime
    memberships: list[AdminUserMembershipItem] = Field(default_factory=list)
    role_assignments: list[AdminRoleAssignmentItem] = Field(default_factory=list)


class AdminOrganisationSummary(BaseModel):
    id: uuid.UUID
    name: str
    org_type: str
    registration_number: str | None
    contact_email: str | None
    is_active: bool
    is_demo: bool
    ngo_verification_status: str | None = None
    has_donor_profile: bool = False
    member_count: int = 0
    suspended_at: datetime | None
    suspended_reason: str | None
    created_at: datetime


class AdminOrganisationMemberItem(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    user_email: str
    user_full_name: str
    role: str
    is_active: bool
    created_at: datetime


class AdminOrganisationDetail(AdminOrganisationSummary):
    contact_phone: str | None
    website: str | None
    suspended_by_user_id: uuid.UUID | None
    updated_at: datetime
    memberships: list[AdminOrganisationMemberItem] = Field(default_factory=list)
    recent_audit_events: list[AuditEventResponse] = Field(default_factory=list)


class AdminOverviewResponse(BaseModel):
    total_users: int
    active_users: int
    suspended_users: int
    email_verified_users: int
    unverified_users: int
    total_organisations: int
    active_organisations: int
    suspended_organisations: int
    ngo_verification_summary: dict[str, int]
    recent_admin_activity: list[AuditEventResponse] = Field(default_factory=list)
    extra_notes: dict[str, Any] = Field(default_factory=dict)
