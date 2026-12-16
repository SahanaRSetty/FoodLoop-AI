"""NGO matching requests, candidate rankings, and match decisions ORM models."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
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
from app.database.models.constants import MATCHING_REQUEST_STATUSES, MATCH_DECISION_OUTCOMES

if TYPE_CHECKING:
    from app.database.models.donations import Donation
    from app.database.models.identity import User
    from app.database.models.organisations import NgoProfile


def _in_sql(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


class MatchingRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Request to match an approved donation with eligible NGOs."""

    __tablename__ = "matching_requests"
    __table_args__ = (
        CheckConstraint(f"status IN ({_in_sql(MATCHING_REQUEST_STATUSES)})", name="status_valid"),
    )

    donation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("donations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", server_default="pending", index=True)
    criteria: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    donation: Mapped[Donation] = relationship()
    requested_by: Mapped[User | None] = relationship()
    candidates: Mapped[list[MatchingCandidate]] = relationship(
        back_populates="matching_request",
        cascade="all, delete-orphan",
    )
    decisions: Mapped[list[MatchDecision]] = relationship(
        back_populates="matching_request",
        cascade="all, delete-orphan",
    )


class MatchingCandidate(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Scored candidate NGO generated for a matching request."""

    __tablename__ = "matching_candidates"
    __table_args__ = (
        UniqueConstraint("matching_request_id", "ngo_profile_id", name="uq_match_cand_req_ngo"),
        CheckConstraint("rank >= 1", name="rank_positive"),
        CheckConstraint("score >= 0 AND score <= 100", name="score_range"),
    )

    matching_request_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("matching_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ngo_profile_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("ngo_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    distance_km: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    score_breakdown: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)

    matching_request: Mapped[MatchingRequest] = relationship(back_populates="candidates")
    ngo_profile: Mapped[NgoProfile] = relationship()


class MatchDecision(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Final or intermediate decision on a matching candidate."""

    __tablename__ = "match_decisions"
    __table_args__ = (
        CheckConstraint(f"outcome IN ({_in_sql(MATCH_DECISION_OUTCOMES)})", name="outcome_valid"),
    )

    matching_request_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("matching_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    candidate_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("matching_candidates.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    outcome: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    matching_request: Mapped[MatchingRequest] = relationship(back_populates="decisions")
    candidate: Mapped[MatchingCandidate] = relationship()
    decided_by: Mapped[User | None] = relationship()
