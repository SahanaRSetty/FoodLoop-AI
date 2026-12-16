"""Delivery confirmations, distribution verifications, and verification status history."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.database.models.constants import ACTOR_TYPES, VERIFICATION_STATUSES

if TYPE_CHECKING:
    from app.database.models.donations import Donation
    from app.database.models.identity import User
    from app.database.models.logistics import TransportAssignment
    from app.database.models.organisations import NgoProfile


def _in_sql(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


class DeliveryConfirmation(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Receiving NGO / volunteer confirmation of physical delivery."""

    __tablename__ = "delivery_confirmations"
    __table_args__ = (
        CheckConstraint("received_weight_kg >= 0", name="received_weight_nonneg"),
    )

    donation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("donations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    assignment_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("transport_assignments.id", ondelete="RESTRICT", name="fk_deliv_conf_assignment_id"),
        nullable=True,
        index=True,
    )
    ngo_profile_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("ngo_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    confirmed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    received_weight_kg: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    condition_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_metadata: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    donation: Mapped[Donation] = relationship()
    assignment: Mapped[TransportAssignment | None] = relationship()
    ngo_profile: Mapped[NgoProfile] = relationship()
    confirmed_by: Mapped[User | None] = relationship()


class DistributionVerification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Human-gated verification of a completed food distribution."""

    __tablename__ = "distribution_verifications"
    __table_args__ = (
        CheckConstraint(f"status IN ({_in_sql(VERIFICATION_STATUSES)})", name="status_valid"),
        CheckConstraint("verified_weight_kg >= 0", name="verified_weight_nonneg"),
    )

    donation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("donations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    assignment_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("transport_assignments.id", ondelete="RESTRICT", name="fk_dist_verif_assignment_id"),
        nullable=True,
        index=True,
    )
    delivery_confirmation_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("delivery_confirmations.id", ondelete="RESTRICT", name="fk_dist_verif_deliv_conf_id"),
        nullable=True,
        index=True,
    )
    verified_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="pending",
        server_default="pending",
        index=True,
    )
    verified_weight_kg: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default="0.00",
    )
    discrepancy_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    counts_toward_verified_metrics: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
        index=True,
    )
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    donation: Mapped[Donation] = relationship()
    assignment: Mapped[TransportAssignment | None] = relationship()
    delivery_confirmation: Mapped[DeliveryConfirmation | None] = relationship()
    verified_by: Mapped[User | None] = relationship()
    status_history: Mapped[list[VerificationStatusHistory]] = relationship(
        back_populates="verification",
        order_by="VerificationStatusHistory.created_at",
    )


class VerificationStatusHistory(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Append-only trigger-managed status history for distribution verifications."""

    __tablename__ = "verification_status_history"
    __table_args__ = (
        CheckConstraint(f"to_status IN ({_in_sql(VERIFICATION_STATUSES)})", name="to_status_valid"),
        CheckConstraint(f"actor_type IN ({_in_sql(ACTOR_TYPES)})", name="actor_type_valid"),
    )

    verification_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("distribution_verifications.id", ondelete="RESTRICT", name="fk_verif_hist_verif_id"),
        nullable=False,
        index=True,
    )
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_type: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    verification: Mapped[DistributionVerification] = relationship(back_populates="status_history")
    actor_user: Mapped[User | None] = relationship()
