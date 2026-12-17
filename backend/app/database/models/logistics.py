"""Logistics, transport partners, vehicles, pickup plans, assignments, and simulation records."""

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
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.database.models.constants import (
    ACTOR_TYPES,
    ASSIGNMENT_STATUSES,
    BOOKING_STATUSES,
    EXECUTION_MODES,
    PICKUP_PLAN_STATUSES,
    VEHICLE_TYPES,
)

if TYPE_CHECKING:
    from app.database.models.donations import Donation
    from app.database.models.identity import User
    from app.database.models.organisations import Location, NgoProfile, Organisation


def _in_sql(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


class TransportPartner(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Transport partner or volunteer fleet (demo partners are strictly separated from live)."""

    __tablename__ = "transport_partners"

    organisation_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    partner_type: Mapped[str] = mapped_column(String(32), nullable=False, default="volunteer", server_default="volunteer")
    contact_phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false", index=True)

    organisation: Mapped[Organisation | None] = relationship()
    vehicles: Mapped[list[Vehicle]] = relationship(back_populates="partner", cascade="all, delete-orphan")


class Vehicle(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Vehicle operated by a transport partner."""

    __tablename__ = "vehicles"
    __table_args__ = (
        CheckConstraint(f"vehicle_type IN ({_in_sql(VEHICLE_TYPES)})", name="vehicle_type_valid"),
        CheckConstraint("max_payload_kg > 0", name="payload_positive"),
    )

    partner_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("transport_partners.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    vehicle_type: Mapped[str] = mapped_column(String(32), nullable=False)
    registration_plate: Mapped[str | None] = mapped_column(String(32), nullable=True)
    max_payload_kg: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    is_refrigerated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    partner: Mapped[TransportPartner] = relationship(back_populates="vehicles")


class PickupPlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Optimized route and timing plan for picking up and delivering a donation."""

    __tablename__ = "pickup_plans"
    __table_args__ = (
        CheckConstraint(f"status IN ({_in_sql(PICKUP_PLAN_STATUSES)})", name="status_valid"),
        CheckConstraint("scheduled_dropoff_at >= scheduled_pickup_at", name="dropoff_after_pickup"),
    )

    donation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("donations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    ngo_profile_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("ngo_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    pickup_location_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    dropoff_location_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft", server_default="draft")
    scheduled_pickup_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    scheduled_dropoff_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    estimated_distance_km: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    estimated_duration_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    route_metadata: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    donation: Mapped[Donation] = relationship()
    ngo_profile: Mapped[NgoProfile] = relationship()
    pickup_location: Mapped[Location] = relationship(foreign_keys=[pickup_location_id])
    dropoff_location: Mapped[Location] = relationship(foreign_keys=[dropoff_location_id])


class TransportAssignment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Transport assignment with immutable execution_mode ('simulation' vs 'live')."""

    __tablename__ = "transport_assignments"
    __table_args__ = (
        CheckConstraint(f"execution_mode IN ({_in_sql(EXECUTION_MODES)})", name="execution_mode_valid"),
        CheckConstraint(f"status IN ({_in_sql(ASSIGNMENT_STATUSES)})", name="status_valid"),
    )

    donation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("donations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    pickup_plan_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("pickup_plans.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    partner_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("transport_partners.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("vehicles.id", ondelete="SET NULL"),
        nullable=True,
    )
    driver_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    execution_mode: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="offered",
        server_default="offered",
        index=True,
    )
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    picked_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    donation: Mapped[Donation] = relationship()
    pickup_plan: Mapped[PickupPlan | None] = relationship()
    partner: Mapped[TransportPartner] = relationship()
    vehicle: Mapped[Vehicle | None] = relationship()
    driver: Mapped[User | None] = relationship()
    status_history: Mapped[list[AssignmentStatusHistory]] = relationship(
        back_populates="assignment",
        order_by="AssignmentStatusHistory.created_at",
    )
    simulation_records: Mapped[list[TransportSimulationRecord]] = relationship(
        back_populates="assignment",
        cascade="all, delete-orphan",
    )


class AssignmentStatusHistory(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Append-only trigger-managed status history for transport assignments."""

    __tablename__ = "assignment_status_history"
    __table_args__ = (
        CheckConstraint(f"to_status IN ({_in_sql(ASSIGNMENT_STATUSES)})", name="to_status_valid"),
        CheckConstraint(f"actor_type IN ({_in_sql(ACTOR_TYPES)})", name="actor_type_valid"),
    )

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("transport_assignments.id", ondelete="RESTRICT", name="fk_assign_hist_assignment_id"),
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

    assignment: Mapped[TransportAssignment] = relationship(back_populates="status_history")
    actor_user: Mapped[User | None] = relationship()


class TransportSimulationRecord(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Simulation telemetry/event log — restricted to execution_mode='simulation' assignments."""

    __tablename__ = "transport_simulation_records"
    __table_args__ = (
        CheckConstraint("simulation_label = 'SIMULATION'", name="sim_label_required"),
    )

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("transport_assignments.id", ondelete="CASCADE", name="fk_sim_records_assignment_id"),
        nullable=False,
        index=True,
    )
    simulation_label: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="SIMULATION",
        server_default="SIMULATION",
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    simulated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    assignment: Mapped[TransportAssignment] = relationship(back_populates="simulation_records")


class GpsDevice(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Registered GPS tracking device associated with a transport partner and vehicle."""

    __tablename__ = "gps_devices"

    device_identifier: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    partner_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("transport_partners.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("vehicles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    credential_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    credential_prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    is_revoked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    device_metadata: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    partner: Mapped[TransportPartner] = relationship()
    vehicle: Mapped[Vehicle] = relationship()


class GpsLocationRecord(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Append-only GPS location history for transport assignments and vehicles."""

    __tablename__ = "gps_location_records"
    __table_args__ = (
        CheckConstraint("latitude >= -90 AND latitude <= 90", name="lat_range"),
        CheckConstraint("longitude >= -180 AND longitude <= 180", name="lon_range"),
        CheckConstraint(
            "provider_source IN ('simulation', 'device', 'manual_test')",
            name="provider_source_valid",
        ),
        Index("ix_gps_loc_assignment_recorded", "assignment_id", "recorded_at"),
    )

    device_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("gps_devices.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    assignment_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("transport_assignments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("vehicles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    speed_kmh: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    heading_deg: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    accuracy_m: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    provider_source: Mapped[str] = mapped_column(String(32), nullable=False)
    validation_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="accepted", server_default="accepted"
    )
    event_key: Mapped[str | None] = mapped_column(String(160), nullable=True, unique=True)

    device: Mapped[GpsDevice | None] = relationship()
    assignment: Mapped[TransportAssignment] = relationship()
    vehicle: Mapped[Vehicle | None] = relationship()


class TransportBooking(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Sandbox/simulated transport booking tied to a transport assignment."""

    __tablename__ = "transport_bookings"
    __table_args__ = (
        CheckConstraint(f"provider_mode IN ({_in_sql(EXECUTION_MODES)})", name="provider_mode_valid"),
        CheckConstraint(f"status IN ({_in_sql(BOOKING_STATUSES)})", name="status_valid"),
        Index("ix_transport_bookings_assignment_status", "assignment_id", "status"),
    )

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("transport_assignments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    partner_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("transport_partners.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("vehicles.id", ondelete="SET NULL"),
        nullable=True,
    )
    provider_id: Mapped[str] = mapped_column(
        String(64), nullable=False, default="simulation_sandbox", server_default="simulation_sandbox"
    )
    provider_mode: Mapped[str] = mapped_column(
        String(16), nullable=False, default="simulation", server_default="simulation"
    )
    internal_reference: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    provider_booking_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="draft", server_default="draft", index=True
    )
    simulation_label: Mapped[str] = mapped_column(
        String(16), nullable=False, default="SIMULATION", server_default="SIMULATION"
    )
    pickup_location_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("locations.id", ondelete="SET NULL"),
        nullable=True,
    )
    delivery_location_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("locations.id", ondelete="SET NULL"),
        nullable=True,
    )
    scheduled_pickup_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    estimated_delivery_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    actual_pickup_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    actual_completion_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(160), nullable=True, unique=True)
    request_metadata: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    response_metadata: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    assignment: Mapped[TransportAssignment] = relationship()
    partner: Mapped[TransportPartner] = relationship()
    vehicle: Mapped[Vehicle | None] = relationship()
    status_history: Mapped[list[TransportBookingStatusHistory]] = relationship(
        back_populates="booking",
        order_by="TransportBookingStatusHistory.created_at",
        cascade="all, delete-orphan",
    )


class TransportBookingStatusHistory(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Append-only status transition history for transport bookings."""

    __tablename__ = "transport_booking_status_history"
    __table_args__ = (
        CheckConstraint(f"to_status IN ({_in_sql(BOOKING_STATUSES)})", name="to_status_valid"),
        CheckConstraint(f"actor_type IN ({_in_sql(ACTOR_TYPES)})", name="actor_type_valid"),
    )

    booking_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("transport_bookings.id", ondelete="CASCADE", name="fk_booking_hist_booking_id"),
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
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    simulation_label: Mapped[str] = mapped_column(
        String(16), nullable=False, default="SIMULATION", server_default="SIMULATION"
    )

    booking: Mapped[TransportBooking] = relationship(back_populates="status_history")
