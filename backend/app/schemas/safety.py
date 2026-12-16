"""Schemas for food safety rules, assessments, human reviews, and evidence."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.database.models.constants import (
    SAFETY_EVIDENCE_TYPES,
    SAFETY_REVIEW_DECISIONS,
    SAFETY_VERDICTS,
)
from app.schemas.common import ORMModel


class SafetyRuleSourceResponse(ORMModel):
    id: uuid.UUID
    name: str
    authority: str
    jurisdiction: str | None
    document_url: str | None
    published_date: date | None
    review_due_date: date | None
    is_active: bool


class SafetyRuleResponse(ORMModel):
    id: uuid.UUID
    source_id: uuid.UUID
    rule_code: str
    title: str
    description: str
    severity: str
    condition_spec: dict | None
    is_active: bool


class SafetyRuleEvaluationInput(BaseModel):
    safety_rule_id: uuid.UUID
    passed: bool | None = None
    notes: str | None = None


class SafetyAssessmentCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "verdict": "pass_pending_human",
                "risk_score": 15.0,
                "agent_name": "food_safety_compliance_agent",
                "rationale": "Packaging intact; awaiting human reviewer approval.",
                "rule_evaluations": [],
            }
        }
    )

    verdict: str
    risk_score: Decimal | None = Field(default=None, ge=0, le=100)
    agent_name: str = Field(default="food_safety_compliance_agent", min_length=1, max_length=100)
    model_version: str | None = Field(default=None, max_length=100)
    rationale: str = Field(min_length=1)
    findings: dict | None = None
    rule_evaluations: list[SafetyRuleEvaluationInput] = Field(default_factory=list)

    @field_validator("verdict")
    @classmethod
    def _validate_verdict(cls, value: str) -> str:
        if value == "safe" or value not in SAFETY_VERDICTS:
            raise ValueError(
                f"Invalid safety verdict {value!r}. Automated assessments must NEVER emit 'safe'; "
                f"allowed verdicts are {SAFETY_VERDICTS}"
            )
        return value


class SafetyAssessmentRuleDetail(BaseModel):
    safety_rule_id: uuid.UUID
    rule_code: str | None = None
    title: str | None = None
    passed: bool | None = None
    notes: str | None = None
    source_name: str | None = None
    authority: str | None = None
    jurisdiction: str | None = None
    document_url: str | None = None


class SafetyAssessmentResponse(ORMModel):
    id: uuid.UUID
    donation_id: uuid.UUID
    assessment_seq: int
    verdict: str
    risk_score: Decimal | None
    agent_name: str
    model_version: str | None
    rationale: str
    findings: dict | None
    rule_evaluations: list[SafetyAssessmentRuleDetail] = Field(default_factory=list)
    created_at: datetime


class SafetyEvidenceCreate(BaseModel):
    assessment_id: uuid.UUID | None = None
    evidence_type: str
    file_path: str | None = Field(default=None, max_length=500)
    content_hash: str | None = Field(default=None, max_length=128)
    summary: str | None = None
    extra_metadata: dict | None = None

    @field_validator("file_path")
    @classmethod
    def _validate_file_path(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if ".." in cleaned.replace("\\", "/").split("/"):
            raise ValueError("file_path must not contain '..' traversal segments")
        return cleaned

    @field_validator("evidence_type")
    @classmethod
    def _validate_evidence_type(cls, value: str) -> str:
        if value not in SAFETY_EVIDENCE_TYPES:
            raise ValueError(f"Invalid evidence_type; must be one of {SAFETY_EVIDENCE_TYPES}")
        return value


class SafetyEvidenceResponse(ORMModel):
    id: uuid.UUID
    donation_id: uuid.UUID
    assessment_id: uuid.UUID | None
    uploaded_by_user_id: uuid.UUID | None
    evidence_type: str
    file_path: str | None
    content_hash: str | None
    summary: str | None
    extra_metadata: dict | None
    created_at: datetime


class SafetyReviewCreate(BaseModel):
    decision: str
    rationale: str = Field(min_length=1)
    conditions: dict | None = None

    @field_validator("decision")
    @classmethod
    def _validate_decision(cls, value: str) -> str:
        if value not in SAFETY_REVIEW_DECISIONS:
            raise ValueError(f"Invalid review decision; must be one of {SAFETY_REVIEW_DECISIONS}")
        return value


class SafetyReviewResponse(ORMModel):
    id: uuid.UUID
    assessment_id: uuid.UUID
    reviewer_user_id: uuid.UUID
    review_seq: int
    decision: str
    rationale: str
    conditions: dict | None
    created_at: datetime
