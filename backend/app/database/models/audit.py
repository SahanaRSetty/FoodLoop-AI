"""Shared status transition reference table and append-only audit events."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin
from app.database.models.constants import ACTOR_TYPES

if TYPE_CHECKING:
    from app.database.models.identity import User


def _in_sql(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


class StatusTransition(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Reference table of allowed status transitions for lifecycle-managed entities."""

    __tablename__ = "status_transitions"
    __table_args__ = (
        UniqueConstraint("entity_type", "from_status", "to_status", name="uq_status_trans_ent_from_to"),
        CheckConstraint(
            "entity_type IN ('donation', 'transport_assignment', 'distribution_verification')",
            name="entity_type_valid",
        ),
    )

    entity_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    from_status: Mapped[str] = mapped_column(String(32), nullable=False)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")


class AuditEvent(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Append-only platform audit log for key decisions, NGO verifications, and system events."""

    __tablename__ = "audit_events"
    __table_args__ = (
        CheckConstraint(f"actor_type IN ({_in_sql(ACTOR_TYPES)})", name="actor_type_valid"),
    )

    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    actor_type: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    before_state: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    after_state: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    actor_user: Mapped[User | None] = relationship()
