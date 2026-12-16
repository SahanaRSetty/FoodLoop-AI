"""operational_exceptions

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-16 16:30:00.000000

Adds `operational_exceptions` table for Phase 11 logistics, routing, tracking,
and distribution verification exception management.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "operational_exceptions",
        sa.Column("donation_id", sa.UUID(), nullable=True),
        sa.Column("assignment_id", sa.UUID(), nullable=True),
        sa.Column("exception_type", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("detected_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("current_status", sa.String(length=24), nullable=False),
        sa.Column("responsible_actor", sa.String(length=100), nullable=False),
        sa.Column("recommended_action", sa.Text(), nullable=False),
        sa.Column("resolution_notes", sa.Text(), nullable=True),
        sa.Column("resolved_by_user_id", sa.UUID(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("severity IN ('low', 'medium', 'high', 'critical')", name=op.f("ck_operational_exceptions_severity_valid")),
        sa.CheckConstraint("current_status IN ('open', 'acknowledged', 'resolved', 'escalated')", name=op.f("ck_operational_exceptions_status_valid")),
        sa.ForeignKeyConstraint(["assignment_id"], ["transport_assignments.id"], name="fk_op_exc_assignment_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["donation_id"], ["donations.id"], name=op.f("fk_operational_exceptions_donation_id_donations"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["resolved_by_user_id"], ["users.id"], name=op.f("fk_operational_exceptions_resolved_by_user_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_operational_exceptions")),
    )
    op.create_index(op.f("ix_operational_exceptions_assignment_id"), "operational_exceptions", ["assignment_id"], unique=False)
    op.create_index(op.f("ix_operational_exceptions_current_status"), "operational_exceptions", ["current_status"], unique=False)
    op.create_index(op.f("ix_operational_exceptions_donation_id"), "operational_exceptions", ["donation_id"], unique=False)
    op.create_index(op.f("ix_operational_exceptions_exception_type"), "operational_exceptions", ["exception_type"], unique=False)
    op.create_index(op.f("ix_operational_exceptions_severity"), "operational_exceptions", ["severity"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_operational_exceptions_severity"), table_name="operational_exceptions")
    op.drop_index(op.f("ix_operational_exceptions_exception_type"), table_name="operational_exceptions")
    op.drop_index(op.f("ix_operational_exceptions_donation_id"), table_name="operational_exceptions")
    op.drop_index(op.f("ix_operational_exceptions_current_status"), table_name="operational_exceptions")
    op.drop_index(op.f("ix_operational_exceptions_assignment_id"), table_name="operational_exceptions")
    op.drop_table("operational_exceptions")
