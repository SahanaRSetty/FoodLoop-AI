"""Unit tests for SQLAlchemy 2.x models, metadata, constraints, and actor helper."""

from __future__ import annotations

import uuid

import pytest

import app.database.models  # noqa: F401
from app.database.actor import set_db_actor
from app.database.base import Base
from app.database.models.constants import SAFETY_VERDICTS

EXPECTED_TABLES: frozenset[str] = frozenset(
    {
        # A. Identity & access control
        "users",
        "roles",
        "role_permissions",
        "user_platform_roles",
        "email_verification_tokens",
        # B. Organisations & profiles
        "organisations",
        "organisation_memberships",
        "locations",
        "donor_profiles",
        "ngo_profiles",
        "ngo_verifications",
        "ngo_service_areas",
        "ngo_accepted_categories",
        "ngo_capacity",
        "ngo_availability",
        # C. Food & donations
        "food_categories",
        "donations",
        "donation_items",
        "donation_status_history",
        # D. Food safety
        "safety_rule_sources",
        "safety_rules",
        "safety_assessments",
        "safety_assessment_rules",
        "safety_reviews",
        "safety_evidence",
        # E. NGO matching
        "matching_requests",
        "matching_candidates",
        "match_decisions",
        # F. Logistics & transportation
        "transport_partners",
        "vehicles",
        "pickup_plans",
        "transport_assignments",
        "assignment_status_history",
        "transport_simulation_records",
        # G. Distribution verification
        "delivery_confirmations",
        "distribution_verifications",
        "verification_status_history",
        # H. Impact & auditing
        "impact_assumption_sets",
        "verified_distributions",
        "impact_estimates",
        "status_transitions",
        "audit_events",
        # I. RAG knowledge base
        "knowledge_documents",
        "knowledge_chunks",
        # J. Phase 11 operational exceptions
        "operational_exceptions",
        # K. Phase 17 notifications
        "notifications",
        "notification_preferences",
        # L. Phase 18 binary attachment metadata
        "attachments",
        # M. Phase 21 live GPS tracking
        "gps_devices",
        "gps_location_records",
        # N. Phase 22 transport bookings
        "transport_bookings",
        "transport_booking_status_history",
    }
)


def test_expected_tables_registered_in_metadata() -> None:
    actual_tables = set(Base.metadata.tables.keys())
    assert actual_tables == EXPECTED_TABLES
    assert len(actual_tables) == 52


def test_all_constraint_and_index_names_within_postgres_limit() -> None:
    too_long: list[tuple[str, str, int]] = []
    for table in Base.metadata.tables.values():
        for obj in [*table.constraints, *table.indexes]:
            if obj.name and len(obj.name) > 63:
                too_long.append((table.name, obj.name, len(obj.name)))
    assert too_long == [], f"PostgreSQL 63-char limit exceeded: {too_long}"


def test_foreign_key_targets_exist_in_metadata() -> None:
    for table in Base.metadata.tables.values():
        for fk in table.foreign_keys:
            target_table = fk.column.table.name
            assert target_table in Base.metadata.tables, (
                f"{table.name}.{fk.parent.name} references unknown table {target_table}"
            )


def test_safety_verdicts_never_include_safe() -> None:
    assert "safe" not in SAFETY_VERDICTS
    assert set(SAFETY_VERDICTS) == {
        "pass_pending_human",
        "fail",
        "needs_info",
        "needs_human_review",
    }


async def test_set_db_actor_validation_errors() -> None:
    class _DummyDB:
        async def execute(self, *args, **kwargs):
            raise AssertionError("Should not execute when validation fails")

    db = _DummyDB()

    with pytest.raises(ValueError, match="Invalid actor_type"):
        await set_db_actor(db, actor_type="robot", actor_ref="x")  # type: ignore[arg-type]

    with pytest.raises(ValueError, match="actor_user_id is required"):
        await set_db_actor(db, actor_type="user", actor_ref="no-uuid")  # type: ignore[arg-type]

    with pytest.raises(ValueError, match="Either actor_user_id or actor_ref"):
        await set_db_actor(db, actor_type="system")  # type: ignore[arg-type]

    # Valid input calls execute once
    executed: list[tuple] = []

    class _RecordingDB:
        async def execute(self, stmt, params=None):
            executed.append((str(stmt), params))

    uid = uuid.uuid4()
    await set_db_actor(_RecordingDB(), actor_type="user", actor_user_id=uid, reason="unit test")  # type: ignore[arg-type]
    assert len(executed) == 1
    assert executed[0][1]["actor_type"] == "user"
    assert executed[0][1]["actor_user_id"] == str(uid)
