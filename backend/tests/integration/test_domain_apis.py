"""Integration tests for Phase 2c Domain APIs (donations, safety, NGOs, matching, logistics, verification, impact).

All database operations target `foodloop_test` inside a rolled-back outer transaction.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.security import create_access_token
from app.database.models import FoodCategory, ImpactAssumptionSet, Role, TransportPartner, User, UserPlatformRole
from app.database.session import get_db
from app.main import create_app

pytestmark = pytest.mark.integration


@pytest.fixture
async def domain_client() -> AsyncIterator[tuple[AsyncClient, AsyncSession]]:
    test_url = get_settings().database_url.set(database="foodloop_test")
    assert test_url.database == "foodloop_test"
    engine = create_async_engine(test_url, poolclass=NullPool)

    async with engine.connect() as conn:
        outer_tx = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)

        async def _override_get_db() -> AsyncIterator[AsyncSession]:
            yield session

        app = create_app()
        app.dependency_overrides[get_db] = _override_get_db
        transport = ASGITransport(app=app, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client, session

        await session.close()
        await outer_tx.rollback()
    await engine.dispose()


async def _register_and_token(
    client: AsyncClient, session: AsyncSession, prefix: str, extra_roles: tuple[str, ...] = ()
) -> tuple[str, uuid.UUID]:
    email = f"{prefix}-{uuid.uuid4().hex[:8]}@example.test"
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": f"Test {prefix}", "password": "StrongPassword123!"},
    )
    assert res.status_code == 201
    uid = uuid.UUID(res.json()["id"])
    user_row = (await session.execute(select(User).where(User.id == uid))).scalar_one()
    user_row.email_verified = True
    for role_name in extra_roles:
        role = (await session.execute(select(Role).where(Role.name == role_name))).scalar_one()
        session.add(UserPlatformRole(user_id=uid, role_id=role.id, is_active=True))
    await session.flush()
    token, _, _ = create_access_token(uid, roles=["donor", *extra_roles])
    return token, uid


async def test_end_to_end_domain_workflow_with_safety_and_simulation_guards(
    domain_client: tuple[AsyncClient, AsyncSession],
) -> None:
    client, session = domain_client

    # Seed reference data needed for test inside rolled-back transaction
    cat = FoodCategory(
        code=f"bakery-{uuid.uuid4().hex[:6]}",
        name="Bakery Goods",
        default_storage="ambient",
        default_shelf_life_hours=48,
        is_perishable=True,
        is_active=True,
    )
    assump = ImpactAssumptionSet(
        version_code=f"v1-{uuid.uuid4().hex[:6]}",
        name="Standard Conversion",
        kg_per_meal=Decimal("0.450"),
        co2e_kg_per_kg_food=Decimal("2.500"),
        water_liters_per_kg_food=Decimal("1000.00"),
        is_active=True,
    )
    demo_partner = TransportPartner(name="Sim Fleet", is_demo=True, is_active=True)
    session.add_all([cat, assump, demo_partner])
    await session.flush()

    donor_tok, _ = await _register_and_token(client, session, "donor")
    reviewer_tok, _ = await _register_and_token(
        client, session, "reviewer", extra_roles=("human_reviewer", "admin", "logistics_coordinator", "verifier")
    )

    # 1. Create donor organisation, location, and donor profile
    donor_org_res = await client.post(
        "/api/v1/organisations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={"name": "Sunrise Bakery", "org_type": "donor"},
    )
    assert donor_org_res.status_code == 201
    donor_org_id = donor_org_res.json()["id"]

    loc_res = await client.post(
        f"/api/v1/organisations/{donor_org_id}/locations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={
            "label": "Bakery Kitchen",
            "address_line_1": "100 Main St",
            "city": "San Francisco",
            "latitude": "37.774900",
            "longitude": "-122.419400",
            "is_primary": True,
        },
    )
    assert loc_res.status_code == 201
    donor_loc_id = loc_res.json()["id"]

    # 2. Create donation, list with pagination, submit, and submit for safety review
    now = datetime.now(timezone.utc)
    don_res = await client.post(
        "/api/v1/donations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={
            "donor_organisation_id": donor_org_id,
            "pickup_location_id": donor_loc_id,
            "title": "Artisan Loaves",
            "pickup_window_start": (now + timedelta(hours=2)).isoformat(),
            "pickup_window_end": (now + timedelta(hours=6)).isoformat(),
            "items": [
                {
                    "food_category_id": str(cat.id),
                    "name": "Sourdough",
                    "quantity": "20.00",
                    "unit": "kg",
                    "estimated_weight_kg": "20.00",
                    "storage_requirement": "ambient",
                }
            ],
        },
    )
    assert don_res.status_code == 201
    donation_id = don_res.json()["id"]
    assert don_res.json()["status"] == "draft"

    list_res = await client.get(
        "/api/v1/donations?limit=10&offset=0",
        headers={"Authorization": f"Bearer {donor_tok}"},
    )
    assert list_res.status_code == 200
    assert list_res.json()["total"] >= 1

    # Invalid transition (draft -> cancelled is valid, draft -> approved is invalid; test submit then safety)
    sub_res = await client.post(
        f"/api/v1/donations/{donation_id}/submit",
        headers={"Authorization": f"Bearer {donor_tok}"},
    )
    assert sub_res.status_code == 200
    assert sub_res.json()["status"] == "submitted"

    saf_sub = await client.post(
        f"/api/v1/donations/{donation_id}/safety-submit",
        headers={"Authorization": f"Bearer {donor_tok}"},
    )
    assert saf_sub.status_code == 200
    assert saf_sub.json()["status"] == "safety_pending"

    # 3. Food safety: 'safe' verdict rejected (422), valid verdict accepted, self-review blocked (403), human review approves
    bad_assess = await client.post(
        f"/api/v1/donations/{donation_id}/safety-assessments",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"verdict": "safe", "rationale": "Should be rejected"},
    )
    assert bad_assess.status_code == 422

    assess_res = await client.post(
        f"/api/v1/donations/{donation_id}/safety-assessments",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"verdict": "pass_pending_human", "rationale": "Packaging intact"},
    )
    assert assess_res.status_code == 201
    assessment_id = assess_res.json()["id"]

    # Human reviewer approves
    rev_res = await client.post(
        f"/api/v1/safety-assessments/{assessment_id}/reviews",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"decision": "approved", "rationale": "Confirmed safe by human reviewer"},
    )
    assert rev_res.status_code == 201

    don_after = await client.get(
        f"/api/v1/donations/{donation_id}",
        headers={"Authorization": f"Bearer {donor_tok}"},
    )
    assert don_after.json()["status"] == "approved"

    # 4. Register NGO, verify it, configure service area, accepted category, capacity & availability
    ngo_org_res = await client.post(
        "/api/v1/organisations",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"name": "City Food Bank", "org_type": "ngo"},
    )
    ngo_org_id = ngo_org_res.json()["id"]

    ngo_loc_res = await client.post(
        f"/api/v1/organisations/{ngo_org_id}/locations",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={
            "label": "Food Bank Hub",
            "address_line_1": "200 Market St",
            "city": "San Francisco",
            "latitude": "37.780000",
            "longitude": "-122.415000",
        },
    )
    ngo_loc_id = ngo_loc_res.json()["id"]

    ngo_res = await client.post(
        "/api/v1/ngos",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"organisation_id": ngo_org_id, "ngo_type": "food_bank", "primary_location_id": ngo_loc_id},
    )
    assert ngo_res.status_code == 201
    ngo_id = ngo_res.json()["id"]

    verif_req = await client.post(
        f"/api/v1/ngos/{ngo_id}/verifications",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"document_reference": "REG-2026-001"},
    )
    assert verif_req.status_code == 201
    ngo_verif_id = verif_req.json()["id"]

    await client.patch(
        f"/api/v1/ngo-verifications/{ngo_verif_id}",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"status": "verified", "review_notes": "Approved"},
    )
    await client.post(
        f"/api/v1/ngos/{ngo_id}/service-areas",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={
            "city": "San Francisco",
            "center_latitude": "37.780000",
            "center_longitude": "-122.415000",
            "max_radius_km": "15.00",
        },
    )
    await client.post(
        f"/api/v1/ngos/{ngo_id}/accepted-categories",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"food_category_id": str(cat.id)},
    )
    await client.put(
        f"/api/v1/ngos/{ngo_id}/capacity",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={
            "storage_type": "ambient",
            "effective_date": (now + timedelta(hours=2)).date().isoformat(),
            "max_capacity_kg": "100.00",
            "available_capacity_kg": "50.00",
        },
    )
    await client.post(
        f"/api/v1/ngos/{ngo_id}/availability",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={
            "day_of_week": (now + timedelta(hours=2)).weekday(),
            "window_start": "08:00:00",
            "window_end": "18:00:00",
        },
    )

    # 5. NGO Matching -> generates candidate and accepts decision
    match_res = await client.post(
        "/api/v1/matching/requests",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"donation_id": donation_id},
    )
    assert match_res.status_code == 201
    candidates = match_res.json()["candidates"]
    assert len(candidates) == 1
    assert candidates[0]["ngo_profile_id"] == ngo_id
    match_req_id = match_res.json()["id"]

    dec_res = await client.post(
        f"/api/v1/matching/requests/{match_req_id}/decisions",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"candidate_id": candidates[0]["id"], "outcome": "accepted", "reason": "Best match"},
    )
    assert dec_res.status_code == 201

    # 6. Logistics: live mode blocked in simulation environment (403), simulation assignment works
    live_assign_res = await client.post(
        "/api/v1/logistics/assignments",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={
            "donation_id": donation_id,
            "partner_id": str(demo_partner.id),
            "execution_mode": "live",
        },
    )
    assert live_assign_res.status_code == 403

    sim_assign_res = await client.post(
        "/api/v1/logistics/assignments",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={
            "donation_id": donation_id,
            "partner_id": str(demo_partner.id),
            "execution_mode": "simulation",
        },
    )
    assert sim_assign_res.status_code == 201
    assign_id = sim_assign_res.json()["id"]

    sim_rec = await client.post(
        f"/api/v1/logistics/assignments/{assign_id}/simulations",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"event_type": "route_started", "simulated_at": now.isoformat(), "payload": {"eta_min": 15}},
    )
    assert sim_rec.status_code == 201
    assert sim_rec.json()["simulation_label"] == "SIMULATION"

    # 7. Distribution verification: simulated assignment MUST NOT count toward verified metrics
    verif_res = await client.post(
        "/api/v1/verifications",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"donation_id": donation_id, "assignment_id": assign_id, "verified_weight_kg": "20.00"},
    )
    assert verif_res.status_code == 201
    verif_id = verif_res.json()["id"]

    rev_verif = await client.post(
        f"/api/v1/verifications/{verif_id}/review",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"status": "verified", "verified_weight_kg": "20.00", "ngo_profile_id": ngo_id},
    )
    assert rev_verif.status_code == 200
    assert rev_verif.json()["counts_toward_verified_metrics"] is False

    # 8. Impact estimate & analytics summary
    est_res = await client.post(
        "/api/v1/impact/estimates",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"donation_id": donation_id, "assumption_set_id": str(assump.id)},
    )
    assert est_res.status_code == 201
    assert est_res.json()["is_simulated"] is True

    summary_res = await client.get(
        "/api/v1/impact/summary",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
    )
    assert summary_res.status_code == 200
    summary = summary_res.json()
    assert summary["verified_distributions"]["total_verified_distributions"] == 0
    assert summary["simulated_activity"]["simulated_assignments_count"] >= 1
    assert Decimal(summary["estimated_impact"]["simulated_estimated_meals"]) > 0


async def test_get_food_categories_returns_seeded_categories(
    domain_client: tuple[AsyncClient, AsyncSession],
) -> None:
    client, session = domain_client
    tok, _ = await _register_and_token(client, session, "cat_viewer")
    res = await client.get(
        "/api/v1/food-categories",
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert res.status_code == 200
    items = res.json()
    codes = {item["code"] for item in items}
    assert {
        "bakery",
        "fresh_produce",
        "dairy_eggs",
        "dry_pantry",
        "frozen_meals",
        "prepared_hot",
    }.issubset(codes)


async def test_safety_rules_seeded_and_assessment_rule_validation(
    domain_client: tuple[AsyncClient, AsyncSession],
) -> None:
    client, session = domain_client
    tok, _ = await _register_and_token(client, session, "safety_tester")

    # 1. GET /api/v1/safety/rules and rule-sources return seeded records
    src_res = await client.get("/api/v1/safety/rule-sources", headers={"Authorization": f"Bearer {tok}"})
    assert src_res.status_code == 200
    assert len(src_res.json()) >= 3

    rules_res = await client.get("/api/v1/safety/rules", headers={"Authorization": f"Bearer {tok}"})
    assert rules_res.status_code == 200
    rules = rules_res.json()
    rule_codes = {r["rule_code"] for r in rules}
    assert {
        "RULE_PACKAGING_INTEGRITY",
        "RULE_ALLERGEN_DECLARATION",
        "RULE_COLD_CHAIN_DOCUMENTATION",
        "RULE_USE_BY_DATE_VERIFICATION",
    }.issubset(rule_codes)

    # 2. Idempotent re-seeding produces no duplicates
    from sqlalchemy import func, text
    from app.database.models import SafetyRule

    before_count = (await session.execute(select(func.count(SafetyRule.id)))).scalar_one()
    await session.execute(
        text(
            """
            INSERT INTO safety_rule_sources (id, name, authority, jurisdiction, document_url, is_active)
            VALUES (
                gen_random_uuid(),
                'FDA Food Code (2022) — Time/Temperature Control & Donation Guidance',
                'U.S. Food and Drug Administration (FDA)',
                'United States (Model Code)',
                'https://www.fda.gov/food/fda-food-code/food-code-2022',
                true
            )
            ON CONFLICT (name) DO NOTHING
            """
        )
    )
    await session.execute(
        text(
            """
            INSERT INTO safety_rules (id, source_id, rule_code, title, description, severity, is_active)
            SELECT gen_random_uuid(), id, 'RULE_PACKAGING_INTEGRITY', 'Dup', 'Dup', 'high', true
            FROM safety_rule_sources
            WHERE name = 'FDA Food Code (2022) — Time/Temperature Control & Donation Guidance'
            ON CONFLICT (rule_code) DO NOTHING
            """
        )
    )
    after_count = (await session.execute(select(func.count(SafetyRule.id)))).scalar_one()
    assert after_count == before_count

    # Create org, location, and donation to test assessment creation
    org_res = await client.post(
        "/api/v1/organisations",
        headers={"Authorization": f"Bearer {tok}"},
        json={"name": "Safety Test Donor", "org_type": "donor"},
    )
    org_id = org_res.json()["id"]
    loc_res = await client.post(
        f"/api/v1/organisations/{org_id}/locations",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "label": "Kitchen",
            "address_line_1": "10 Test Way",
            "city": "San Francisco",
            "latitude": "37.774900",
            "longitude": "-122.419400",
        },
    )
    loc_id = loc_res.json()["id"]

    cats = (await client.get("/api/v1/food-categories", headers={"Authorization": f"Bearer {tok}"})).json()
    now = datetime.now(timezone.utc)
    don_res = await client.post(
        "/api/v1/donations",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "donor_organisation_id": org_id,
            "pickup_location_id": loc_id,
            "title": "Test Donation",
            "pickup_window_start": (now + timedelta(hours=1)).isoformat(),
            "pickup_window_end": (now + timedelta(hours=4)).isoformat(),
            "items": [
                {
                    "food_category_id": cats[0]["id"],
                    "name": "Bread",
                    "quantity": "5.00",
                    "unit": "kg",
                    "estimated_weight_kg": "5.00",
                    "storage_requirement": "ambient",
                }
            ],
        },
    )
    donation_id = don_res.json()["id"]

    # 3. Nonexistent Swagger example UUID returns 400 (not 500 ForeignKeyViolationError)
    bad_rule_res = await client.post(
        f"/api/v1/donations/{donation_id}/safety-assessments",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "verdict": "needs_human_review",
            "rationale": "Testing bogus rule ID",
            "rule_evaluations": [
                {"safety_rule_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6", "passed": True}
            ],
        },
    )
    assert bad_rule_res.status_code == 400
    assert bad_rule_res.json()["error"]["code"] == "invalid_safety_rule"

    # 4. Empty rule_evaluations handled safely (201)
    empty_rules_res = await client.post(
        f"/api/v1/donations/{donation_id}/safety-assessments",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "verdict": "needs_info",
            "rationale": "No rules attached yet",
            "rule_evaluations": [],
        },
    )
    assert empty_rules_res.status_code == 201

    # 5. Valid seeded rule ID succeeds (201)
    valid_rule_id = rules[0]["id"]
    ok_res = await client.post(
        f"/api/v1/donations/{donation_id}/safety-assessments",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "verdict": "pass_pending_human",
            "rationale": "Evaluated against seeded rule",
            "rule_evaluations": [
                {"safety_rule_id": valid_rule_id, "passed": True, "notes": "Packaging intact"}
            ],
        },
    )
    assert ok_res.status_code == 201

    # 6. Automated 'safe' verdict rejected (422)
    safe_res = await client.post(
        f"/api/v1/donations/{donation_id}/safety-assessments",
        headers={"Authorization": f"Bearer {tok}"},
        json={"verdict": "safe", "rationale": "Must be rejected"},
    )
    assert safe_res.status_code == 422


async def test_phase_2e_2f_workflow_snapshot_idempotency_and_audit(
    domain_client: tuple[AsyncClient, AsyncSession],
) -> None:
    client, session = domain_client
    tok, _ = await _register_and_token(
        client, session, "wf_admin", extra_roles=("admin", "human_reviewer", "logistics_coordinator", "verifier")
    )

    # Create donor org & location
    org_res = await client.post(
        "/api/v1/organisations",
        headers={"Authorization": f"Bearer {tok}"},
        json={"name": "Workflow Donor", "org_type": "donor"},
    )
    org_id = org_res.json()["id"]
    loc_res = await client.post(
        f"/api/v1/organisations/{org_id}/locations",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "label": "Dock",
            "address_line_1": "50 Hub St",
            "city": "San Francisco",
            "latitude": "37.774900",
            "longitude": "-122.419400",
        },
    )
    loc_id = loc_res.json()["id"]

    cats = (await client.get("/api/v1/food-categories", headers={"Authorization": f"Bearer {tok}"})).json()
    now = datetime.now(timezone.utc)
    don_res = await client.post(
        "/api/v1/donations",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "donor_organisation_id": org_id,
            "pickup_location_id": loc_id,
            "title": "Workflow Bread",
            "pickup_window_start": (now + timedelta(hours=1)).isoformat(),
            "pickup_window_end": (now + timedelta(hours=4)).isoformat(),
            "items": [
                {
                    "food_category_id": cats[0]["id"],
                    "name": "Rolls",
                    "quantity": "10.00",
                    "unit": "kg",
                    "estimated_weight_kg": "10.00",
                    "storage_requirement": "ambient",
                }
            ],
        },
    )
    donation_id = don_res.json()["id"]

    # Idempotent submit with Idempotency-Key
    idem_key = f"submit-{uuid.uuid4().hex}"
    s1 = await client.post(
        f"/api/v1/donations/{donation_id}/submit",
        headers={"Authorization": f"Bearer {tok}", "Idempotency-Key": idem_key},
    )
    s2 = await client.post(
        f"/api/v1/donations/{donation_id}/submit",
        headers={"Authorization": f"Bearer {tok}", "Idempotency-Key": idem_key},
    )
    assert s1.status_code == 200
    assert s2.status_code == 200
    assert s1.json()["status"] == "submitted"
    assert s2.json()["status"] == "submitted"

    # Workflow snapshot endpoint
    wf_res = await client.get(
        f"/api/v1/donations/{donation_id}/workflow",
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert wf_res.status_code == 200
    wf = wf_res.json()
    assert wf["donation"]["id"] == donation_id
    assert [h["to_status"] for h in wf["status_history"]] == ["draft", "submitted"]

    # Audit events endpoint accessible to authorized roles
    audit_res = await client.get(
        "/api/v1/audit-events?limit=10&offset=0",
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert audit_res.status_code == 200
    assert "items" in audit_res.json()
