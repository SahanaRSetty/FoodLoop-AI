"""Food safety rules, assessments, human reviews, and evidence ORM models."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.database.models.constants import (
    SAFETY_EVIDENCE_TYPES,
    SAFETY_REVIEW_DECISIONS,
    SAFETY_VERDICTS,
)

if TYPE_CHECKING:
    from app.database.models.donations import Donation
    from app.database.models.identity import User


def _in_sql(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


class SafetyRuleSource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Authoritative source for food safety rules (regulatory or SOP reference)."""

    __tablename__ = "safety_rule_sources"

    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    authority: Mapped[str] = mapped_column(String(200), nullable=False)
    jurisdiction: Mapped[str | None] = mapped_column(String(100), nullable=True)
    document_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    published_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    review_due_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    rules: Mapped[list[SafetyRule]] = relationship(back_populates="source", cascade="all, delete-orphan")


class SafetyRule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Individual food safety rule linked to an authoritative source."""

    __tablename__ = "safety_rules"

    source_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("safety_rule_sources.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    rule_code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="high", server_default="high")
    condition_spec: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    source: Mapped[SafetyRuleSource] = relationship(back_populates="rules")


class SafetyAssessment(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Automated or agent-assisted food safety assessment (never emits 'safe')."""

    __tablename__ = "safety_assessments"
    __table_args__ = (
        CheckConstraint(f"verdict IN ({_in_sql(SAFETY_VERDICTS)})", name="verdict_valid"),
        CheckConstraint("verdict <> 'safe'", name="verdict_never_safe"),
        CheckConstraint("assessment_seq >= 1", name="assessment_seq_pos"),
        UniqueConstraint("donation_id", "assessment_seq", name="uq_safety_assessments_don_seq"),
    )

    donation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("donations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    assessment_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    verdict: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    risk_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    agent_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="food_safety_compliance_agent",
        server_default="food_safety_compliance_agent",
    )
    model_version: Mapped[str | None] = mapped_column(String(100), nullable=True)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    findings: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    donation: Mapped[Donation] = relationship()
    rule_evaluations: Mapped[list[SafetyAssessmentRule]] = relationship(
        back_populates="assessment",
        cascade="all, delete-orphan",
    )
    reviews: Mapped[list[SafetyReview]] = relationship(
        back_populates="assessment",
        order_by="SafetyReview.review_seq",
    )
    evidence_items: Mapped[list[SafetyEvidence]] = relationship(
        back_populates="assessment",
    )


class SafetyAssessmentRule(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Evaluation of a specific safety rule during an assessment."""

    __tablename__ = "safety_assessment_rules"
    __table_args__ = (
        UniqueConstraint("assessment_id", "safety_rule_id", name="uq_safety_assess_rules_assess_rule"),
    )

    assessment_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("safety_assessments.id", ondelete="CASCADE", name="fk_safety_assess_rules_assess_id"),
        nullable=False,
        index=True,
    )
    safety_rule_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("safety_rules.id", ondelete="RESTRICT", name="fk_safety_assess_rules_rule_id"),
        nullable=False,
        index=True,
    )
    passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    assessment: Mapped[SafetyAssessment] = relationship(back_populates="rule_evaluations")
    safety_rule: Mapped[SafetyRule] = relationship()


class SafetyReview(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Append-only human reviewer decision on the latest safety assessment."""

    __tablename__ = "safety_reviews"
    __table_args__ = (
        CheckConstraint(f"decision IN ({_in_sql(SAFETY_REVIEW_DECISIONS)})", name="decision_valid"),
        CheckConstraint("review_seq >= 1", name="review_seq_pos"),
        UniqueConstraint("assessment_id", "review_seq", name="uq_safety_reviews_assess_seq"),
    )

    assessment_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("safety_assessments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    reviewer_user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    review_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    decision: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    conditions: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    assessment: Mapped[SafetyAssessment] = relationship(back_populates="reviews")
    reviewer: Mapped[User] = relationship()


class SafetyEvidence(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Immutable evidence artifact attached to a donation or safety assessment."""

    __tablename__ = "safety_evidence"
    __table_args__ = (
        CheckConstraint(f"evidence_type IN ({_in_sql(SAFETY_EVIDENCE_TYPES)})", name="evidence_type_valid"),
    )

    donation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("donations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    assessment_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("safety_assessments.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    evidence_type: Mapped[str] = mapped_column(String(32), nullable=False)
    file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    extra_metadata: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    donation: Mapped[Donation] = relationship()
    assessment: Mapped[SafetyAssessment | None] = relationship(back_populates="evidence_items")
    uploaded_by: Mapped[User | None] = relationship()
