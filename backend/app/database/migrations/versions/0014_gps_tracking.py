"""gps_tracking

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-17 14:05:00.000000

Adds GPS device registration (`gps_devices`) and append-only GPS location history
(`gps_location_records`) with coordinate/source constraints and assignment/time indexes.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "gps_devices",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("device_identifier", sa.String(length=100), nullable=False),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.Column(
            "partner_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("transport_partners.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "vehicle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("vehicles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("credential_hash", sa.String(length=64), nullable=False),
        sa.Column("credential_prefix", sa.String(length=16), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("is_revoked", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_reason", sa.Text(), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("device_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("device_identifier", name="uq_gps_devices_identifier"),
    )
    op.create_index("ix_gps_devices_partner_id", "gps_devices", ["partner_id"], unique=False)
    op.create_index("ix_gps_devices_vehicle_id", "gps_devices", ["vehicle_id"], unique=False)

    op.create_table(
        "gps_location_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "device_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("gps_devices.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "assignment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("transport_assignments.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "vehicle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("vehicles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("speed_kmh", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("heading_deg", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("accuracy_m", sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column("provider_source", sa.String(length=32), nullable=False),
        sa.Column("validation_status", sa.String(length=32), nullable=False, server_default="accepted"),
        sa.Column("event_key", sa.String(length=160), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_key", name="uq_gps_location_records_event_key"),
        sa.CheckConstraint("latitude >= -90 AND latitude <= 90", name="ck_gps_loc_lat_range"),
        sa.CheckConstraint("longitude >= -180 AND longitude <= 180", name="ck_gps_loc_lon_range"),
        sa.CheckConstraint(
            "provider_source IN ('simulation', 'device', 'manual_test')",
            name="ck_gps_loc_provider_source_valid",
        ),
    )
    op.create_index("ix_gps_location_records_device_id", "gps_location_records", ["device_id"], unique=False)
    op.create_index("ix_gps_location_records_assignment_id", "gps_location_records", ["assignment_id"], unique=False)
    op.create_index("ix_gps_location_records_vehicle_id", "gps_location_records", ["vehicle_id"], unique=False)
    op.create_index("ix_gps_location_records_recorded_at", "gps_location_records", ["recorded_at"], unique=False)
    op.create_index(
        "ix_gps_loc_assignment_recorded",
        "gps_location_records",
        ["assignment_id", "recorded_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_gps_loc_assignment_recorded", table_name="gps_location_records")
    op.drop_index("ix_gps_location_records_recorded_at", table_name="gps_location_records")
    op.drop_index("ix_gps_location_records_vehicle_id", table_name="gps_location_records")
    op.drop_index("ix_gps_location_records_assignment_id", table_name="gps_location_records")
    op.drop_index("ix_gps_location_records_device_id", table_name="gps_location_records")
    op.drop_table("gps_location_records")

    op.drop_index("ix_gps_devices_vehicle_id", table_name="gps_devices")
    op.drop_index("ix_gps_devices_partner_id", table_name="gps_devices")
    op.drop_table("gps_devices")
