"""attachments

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-17 12:30:00.000000

Creates `attachments` metadata table for private binary attachment storage (Phase 18).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "attachments",
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_key", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("file_extension", sa.String(length=16), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256_checksum", sa.String(length=64), nullable=False),
        sa.Column("uploader_user_id", sa.UUID(), nullable=True),
        sa.Column("organisation_id", sa.UUID(), nullable=True),
        sa.Column("related_entity_type", sa.String(length=48), nullable=False),
        sa.Column("related_entity_id", sa.UUID(), nullable=False),
        sa.Column("category", sa.String(length=48), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("file_size_bytes > 0", name=op.f("ck_attachments_file_size_pos")),
        sa.CheckConstraint("length(trim(sha256_checksum)) = 64", name=op.f("ck_attachments_checksum_sha256_len")),
        sa.CheckConstraint(
            "category IN ('safety_document', 'pickup_photo', 'delivery_photo', 'supporting_document')",
            name=op.f("ck_attachments_category_valid"),
        ),
        sa.CheckConstraint(
            "related_entity_type IN ('safety_evidence', 'delivery_confirmation', 'donation')",
            name=op.f("ck_attachments_entity_type_valid"),
        ),
        sa.ForeignKeyConstraint(["uploader_user_id"], ["users.id"], name=op.f("fk_attachments_uploader_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organisation_id"], ["organisations.id"], name=op.f("fk_attachments_organisation_id_organisations"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attachments")),
    )
    op.create_index(op.f("ix_attachments_storage_key"), "attachments", ["storage_key"], unique=True)
    op.create_index(op.f("ix_attachments_sha256_checksum"), "attachments", ["sha256_checksum"], unique=False)
    op.create_index(op.f("ix_attachments_uploader_user_id"), "attachments", ["uploader_user_id"], unique=False)
    op.create_index(op.f("ix_attachments_organisation_id"), "attachments", ["organisation_id"], unique=False)
    op.create_index(op.f("ix_attachments_related_entity_type"), "attachments", ["related_entity_type"], unique=False)
    op.create_index(op.f("ix_attachments_related_entity_id"), "attachments", ["related_entity_id"], unique=False)
    op.create_index(op.f("ix_attachments_category"), "attachments", ["category"], unique=False)
    op.create_index(op.f("ix_attachments_deleted_at"), "attachments", ["deleted_at"], unique=False)
    op.create_index("ix_attachments_entity_deleted", "attachments", ["related_entity_type", "related_entity_id", "deleted_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_attachments_entity_deleted", table_name="attachments")
    op.drop_index(op.f("ix_attachments_deleted_at"), table_name="attachments")
    op.drop_index(op.f("ix_attachments_category"), table_name="attachments")
    op.drop_index(op.f("ix_attachments_related_entity_id"), table_name="attachments")
    op.drop_index(op.f("ix_attachments_related_entity_type"), table_name="attachments")
    op.drop_index(op.f("ix_attachments_organisation_id"), table_name="attachments")
    op.drop_index(op.f("ix_attachments_uploader_user_id"), table_name="attachments")
    op.drop_index(op.f("ix_attachments_sha256_checksum"), table_name="attachments")
    op.drop_index(op.f("ix_attachments_storage_key"), table_name="attachments")
    op.drop_table("attachments")
