"""Integration tests for Phase 2b PostgreSQL schema, triggers, and integrity rules.

All tests strictly target `foodloop_test` and isolate data via outer transactions
that roll back after each test.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import Settings, get_settings
from app.database.actor import set_db_actor
from app.database.migrations.safety import ALLOWED_PHASE_2B_DB, ensure_safe_migration_url
from app.database.models import (
    AuditEvent,
    Donation,
    DonationStatusHistory,
    DistributionVerification,
    Location,
    NgoProfile,
    NgoVerification,
    Organisation,
    Role,
    SafetyAssessment,
    SafetyReview,
    TransportAssignment,
    TransportPartner,
    TransportSimulationRecord,
    User,
    UserPlatformRole,
    VerificationStatusHistory,
    VerifiedDistribution,
)

pytestmark = pytest.mark.integration


@pytest.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    """Yield an AsyncSession bound strictly to `foodloop_test` inside a rolled-back transaction."""
    base_settings = get_settings()
    test_url = base_settings.database_url.set(database="foodloop_test")
    assert test_url.database == "foodloop_test", "Tests must NEVER connect to foodloop!"

    engine = create_async_engine(test_url, poolclass=NullPool)
    async with engine.connect() as conn:
        outer_tx = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)
        try:
            yield session
        finally:
            await session.close()
            await outer_tx.rollback()
    await engine.dispose()


async def _create_user(session: AsyncSession, email_prefix: str = "user") -> User:
    user = User(
        email=f"{email_prefix}-{uuid.uuid4().hex[:8]}@example.test",
        password_hash="hashed_pw",
        full_name=f"Test {email_prefix}",
    )
    session.add(user)
    await session.flush()
    return user


async def _grant_role(session: AsyncSession, user_id: uuid.UUID, role_name: str, *, active: bool = True) -> None:
    role = (await session.execute(select(Role).where(Role.name == role_name))).scalar_one()
    session.add(UserPlatformRole(user_id=user_id, role_id=role.id, is_active=active))
    await session.flush()


async def _create_org_and_location(
    session: AsyncSession, *, org_type: str = "donor", is_demo: bool = False
) -> tuple[Organisation, Location]:
    org = Organisation(name=f"Org-{uuid.uuid4().hex[:6]}", org_type=org_type, is_demo=is_demo)
    session.add(org)
    await session.flush()
    loc = Location(
        organisation_id=org.id,
        label="Main",
        address_line_1="123 Test St",
        city="Testville",
        latitude=Decimal("37.774900"),
        longitude=Decimal("-122.419400"),
    )
    session.add(loc)
    await session.flush()
    return org, loc


async def _create_donation(
    session: AsyncSession,
    *,
    donor_org_id: uuid.UUID,
    created_by_user_id: uuid.UUID,
    location_id: uuid.UUID,
    is_demo: bool = False,
    status: str = "draft",
) -> Donation:
    now = datetime.now(timezone.utc)
    donation = Donation(
        donor_organisation_id=donor_org_id,
        created_by_user_id=created_by_user_id,
        pickup_location_id=location_id,
        title="Surplus Bread",
        status=status,
        total_estimated_weight_kg=Decimal("25.00"),
        pickup_window_start=now + timedelta(hours=1),
        pickup_window_end=now + timedelta(hours=4),
        is_demo=is_demo,
    )
    session.add(donation)
    await session.flush()
    return donation


def test_migration_safety_guard_blocks_non_test_db() -> None:
    prod_like = Settings(_env_file=None, postgres_db="foodloop")
    with pytest.raises(RuntimeError, match="SAFETY ABORT"):
        ensure_safe_migration_url(prod_like.database_url)
    assert ALLOWED_PHASE_2B_DB == "foodloop_test"


async def test_test_database_isolation(db_session: AsyncSession) -> None:
    current_db = (await db_session.execute(text("SELECT current_database()"))).scalar_one()
    assert current_db == "foodloop_test"


async def test_unique_and_check_constraints(db_session: AsyncSession) -> None:
    u1 = User(email="dup@example.test", password_hash="x", full_name="One")
    db_session.add(u1)
    await db_session.flush()

    with pytest.raises(IntegrityError):
        async with db_session.begin_nested():
            u2 = User(email="dup@example.test", password_hash="y", full_name="Two")
            db_session.add(u2)
            await db_session.flush()

    # Safety assessment must NEVER allow verdict='safe'
    donor_user = await _create_user(db_session, "donor")
    org, loc = await _create_org_and_location(db_session)
    await set_db_actor(db_session, actor_type="user", actor_user_id=donor_user.id, reason="create")
    donation = await _create_donation(
        db_session, donor_org_id=org.id, created_by_user_id=donor_user.id, location_id=loc.id
    )

    with pytest.raises(IntegrityError):
        async with db_session.begin_nested():
            bad_assess = SafetyAssessment(
                donation_id=donation.id,
                verdict="safe",
                rationale="Invalid automated safe verdict",
            )
            db_session.add(bad_assess)
            await db_session.flush()


async def test_actor_attribution_required_and_history_append_only(db_session: AsyncSession) -> None:
    donor_user = await _create_user(db_session, "donor")
    org, loc = await _create_org_and_location(db_session)

    # Creating donation without actor must fail
    with pytest.raises(DBAPIError, match="Actor attribution required"):
        async with db_session.begin_nested():
            await _create_donation(
                db_session, donor_org_id=org.id, created_by_user_id=donor_user.id, location_id=loc.id
            )

    # Creating with actor succeeds and writes initial history row
    await set_db_actor(db_session, actor_type="user", actor_user_id=donor_user.id, reason="initial draft")
    donation = await _create_donation(
        db_session, donor_org_id=org.id, created_by_user_id=donor_user.id, location_id=loc.id
    )
    donation_id = donation.id

    history = (
        await db_session.execute(
            select(DonationStatusHistory).where(DonationStatusHistory.donation_id == donation_id)
        )
    ).scalars().all()
    assert len(history) == 1
    assert history[0].from_status is None
    assert history[0].to_status == "draft"
    assert history[0].actor_type == "user"
    assert history[0].actor_user_id == donor_user.id
    hist_id = history[0].id

    # Direct insert, update, delete on history must fail
    with pytest.raises(DBAPIError, match="Direct inserts into donation_status_history are forbidden"):
        async with db_session.begin_nested():
            db_session.add(
                DonationStatusHistory(
                    donation_id=donation_id,
                    from_status="draft",
                    to_status="submitted",
                    actor_type="system",
                    actor_ref="bypass",
                )
            )
            await db_session.flush()

    with pytest.raises(DBAPIError, match="append-only"):
        async with db_session.begin_nested():
            await db_session.execute(
                text("UPDATE donation_status_history SET reason = 'tamper' WHERE id = :id"),
                {"id": hist_id},
            )

    with pytest.raises(DBAPIError, match="append-only"):
        async with db_session.begin_nested():
            await db_session.execute(
                text("DELETE FROM donation_status_history WHERE id = :id"),
                {"id": hist_id},
            )

    # Hard-deleting donation with history must fail
    with pytest.raises(DBAPIError, match="Cannot hard-delete donation"):
        async with db_session.begin_nested():
            await db_session.execute(text("DELETE FROM donations WHERE id = :id"), {"id": donation_id})


async def test_food_safety_human_reviewer_and_approval_rules(db_session: AsyncSession) -> None:
    donor_user = await _create_user(db_session, "donor")
    non_reviewer = await _create_user(db_session, "plain")
    reviewer = await _create_user(db_session, "reviewer")
    await _grant_role(db_session, reviewer.id, "human_reviewer", active=True)

    org, loc = await _create_org_and_location(db_session)
    await set_db_actor(db_session, actor_type="user", actor_user_id=donor_user.id, reason="create")
    donation = await _create_donation(
        db_session, donor_org_id=org.id, created_by_user_id=donor_user.id, location_id=loc.id
    )

    donation.status = "submitted"
    await db_session.flush()
    await set_db_actor(db_session, actor_type="agent", actor_ref="food_safety_agent", reason="safety check")
    donation.status = "safety_pending"
    await db_session.flush()

    # Cannot approve without assessment/review
    with pytest.raises(DBAPIError, match="without a safety assessment"):
        async with db_session.begin_nested():
            donation.status = "approved"
            await db_session.flush()
    await db_session.refresh(donation)

    # Assessment 1
    a1 = SafetyAssessment(donation_id=donation.id, verdict="pass_pending_human", rationale="Looks okay")
    db_session.add(a1)
    await db_session.flush()
    assert a1.assessment_seq == 1

    # Self-review prevented (even if donor had reviewer role)
    await _grant_role(db_session, donor_user.id, "human_reviewer", active=True)
    with pytest.raises(DBAPIError, match="Self-review is forbidden"):
        async with db_session.begin_nested():
            db_session.add(
                SafetyReview(
                    assessment_id=a1.id,
                    reviewer_user_id=donor_user.id,
                    decision="approved",
                    rationale="Self-approve attempt",
                )
            )
            await db_session.flush()

    # Non-reviewer prevented
    with pytest.raises(DBAPIError, match="active human_reviewer"):
        async with db_session.begin_nested():
            db_session.add(
                SafetyReview(
                    assessment_id=a1.id,
                    reviewer_user_id=non_reviewer.id,
                    decision="approved",
                    rationale="No role",
                )
            )
            await db_session.flush()

    # Approve a1 by valid reviewer
    r1 = SafetyReview(
        assessment_id=a1.id,
        reviewer_user_id=reviewer.id,
        decision="approved",
        rationale="Verified safe by human",
    )
    db_session.add(r1)
    await db_session.flush()

    # Newer assessment a2 supersedes a1 -> blocks approval until a2 is approved
    a2 = SafetyAssessment(donation_id=donation.id, verdict="needs_human_review", rationale="Re-evaluated")
    db_session.add(a2)
    await db_session.flush()
    await db_session.refresh(a2)
    assert a2.assessment_seq == 2

    # Reviewing older a1 must be rejected
    with pytest.raises(DBAPIError, match="Only the latest safety assessment"):
        async with db_session.begin_nested():
            db_session.add(
                SafetyReview(
                    assessment_id=a1.id,
                    reviewer_user_id=reviewer.id,
                    decision="approved",
                    rationale="Stale assessment",
                )
            )
            await db_session.flush()

    # Approval blocked because a2 has no review
    with pytest.raises(DBAPIError, match="requires approved"):
        async with db_session.begin_nested():
            donation.status = "approved"
            await db_session.flush()
    await db_session.refresh(donation)

    # Approve a2, then later reject a2 -> later rejection blocks approval
    db_session.add(
        SafetyReview(assessment_id=a2.id, reviewer_user_id=reviewer.id, decision="approved", rationale="OK")
    )
    await db_session.flush()
    db_session.add(
        SafetyReview(assessment_id=a2.id, reviewer_user_id=reviewer.id, decision="rejected", rationale="Found issue")
    )
    await db_session.flush()

    with pytest.raises(DBAPIError, match="latest review decision rejected"):
        async with db_session.begin_nested():
            donation.status = "approved"
            await db_session.flush()
    await db_session.refresh(donation)

    # Finally approve a2 and transition donation to approved
    db_session.add(
        SafetyReview(assessment_id=a2.id, reviewer_user_id=reviewer.id, decision="approved", rationale="Resolved")
    )
    await db_session.flush()
    await set_db_actor(db_session, actor_type="user", actor_user_id=reviewer.id, reason="human approval")
    donation.status = "approved"
    await db_session.flush()
    assert donation.status == "approved"


async def test_simulation_live_separation_and_verified_metrics(db_session: AsyncSession) -> None:
    donor_user = await _create_user(db_session, "donor")
    reviewer = await _create_user(db_session, "reviewer")
    await _grant_role(db_session, reviewer.id, "human_reviewer", active=True)

    donor_org, donor_loc = await _create_org_and_location(db_session, org_type="donor", is_demo=False)
    ngo_org, _ = await _create_org_and_location(db_session, org_type="ngo", is_demo=False)
    ngo_profile = NgoProfile(organisation_id=ngo_org.id, ngo_type="food_bank")
    db_session.add(ngo_profile)
    await db_session.flush()
    ngo_profile_id = ngo_profile.id

    live_partner = TransportPartner(name="Real Fleet", is_demo=False)
    demo_partner = TransportPartner(name="Sim Fleet", is_demo=True)
    db_session.add_all([live_partner, demo_partner])
    await db_session.flush()

    await set_db_actor(db_session, actor_type="user", actor_user_id=donor_user.id, reason="create")
    donation = await _create_donation(
        db_session, donor_org_id=donor_org.id, created_by_user_id=donor_user.id, location_id=donor_loc.id
    )
    donation_id = donation.id

    # Live assignment cannot use demo partner
    with pytest.raises(DBAPIError, match="Live transport assignments cannot use demo"):
        async with db_session.begin_nested():
            db_session.add(
                TransportAssignment(
                    donation_id=donation_id,
                    partner_id=demo_partner.id,
                    execution_mode="live",
                    status="offered",
                )
            )
            await db_session.flush()

    # Simulated assignment cannot use live partner
    with pytest.raises(DBAPIError, match="Simulated transport assignments must use demo"):
        async with db_session.begin_nested():
            db_session.add(
                TransportAssignment(
                    donation_id=donation_id,
                    partner_id=live_partner.id,
                    execution_mode="simulation",
                    status="offered",
                )
            )
            await db_session.flush()

    # Create valid live assignment
    live_assign = TransportAssignment(
        donation_id=donation_id,
        partner_id=live_partner.id,
        execution_mode="live",
        status="offered",
    )
    db_session.add(live_assign)
    await db_session.flush()
    live_assign_id = live_assign.id

    # execution_mode is immutable
    with pytest.raises(DBAPIError, match="execution_mode cannot be changed"):
        async with db_session.begin_nested():
            live_assign.execution_mode = "simulation"
            await db_session.flush()
    await db_session.refresh(live_assign)

    # Simulation records cannot attach to live assignment
    with pytest.raises(DBAPIError, match="only belong to simulated assignments"):
        async with db_session.begin_nested():
            db_session.add(
                TransportSimulationRecord(
                    assignment_id=live_assign_id,
                    simulation_label="SIMULATION",
                    event_type="tick",
                    simulated_at=datetime.now(timezone.utc),
                )
            )
            await db_session.flush()

    # Create distribution verification and verify counted-record protection
    verif = DistributionVerification(
        donation_id=donation_id,
        assignment_id=live_assign_id,
        status="pending",
        verified_weight_kg=Decimal("25.00"),
    )
    db_session.add(verif)
    await db_session.flush()
    verif_id = verif.id

    # Cannot count without human verifier
    with pytest.raises(DBAPIError, match="Human verification"):
        async with db_session.begin_nested():
            verif.status = "verified"
            verif.counts_toward_verified_metrics = True
            await db_session.flush()
    await db_session.refresh(verif)

    # Valid human verification
    verif.status = "verified"
    verif.verified_by_user_id = reviewer.id
    verif.counts_toward_verified_metrics = True
    verif.verified_at = datetime.now(timezone.utc)
    await db_session.flush()

    # Verification history recorded
    vhist = (
        await db_session.execute(
            select(VerificationStatusHistory).where(VerificationStatusHistory.verification_id == verif_id)
        )
    ).scalars().all()
    assert [h.to_status for h in vhist] == ["pending", "verified"]

    # Counted verification cannot be altered or deleted
    with pytest.raises(DBAPIError, match="cannot be altered"):
        async with db_session.begin_nested():
            verif.verification_notes = "tamper"
            await db_session.flush()
    await db_session.refresh(verif)

    # Insert verified_distribution
    vd = VerifiedDistribution(
        donation_id=donation_id,
        verification_id=verif_id,
        ngo_profile_id=ngo_profile_id,
        verified_weight_kg=Decimal("25.00"),
        beneficiaries_reached=50,
        distributed_at=datetime.now(timezone.utc),
    )
    db_session.add(vd)
    await db_session.flush()
    vd_id = vd.id

    with pytest.raises(DBAPIError, match="immutable"):
        async with db_session.begin_nested():
            await db_session.execute(text("DELETE FROM verified_distributions WHERE id = :id"), {"id": vd_id})


async def test_ngo_verification_lifecycle_auditing(db_session: AsyncSession) -> None:
    actor = await _create_user(db_session, "admin")
    ngo_org, _ = await _create_org_and_location(db_session, org_type="ngo")
    ngo_profile = NgoProfile(organisation_id=ngo_org.id, ngo_type="shelter")
    db_session.add(ngo_profile)
    await db_session.flush()

    await set_db_actor(db_session, actor_type="user", actor_user_id=actor.id, reason="NGO submitted docs")
    ngo_verif = NgoVerification(ngo_profile_id=ngo_profile.id, status="pending", submitted_by_user_id=actor.id)
    db_session.add(ngo_verif)
    await db_session.flush()

    await set_db_actor(db_session, actor_type="user", actor_user_id=actor.id, reason="Reviewed and approved")
    ngo_verif.status = "verified"
    ngo_verif.reviewed_by_user_id = actor.id
    ngo_verif.verified_at = datetime.now(timezone.utc)
    await db_session.flush()

    events = (
        await db_session.execute(
            select(AuditEvent)
            .where(AuditEvent.entity_type == "ngo_verification", AuditEvent.entity_id == ngo_verif.id)
            .order_by(AuditEvent.created_at)
        )
    ).scalars().all()
    assert len(events) == 2
    assert events[0].action == "created"
    assert events[1].action == "status_changed"
    assert events[1].before_state == {"status": "pending"}
    assert events[1].after_state["status"] == "verified"
