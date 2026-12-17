"""Identity and access control ORM models."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.database.models.organisations import OrganisationMembership


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Platform user account."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("length(trim(email)) > 0", name="email_nonempty"),
        CheckConstraint("length(trim(full_name)) > 0", name="full_name_nonempty"),
    )

    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    email_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    suspended_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    suspended_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    platform_roles: Mapped[list[UserPlatformRole]] = relationship(
        back_populates="user",
        foreign_keys="UserPlatformRole.user_id",
        cascade="all, delete-orphan",
    )
    organisation_memberships: Mapped[list[OrganisationMembership]] = relationship(
        back_populates="user",
        foreign_keys="OrganisationMembership.user_id",
    )
    email_verification_tokens: Mapped[list[EmailVerificationToken]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )


class Role(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Platform role definition (e.g., admin, human_reviewer, operator)."""

    __tablename__ = "roles"
    __table_args__ = (
        CheckConstraint("length(trim(name)) > 0", name="name_nonempty"),
    )

    name: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    permissions: Mapped[list[RolePermission]] = relationship(
        back_populates="role",
        cascade="all, delete-orphan",
    )
    user_assignments: Mapped[list[UserPlatformRole]] = relationship(
        back_populates="role",
        cascade="all, delete-orphan",
    )


class RolePermission(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Fine-grained permission key attached to a platform role."""

    __tablename__ = "role_permissions"
    __table_args__ = (
        UniqueConstraint("role_id", "permission_key", name="uq_role_permissions_role_key"),
        CheckConstraint("length(trim(permission_key)) > 0", name="permission_key_nonempty"),
    )

    role_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("roles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    permission_key: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    role: Mapped[Role] = relationship(back_populates="permissions")


class UserPlatformRole(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Assignment of a platform role to a user (e.g., human_reviewer)."""

    __tablename__ = "user_platform_roles"
    __table_args__ = (
        UniqueConstraint("user_id", "role_id", name="uq_user_platform_roles_user_role"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("roles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    granted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship(back_populates="platform_roles", foreign_keys=[user_id])
    role: Mapped[Role] = relationship(back_populates="user_assignments")
    granted_by: Mapped[User | None] = relationship(foreign_keys=[granted_by_user_id])


class EmailVerificationToken(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Single-use hashed token for verifying a user's email address."""

    __tablename__ = "email_verification_tokens"
    __table_args__ = (
        CheckConstraint("length(trim(token_hash)) = 64", name="token_hash_sha256_len"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship(back_populates="email_verification_tokens")
