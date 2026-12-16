"""Food categories, donations, donation items, and donation status history models."""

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
from app.database.models.constants import ACTOR_TYPES, DONATION_STATUSES, STORAGE_REQUIREMENTS

if TYPE_CHECKING:
    from app.database.models.identity import User
    from app.database.models.organisations import Location, Organisation


def _in_sql(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


class FoodCategory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Reference taxonomy of surplus food categories."""

    __tablename__ = "food_categories"
    __table_args__ = (
        CheckConstraint(f"default_storage IN ({_in_sql(STORAGE_REQUIREMENTS)})", name="default_storage_valid"),
        CheckConstraint("default_shelf_life_hours > 0", name="shelf_life_positive"),
    )

    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    default_storage: Mapped[str] = mapped_column(String(32), nullable=False)
    default_shelf_life_hours: Mapped[int] = mapped_column(nullable=False)
    is_perishable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")


class Donation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Surplus food donation lifecycle record."""

    __tablename__ = "donations"
    __table_args__ = (
        CheckConstraint(f"status IN ({_in_sql(DONATION_STATUSES)})", name="status_valid"),
        CheckConstraint("total_estimated_weight_kg >= 0", name="weight_nonneg"),
        CheckConstraint("pickup_window_end > pickup_window_start", name="pickup_window_valid"),
    )

    donor_organisation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    pickup_location_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="draft",
        server_default="draft",
        index=True,
    )
    total_estimated_weight_kg: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default="0.00",
    )
    pickup_window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    pickup_window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false", index=True)
    extra_metadata: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    donor_organisation: Mapped[Organisation] = relationship(foreign_keys=[donor_organisation_id])
    created_by_user: Mapped[User] = relationship(foreign_keys=[created_by_user_id])
    pickup_location: Mapped[Location] = relationship(foreign_keys=[pickup_location_id])
    items: Mapped[list[DonationItem]] = relationship(
        back_populates="donation",
        cascade="all, delete-orphan",
    )
    status_history: Mapped[list[DonationStatusHistory]] = relationship(
        back_populates="donation",
        order_by="DonationStatusHistory.created_at",
    )


class DonationItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Individual food item within a donation."""

    __tablename__ = "donation_items"
    __table_args__ = (
        CheckConstraint(f"storage_requirement IN ({_in_sql(STORAGE_REQUIREMENTS)})", name="storage_req_valid"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("estimated_weight_kg >= 0", name="weight_nonneg"),
    )

    donation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("donations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    food_category_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("food_categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False, default="kg", server_default="kg")
    estimated_weight_kg: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    storage_requirement: Mapped[str] = mapped_column(String(32), nullable=False)
    prepared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    use_by_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    temperature_celsius: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    allergens: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    packaging_condition: Mapped[str | None] = mapped_column(String(100), nullable=True)

    donation: Mapped[Donation] = relationship(back_populates="items")
    food_category: Mapped[FoodCategory] = relationship()


class DonationStatusHistory(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Append-only trigger-managed status history for donations."""

    __tablename__ = "donation_status_history"
    __table_args__ = (
        CheckConstraint(f"to_status IN ({_in_sql(DONATION_STATUSES)})", name="to_status_valid"),
        CheckConstraint(f"actor_type IN ({_in_sql(ACTOR_TYPES)})", name="actor_type_valid"),
    )

    donation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("donations.id", ondelete="RESTRICT"),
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

    donation: Mapped[Donation] = relationship(back_populates="status_history")
    actor_user: Mapped[User | None] = relationship()
