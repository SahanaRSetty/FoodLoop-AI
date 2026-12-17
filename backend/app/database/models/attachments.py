"""Binary attachment metadata ORM model (files stored in private filesystem storage)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.database.models.identity import User
    from app.database.models.organisations import Organisation

ATTACHMENT_CATEGORIES: tuple[str, ...] = (
    "safety_document",
    "pickup_photo",
    "delivery_photo",
    "supporting_document",
)

ATTACHMENT_ENTITY_TYPES: tuple[str, ...] = (
    "safety_evidence",
    "delivery_confirmation",
    "donation",
)

_CATEGORIES_SQL = ", ".join(f"'{c}'" for c in ATTACHMENT_CATEGORIES)
_ENTITY_TYPES_SQL = ", ".join(f"'{e}'" for e in ATTACHMENT_ENTITY_TYPES)


class Attachment(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Metadata for a privately stored binary attachment (never stores binary blobs in DB)."""

    __tablename__ = "attachments"
    __table_args__ = (
        Index("ix_attachments_entity_deleted", "related_entity_type", "related_entity_id", "deleted_at"),
        CheckConstraint("file_size_bytes > 0", name="file_size_pos"),
        CheckConstraint("length(trim(sha256_checksum)) = 64", name="checksum_sha256_len"),
        CheckConstraint(f"category IN ({_CATEGORIES_SQL})", name="category_valid"),
        CheckConstraint(f"related_entity_type IN ({_ENTITY_TYPES_SQL})", name="entity_type_valid"),
    )

    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_extension: Mapped[str] = mapped_column(String(16), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    uploader_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    organisation_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    related_entity_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    related_entity_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)

    uploader: Mapped[User | None] = relationship()
    organisation: Mapped[Organisation | None] = relationship()
