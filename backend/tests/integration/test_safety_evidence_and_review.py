"""Integration tests for donation-item safety metadata, FSSAI sources, evidence, and human review."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.database.models import AuditEvent, FoodCategory, Role, User, UserPlatformRole
from app.database.session import get_db
from app.main import create_app

pytestmark = pytest.mark.integration


@pytest.fixture
async def safety_client() -> AsyncIterator[tuple[AsyncClient, AsyncSession]]:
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


async def _register_and_login(
    client: AsyncClient, session: AsyncSession, email: str, full_name: str
) -> tuple[str, str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": full_name, "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201, reg.text
    user_id = reg.json()["id"]
    user_row = (await session.execute(select(User).where(User.id == uuid.UUID(user_id)))).scalar_one()
    user_row.email_verified = True
    await session.flush()

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert login.status_code == 200, login.text
    return user_id, login.json()["access_token"]


async def _grant_role(session: AsyncSession, user_id: str, role_name: str) -> None:
    role = (await session.execute(select(Role).where(Role.name == role_name))).scalar_one()
    session.add(UserPlatformRole(user_id=uuid.UUID(user_id), role_id=role.id, is_active=True))
    await session.flush()


@pytest.mark.asyncio
async def test_fssai_sources_item_safety_update_evidence_and_human_review(
    safety_client: tuple[AsyncClient, AsyncSession],
) -> None:
    client, session = safety_client
    suffix = uuid.uuid4().hex[:8]

    donor_id, donor_tok = await _register_and_login(client, session, f"donor-{suffix}@example.com", "Donor User")
    other_id, other_tok = await _register_and_login(client, session, f"other-{suffix}@example.com", "Other User")
    reviewer_id, reviewer_tok = await _register_and_login(
        client, session, f"reviewer-{suffix}@example.com", "Reviewer User"
    )
    await _grant_role(session, reviewer_id, "human_reviewer")
    await _grant_role(session, donor_id, "human_reviewer")  # Even with role, self-review must fail

    # 1. Verify FSSAI India rule sources & rules are seeded
    src_res = await client.get(
        "/api/v1/safety/rule-sources",
        headers={"Authorization": f"Bearer {donor_tok}"},
    )
    assert src_res.status_code == 200
    sources = src_res.json()
    india_sources = [s for s in sources if s.get("jurisdiction") == "India"]
    assert len(india_sources) >= 2
    assert any("Recovery and Distribution of Surplus Food" in s["name"] for s in india_sources)

    rules_res = await client.get(
        "/api/v1/safety/rules",
        headers={"Authorization": f"Bearer {donor_tok}"},
    )
    assert rules_res.status_code == 200
    rule_codes = {r["rule_code"] for r in rules_res.json()}
    assert "RULE_FSSAI_SURPLUS_SHELF_LIFE" in rule_codes
    assert "RULE_FSSAI_ALLERGEN_DISCLOSURE" in rule_codes

    # 2. Create donor org, location, and submitted donation (without safety fields initially)
    org_res = await client.post(
        "/api/v1/organisations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={"name": f"Bakery {suffix}", "org_type": "donor"},
    )
    assert org_res.status_code == 201
    org_id = org_res.json()["id"]

    loc_res = await client.post(
        f"/api/v1/organisations/{org_id}/locations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={
            "label": "Main Bakery",
            "address_line_1": "12 MG Road",
            "city": "Bengaluru",
            "country_code": "IN",
            "latitude": 12.9716,
            "longitude": 77.5946,
            "is_primary": True,
        },
    )
    assert loc_res.status_code == 201
    loc_id = loc_res.json()["id"]

    cat = (await session.execute(select(FoodCategory).limit(1))).scalar_one()
    now = datetime.now(timezone.utc)
    don_res = await client.post(
        "/api/v1/donations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={
            "donor_organisation_id": org_id,
            "pickup_location_id": loc_id,
            "title": "Evening Bakery Surplus",
            "pickup_window_start": (now + timedelta(hours=1)).isoformat(),
            "pickup_window_end": (now + timedelta(hours=3)).isoformat(),
            "items": [
                {
                    "food_category_id": str(cat.id),
                    "name": "Whole wheat loaves",
                    "quantity": 10,
                    "unit": "kg",
                    "estimated_weight_kg": 10,
                    "storage_requirement": "ambient",
                }
            ],
        },
    )
    assert don_res.status_code == 201
    donation_id = don_res.json()["id"]
    item_id = don_res.json()["items"][0]["id"]

    sub_res = await client.post(
        f"/api/v1/donations/{donation_id}/submit",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={"reason": "Ready for inspection"},
    )
    assert sub_res.status_code == 200

    # 3. Unauthorized user cannot edit item safety metadata
    unauth_patch = await client.patch(
        f"/api/v1/donations/{donation_id}/items/{item_id}",
        headers={"Authorization": f"Bearer {other_tok}"},
        json={"packaging_condition": "Sealed"},
    )
    assert unauth_patch.status_code == 403

    # 4. Invalid date ordering returns 422
    bad_dates = await client.patch(
        f"/api/v1/donations/{donation_id}/items/{item_id}",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={
            "prepared_at": (now + timedelta(hours=2)).isoformat(),
            "use_by_at": (now - timedelta(hours=1)).isoformat(),
        },
    )
    assert bad_dates.status_code == 422

    # 5. Valid item safety metadata update succeeds & records AuditEvent
    patch_res = await client.patch(
        f"/api/v1/donations/{donation_id}/items/{item_id}",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={
            "allergens": ["wheat", "gluten"],
            "packaging_condition": "Sealed food-grade crate",
            "prepared_at": (now - timedelta(hours=1)).isoformat(),
            "use_by_at": (now + timedelta(hours=12)).isoformat(),
        },
    )
    assert patch_res.status_code == 200
    updated_item = patch_res.json()["items"][0]
    assert updated_item["allergens"] == ["wheat", "gluten"]
    assert updated_item["packaging_condition"] == "Sealed food-grade crate"

    audit_rows = (
        await session.execute(
            select(AuditEvent).where(
                AuditEvent.entity_type == "donation_item",
                AuditEvent.entity_id == uuid.UUID(item_id),
                AuditEvent.action == "update_safety_metadata",
            )
        )
    ).scalars().all()
    assert len(audit_rows) == 1
    assert audit_rows[0].after_state["packaging_condition"] == "Sealed food-grade crate"

    # 6. Upload safety evidence and run food_safety_compliance agent with record_assessment=True
    ev_res = await client.post(
        f"/api/v1/donations/{donation_id}/safety-evidence",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={"evidence_type": "packaging_label", "summary": "Sealed bakery trays labeled with gluten allergen."},
    )
    assert ev_res.status_code == 201

    agent_res = await client.post(
        "/api/v1/agents/food_safety_compliance/execute",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={"input": {"donation_id": donation_id, "record_assessment": True}},
    )
    assert agent_res.status_code == 200
    agent_out = agent_res.json()["output"]
    assert agent_out["permitted_verdict"] == "pass_pending_human"
    assert agent_out["permitted_verdict"] != "safe"
    assessment_id = agent_out["recorded_assessment_id"]
    assert assessment_id is not None

    # Enriched assessment history includes rule evaluations and source citations
    hist_res = await client.get(
        f"/api/v1/donations/{donation_id}/safety-assessments",
        headers={"Authorization": f"Bearer {donor_tok}"},
    )
    assert hist_res.status_code == 200
    assert len(hist_res.json()[0]["rule_evaluations"]) >= 6

    # 7. Submit for human review
    safety_sub = await client.post(
        f"/api/v1/donations/{donation_id}/safety-submit",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={"reason": "Ready for reviewer"},
    )
    assert safety_sub.status_code == 200
    assert safety_sub.json()["status"] == "safety_pending"

    # 8. Self-review is blocked even if donor has human_reviewer role; non-reviewer is blocked
    self_rev = await client.post(
        f"/api/v1/safety-assessments/{assessment_id}/reviews",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={"decision": "approved", "rationale": "Self approval attempt"},
    )
    assert self_rev.status_code == 403

    other_rev = await client.post(
        f"/api/v1/safety-assessments/{assessment_id}/reviews",
        headers={"Authorization": f"Bearer {other_tok}"},
        json={"decision": "approved", "rationale": "No reviewer role"},
    )
    assert other_rev.status_code == 403

    # 9. Authorized human_reviewer can record needs_info, then approved
    needs_info_rev = await client.post(
        f"/api/v1/safety-assessments/{assessment_id}/reviews",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"decision": "needs_info", "rationale": "Checking label photo"},
    )
    assert needs_info_rev.status_code == 201

    approve_rev = await client.post(
        f"/api/v1/safety-assessments/{assessment_id}/reviews",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"decision": "approved", "rationale": "Verified packaging, allergens, and use-by date."},
    )
    assert approve_rev.status_code == 201

    final_don = await client.get(
        f"/api/v1/donations/{donation_id}",
        headers={"Authorization": f"Bearer {donor_tok}"},
    )
    assert final_don.status_code == 200
    assert final_don.json()["status"] == "approved"
