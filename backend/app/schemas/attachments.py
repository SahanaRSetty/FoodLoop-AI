"""Pydantic response schemas for private binary attachment metadata."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from app.schemas.common import ORMModel

AttachmentCategory = Literal[
    "safety_document",
    "pickup_photo",
    "delivery_photo",
    "supporting_document",
]

AttachmentEntityType = Literal[
    "safety_evidence",
    "delivery_confirmation",
    "donation",
]


class AttachmentResponse(ORMModel):
    """Safe attachment metadata (never exposes physical storage paths or storage keys)."""

    id: uuid.UUID
    original_filename: str
    mime_type: str
    file_extension: str
    file_size_bytes: int
    sha256_checksum: str
    uploader_user_id: uuid.UUID | None
    organisation_id: uuid.UUID | None
    related_entity_type: AttachmentEntityType
    related_entity_id: uuid.UUID
    category: AttachmentCategory
    created_at: datetime
