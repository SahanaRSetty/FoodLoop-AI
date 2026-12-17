"""Organisations, locations, donor profiles, and NGO profiles/verification models."""

from __future__ import annotations

import uuid
from datetime import datetime, time
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.database.models.constants import (
    NGO_VERIFICATION_STATUSES,
    ORGANISATION_TYPES,
    ORG_MEMBERSHIP_ROLES,
    STORAGE_REQUIREMENTS,
)

if TYPE_CHECKING:
    from app.database.models.donations import FoodCategory
    from app.database.models.identity import User


def _in_sql(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


class Organisation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Registered organisation (donor, NGO, transport partner, regulator, internal)."""

    __tablename__ = "organisations"
    __table_args__ = (
        CheckConstraint(f"org_type IN ({_in_sql(ORGANISATION_TYPES)})", name="org_type_valid"),
        CheckConstraint("length(trim(name)) > 0", name="name_nonempty"),
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    org_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    registration_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    website: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    suspended_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    suspended_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    memberships: Mapped[list[OrganisationMembership]] = relationship(
        back_populates="organisation",
        cascade="all, delete-orphan",
    )
    locations: Mapped[list[Location]] = relationship(
        back_populates="organisation",
        cascade="all, delete-orphan",
    )
    donor_profile: Mapped[DonorProfile | None] = relationship(
        back_populates="organisation",
        uselist=False,
        cascade="all, delete-orphan",
    )
    ngo_profile: Mapped[NgoProfile | None] = relationship(
        back_populates="organisation",
        uselist=False,
        cascade="all, delete-orphan",
    )


class OrganisationMembership(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Membership linking a user to an organisation."""

    __tablename__ = "organisation_memberships"
    __table_args__ = (
        UniqueConstraint("organisation_id", "user_id", name="uq_org_memberships_org_user"),
        CheckConstraint(f"role IN ({_in_sql(ORG_MEMBERSHIP_ROLES)})", name="role_valid"),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="staff", server_default="staff")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    organisation: Mapped[Organisation] = relationship(back_populates="memberships")
    user: Mapped[User] = relationship(back_populates="organisation_memberships")


class Location(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Physical pickup, drop-off, or operating address."""

    __tablename__ = "locations"
    __table_args__ = (
        CheckConstraint("latitude >= -90 AND latitude <= 90", name="latitude_range"),
        CheckConstraint("longitude >= -180 AND longitude <= 180", name="longitude_range"),
    )

    organisation_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    address_line_1: Mapped[str] = mapped_column(String(255), nullable=False)
    address_line_2: Mapped[str | None] = mapped_column(String(255), nullable=True)
    city: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    region: Mapped[str | None] = mapped_column(String(100), nullable=True)
    postal_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False, default="US", server_default="US")
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    access_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")

    organisation: Mapped[Organisation | None] = relationship(back_populates="locations")


class DonorProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Extended profile for food donor organisations."""

    __tablename__ = "donor_profiles"

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    donor_category: Mapped[str] = mapped_column(String(64), nullable=False)
    food_license_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    default_pickup_location_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("locations.id", ondelete="SET NULL"),
        nullable=True,
    )
    typical_surplus_kg_per_week: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    operating_hours: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    organisation: Mapped[Organisation] = relationship(back_populates="donor_profile")
    default_pickup_location: Mapped[Location | None] = relationship()


class NgoProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Extended profile for NGO / food bank organisations."""

    __tablename__ = "ngo_profiles"
    __table_args__ = (
        CheckConstraint("beneficiaries_served_daily >= 0", name="beneficiaries_nonneg"),
    )

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    ngo_type: Mapped[str] = mapped_column(String(64), nullable=False)
    primary_location_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("locations.id", ondelete="SET NULL"),
        nullable=True,
    )
    beneficiaries_served_daily: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    has_cold_storage: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    has_freezer_storage: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    accepts_prepared_food: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")

    organisation: Mapped[Organisation] = relationship(back_populates="ngo_profile")
    primary_location: Mapped[Location | None] = relationship()
    verifications: Mapped[list[NgoVerification]] = relationship(
        back_populates="ngo_profile",
        cascade="all, delete-orphan",
    )
    service_areas: Mapped[list[NgoServiceArea]] = relationship(
        back_populates="ngo_profile",
        cascade="all, delete-orphan",
    )
    accepted_categories: Mapped[list[NgoAcceptedCategory]] = relationship(
        back_populates="ngo_profile",
        cascade="all, delete-orphan",
    )
    capacities: Mapped[list[NgoCapacity]] = relationship(
        back_populates="ngo_profile",
        cascade="all, delete-orphan",
    )
    availabilities: Mapped[list[NgoAvailability]] = relationship(
        back_populates="ngo_profile",
        cascade="all, delete-orphan",
    )


class NgoVerification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """NGO verification lifecycle record (status updates are audited in audit_events)."""

    __tablename__ = "ngo_verifications"
    __table_args__ = (
        CheckConstraint(f"status IN ({_in_sql(NGO_VERIFICATION_STATUSES)})", name="status_valid"),
    )

    ngo_profile_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("ngo_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", server_default="pending", index=True)
    submitted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    document_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    ngo_profile: Mapped[NgoProfile] = relationship(back_populates="verifications")
    submitted_by: Mapped[User | None] = relationship(foreign_keys=[submitted_by_user_id])
    reviewed_by: Mapped[User | None] = relationship(foreign_keys=[reviewed_by_user_id])


class NgoServiceArea(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Geographic service radius or city/region coverage for an NGO."""

    __tablename__ = "ngo_service_areas"
    __table_args__ = (
        CheckConstraint("max_radius_km > 0", name="radius_positive"),
    )

    ngo_profile_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("ngo_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    region: Mapped[str | None] = mapped_column(String(100), nullable=True)
    center_latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    center_longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    max_radius_km: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    ngo_profile: Mapped[NgoProfile] = relationship(back_populates="service_areas")


class NgoAcceptedCategory(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Food categories an NGO is willing and equipped to accept."""

    __tablename__ = "ngo_accepted_categories"
    __table_args__ = (
        UniqueConstraint("ngo_profile_id", "food_category_id", name="uq_ngo_accepted_cat_profile_cat"),
    )

    ngo_profile_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("ngo_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    food_category_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("food_categories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    ngo_profile: Mapped[NgoProfile] = relationship(back_populates="accepted_categories")
    food_category: Mapped[FoodCategory] = relationship()


class NgoCapacity(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Storage and intake capacity for an NGO by storage requirement."""

    __tablename__ = "ngo_capacity"
    __table_args__ = (
        UniqueConstraint("ngo_profile_id", "storage_type", "effective_date", name="uq_ngo_capacity_profile_type_date"),
        CheckConstraint(f"storage_type IN ({_in_sql(STORAGE_REQUIREMENTS)})", name="storage_type_valid"),
        CheckConstraint("max_capacity_kg > 0", name="max_capacity_positive"),
        CheckConstraint("available_capacity_kg >= 0", name="avail_capacity_nonneg"),
        CheckConstraint("available_capacity_kg <= max_capacity_kg", name="avail_lte_max"),
    )

    ngo_profile_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("ngo_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    storage_type: Mapped[str] = mapped_column(String(32), nullable=False)
    effective_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    max_capacity_kg: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    available_capacity_kg: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)

    ngo_profile: Mapped[NgoProfile] = relationship(back_populates="capacities")


class NgoAvailability(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Receiving time windows for an NGO."""

    __tablename__ = "ngo_availability"
    __table_args__ = (
        CheckConstraint("day_of_week >= 0 AND day_of_week <= 6", name="day_of_week_range"),
        CheckConstraint("window_end > window_start", name="window_end_after_start"),
    )

    ngo_profile_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("ngo_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    day_of_week: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    window_start: Mapped[time] = mapped_column(Time, nullable=False)
    window_end: Mapped[time] = mapped_column(Time, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    ngo_profile: Mapped[NgoProfile] = relationship(back_populates="availabilities")
