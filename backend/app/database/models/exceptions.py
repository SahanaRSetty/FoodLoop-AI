"""Operational exceptions ORM model for Phase 11 logistics and verification."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.database.models.donations import Donation
    from app.database.models.identity import User
    from app.database.models.logistics import TransportAssignment


class OperationalException(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Tracked operational exception for logistics, routing, tracking, or verification."""

    __tablename__ = "operational_exceptions"
    __table_args__ = (
        CheckConstraint("severity IN ('low', 'medium', 'high', 'critical')", name="severity_valid"),
        CheckConstraint(
            "current_status IN ('open', 'acknowledged', 'resolved', 'escalated')",
            name="status_valid",
        ),
    )

    donation_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("donations.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    assignment_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("transport_assignments.id", ondelete="RESTRICT", name="fk_op_exc_assignment_id"),
        nullable=True,
        index=True,
    )
    exception_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="medium", index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    current_status: Mapped[str] = mapped_column(String(24), nullable=False, default="open", index=True)
    responsible_actor: Mapped[str] = mapped_column(String(100), nullable=False, default="operations_team")
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    resolution_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    donation: Mapped[Donation | None] = relationship()
    assignment: Mapped[TransportAssignment | None] = relationship()
    resolved_by: Mapped[User | None] = relationship()
