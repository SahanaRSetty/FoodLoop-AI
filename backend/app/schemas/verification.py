"""Schemas for delivery confirmations, distribution verifications, and verified distributions."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.database.models.constants import VERIFICATION_STATUSES
from app.schemas.common import ORMModel


class DeliveryConfirmationCreate(BaseModel):
    donation_id: uuid.UUID
    assignment_id: uuid.UUID | None = None
    ngo_profile_id: uuid.UUID
    confirmation_type: Literal["pickup", "delivery"] = "delivery"
    received_weight_kg: Decimal = Field(ge=0)
    recipient_representative: str | None = Field(default=None, max_length=200)
    evidence_description: str | None = None
    attachment_references: list[str] = Field(default_factory=list)
    condition_notes: str | None = None
    evidence_metadata: dict | None = None
    confirmed_at: datetime

    @field_validator("attachment_references")
    @classmethod
    def _validate_attachments(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for entry in value:
            ref = entry.strip()
            if ".." in ref.replace("\\", "/").split("/"):
                raise ValueError("attachment_references must not contain '..' traversal segments")
            if ref:
                cleaned.append(ref)
        return cleaned


class DeliveryConfirmationResponse(ORMModel):
    id: uuid.UUID
    donation_id: uuid.UUID
    assignment_id: uuid.UUID | None
    ngo_profile_id: uuid.UUID
    confirmed_by_user_id: uuid.UUID | None
    received_weight_kg: Decimal
    condition_notes: str | None
    evidence_metadata: dict | None
    confirmed_at: datetime
    created_at: datetime


class DistributionVerificationCreate(BaseModel):
    donation_id: uuid.UUID
    assignment_id: uuid.UUID | None = None
    delivery_confirmation_id: uuid.UUID | None = None
    verified_weight_kg: Decimal = Field(ge=0, default=Decimal("0.00"))
    verification_notes: str | None = None


class DistributionVerificationReview(BaseModel):
    status: str
    verified_weight_kg: Decimal = Field(ge=0)
    beneficiaries_reached: int = Field(default=0, ge=0)
    ngo_profile_id: uuid.UUID | None = None
    verification_notes: str | None = None

    @field_validator("status")
    @classmethod
    def _validate_status(cls, value: str) -> str:
        if value not in VERIFICATION_STATUSES or value == "pending":
            raise ValueError("Review status must be one of under_review, verified, disputed, rejected")
        return value


class DistributionVerificationResponse(ORMModel):
    id: uuid.UUID
    donation_id: uuid.UUID
    assignment_id: uuid.UUID | None
    delivery_confirmation_id: uuid.UUID | None
    verified_by_user_id: uuid.UUID | None
    status: str
    verified_weight_kg: Decimal
    discrepancy_pct: Decimal | None
    counts_toward_verified_metrics: bool
    verification_notes: str | None
    verified_at: datetime | None
    created_at: datetime
    updated_at: datetime


class VerificationStatusHistoryResponse(ORMModel):
    id: uuid.UUID
    verification_id: uuid.UUID
    from_status: str | None
    to_status: str
    actor_type: str
    actor_user_id: uuid.UUID | None
    actor_ref: str | None
    reason: str | None
    created_at: datetime


class VerifiedDistributionResponse(ORMModel):
    id: uuid.UUID
    donation_id: uuid.UUID
    verification_id: uuid.UUID
    ngo_profile_id: uuid.UUID
    verified_weight_kg: Decimal
    beneficiaries_reached: int
    distributed_at: datetime
    created_at: datetime
