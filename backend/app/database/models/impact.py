"""Impact assumption sets, verified distributions, and estimated impact ORM models."""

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
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.database.models.donations import Donation
    from app.database.models.organisations import NgoProfile
    from app.database.models.verification import DistributionVerification


class ImpactAssumptionSet(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Versioned conversion factors used to compute estimated environmental/social impact."""

    __tablename__ = "impact_assumption_sets"
    __table_args__ = (
        CheckConstraint("kg_per_meal > 0", name="kg_per_meal_pos"),
        CheckConstraint("co2e_kg_per_kg_food >= 0", name="co2e_nonneg"),
        CheckConstraint("water_liters_per_kg_food >= 0", name="water_nonneg"),
    )

    version_code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_citation: Mapped[str | None] = mapped_column(Text, nullable=True)
    kg_per_meal: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    co2e_kg_per_kg_food: Mapped[Decimal] = mapped_column(Numeric(8, 3), nullable=False)
    water_liters_per_kg_food: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")


class VerifiedDistribution(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Immutable ledger of verified real-world food distributions (never simulated/demo)."""

    __tablename__ = "verified_distributions"
    __table_args__ = (
        CheckConstraint("verified_weight_kg > 0", name="weight_positive"),
        CheckConstraint("beneficiaries_reached >= 0", name="beneficiaries_nonneg"),
    )

    donation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("donations.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    verification_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("distribution_verifications.id", ondelete="RESTRICT", name="fk_verified_dist_verif_id"),
        nullable=False,
        unique=True,
    )
    ngo_profile_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("ngo_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    verified_weight_kg: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    beneficiaries_reached: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    distributed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    donation: Mapped[Donation] = relationship()
    verification: Mapped[DistributionVerification] = relationship()
    ngo_profile: Mapped[NgoProfile] = relationship()


class ImpactEstimate(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Estimated impact metrics, kept strictly separate from verified_distributions."""

    __tablename__ = "impact_estimates"
    __table_args__ = (
        CheckConstraint("estimated_meals >= 0", name="meals_nonneg"),
        CheckConstraint("estimated_co2e_kg >= 0", name="co2e_nonneg"),
        CheckConstraint("estimated_water_liters >= 0", name="water_nonneg"),
    )

    donation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("donations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    assumption_set_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("impact_assumption_sets.id", ondelete="RESTRICT", name="fk_impact_est_assumption_id"),
        nullable=False,
        index=True,
    )
    is_based_on_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false", index=True)
    estimated_meals: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    estimated_co2e_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    estimated_water_liters: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    calculation_details: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    donation: Mapped[Donation] = relationship()
    assumption_set: Mapped[ImpactAssumptionSet] = relationship()
