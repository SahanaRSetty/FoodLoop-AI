"""Schemas for explainable NGO matching requests, candidates, and decisions."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator

from app.database.models.constants import MATCH_DECISION_OUTCOMES
from app.schemas.common import ORMModel


class MatchingRequestCreate(BaseModel):
    donation_id: uuid.UUID
    criteria: dict | None = None


class MatchingCandidateResponse(ORMModel):
    id: uuid.UUID
    matching_request_id: uuid.UUID
    ngo_profile_id: uuid.UUID
    rank: int
    score: Decimal
    distance_km: Decimal | None
    score_breakdown: dict | None
    rationale: str | None
    created_at: datetime


class MatchDecisionCreate(BaseModel):
    candidate_id: uuid.UUID
    outcome: str
    reason: str | None = Field(default=None, max_length=500)

    @field_validator("outcome")
    @classmethod
    def _validate_outcome(cls, value: str) -> str:
        if value not in MATCH_DECISION_OUTCOMES:
            raise ValueError(f"Invalid match outcome; must be one of {MATCH_DECISION_OUTCOMES}")
        return value


class MatchDecisionResponse(ORMModel):
    id: uuid.UUID
    matching_request_id: uuid.UUID
    candidate_id: uuid.UUID
    decided_by_user_id: uuid.UUID | None
    outcome: str
    reason: str | None
    created_at: datetime


class MatchingRequestResponse(ORMModel):
    id: uuid.UUID
    donation_id: uuid.UUID
    requested_by_user_id: uuid.UUID | None
    status: str
    criteria: dict | None
    candidates: list[MatchingCandidateResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
