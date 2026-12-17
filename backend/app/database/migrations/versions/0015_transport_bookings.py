"""transport_bookings

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-17 14:35:00.000000

Adds `transport_bookings` and `transport_booking_status_history` tables with
active-assignment uniqueness protection and status constraints.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.database.models.constants import ACTOR_TYPES, BOOKING_STATUSES, EXECUTION_MODES

revision: str = "0015"
down_revision: str | Sequence[str] | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _in_sql(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def upgrade() -> None:
    op.create_table(
        "transport_bookings",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "assignment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("transport_assignments.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "partner_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("transport_partners.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "vehicle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("vehicles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("provider_id", sa.String(length=64), nullable=False, server_default="simulation_sandbox"),
        sa.Column("provider_mode", sa.String(length=16), nullable=False, server_default="simulation"),
        sa.Column("internal_reference", sa.String(length=64), nullable=False),
        sa.Column("provider_booking_reference", sa.String(length=100), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="draft"),
        sa.Column("simulation_label", sa.String(length=16), nullable=False, server_default="SIMULATION"),
        sa.Column(
            "pickup_location_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("locations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "delivery_location_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("locations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("scheduled_pickup_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("estimated_delivery_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("actual_pickup_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("actual_completion_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancellation_reason", sa.Text(), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=160), nullable=True),
        sa.Column("request_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("response_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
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
        sa.UniqueConstraint("internal_reference", name="uq_transport_bookings_internal_ref"),
        sa.UniqueConstraint("idempotency_key", name="uq_transport_bookings_idempotency_key"),
        sa.CheckConstraint(
            f"provider_mode IN ({_in_sql(EXECUTION_MODES)})", name="ck_transport_bookings_provider_mode_valid"
        ),
        sa.CheckConstraint(
            f"status IN ({_in_sql(BOOKING_STATUSES)})", name="ck_transport_bookings_status_valid"
        ),
    )
    op.create_index("ix_transport_bookings_assignment_id", "transport_bookings", ["assignment_id"], unique=False)
    op.create_index("ix_transport_bookings_partner_id", "transport_bookings", ["partner_id"], unique=False)
    op.create_index("ix_transport_bookings_status", "transport_bookings", ["status"], unique=False)
    op.create_index(
        "ix_transport_bookings_assignment_status",
        "transport_bookings",
        ["assignment_id", "status"],
        unique=False,
    )
    op.execute(
        """
        CREATE UNIQUE INDEX uq_transport_bookings_active_assignment
        ON transport_bookings (assignment_id)
        WHERE status NOT IN ('cancelled', 'failed', 'completed');
        """
    )

    op.create_table(
        "transport_booking_status_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "booking_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("transport_bookings.id", ondelete="CASCADE", name="fk_booking_hist_booking_id"),
            nullable=False,
        ),
        sa.Column("from_status", sa.String(length=32), nullable=True),
        sa.Column("to_status", sa.String(length=32), nullable=False),
        sa.Column("actor_type", sa.String(length=32), nullable=False),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("simulation_label", sa.String(length=16), nullable=False, server_default="SIMULATION"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            f"to_status IN ({_in_sql(BOOKING_STATUSES)})",
            name="ck_booking_hist_to_status_valid",
        ),
        sa.CheckConstraint(
            f"actor_type IN ({_in_sql(ACTOR_TYPES)})",
            name="ck_booking_hist_actor_type_valid",
        ),
    )
    op.create_index(
        "ix_transport_booking_status_history_booking_id",
        "transport_booking_status_history",
        ["booking_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_transport_booking_status_history_booking_id",
        table_name="transport_booking_status_history",
    )
    op.drop_table("transport_booking_status_history")

    op.execute("DROP INDEX IF EXISTS uq_transport_bookings_active_assignment;")
    op.drop_index("ix_transport_bookings_assignment_status", table_name="transport_bookings")
    op.drop_index("ix_transport_bookings_status", table_name="transport_bookings")
    op.drop_index("ix_transport_bookings_partner_id", table_name="transport_bookings")
    op.drop_index("ix_transport_bookings_assignment_id", table_name="transport_bookings")
    op.drop_table("transport_bookings")
