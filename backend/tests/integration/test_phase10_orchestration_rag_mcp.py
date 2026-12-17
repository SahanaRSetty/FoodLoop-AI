"""Integration tests for Phase 10 LangGraph orchestration, RAG, and MCP on foodloop_test."""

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
from app.database.models import (
    FoodCategory,
    NgoProfile,
    Role,
    SafetyAssessment,
    SafetyReview,
    TransportPartner,
    User,
    UserPlatformRole,
)
from app.database.session import get_db
from app.main import create_app
from app.rag.embeddings.provider import DeterministicTestEmbeddingProvider
from app.rag.ingestion.pipeline import ingest_document
from app.rag.retrieval.retriever import retrieve_passages
from app.schemas.rag import KnowledgeDocumentCreate

pytestmark = pytest.mark.integration


@pytest.fixture
async def p10_client() -> AsyncIterator[tuple[AsyncClient, AsyncSession]]:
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


async def _make_user(
    client: AsyncClient, session: AsyncSession, prefix: str, roles: tuple[str, ...] = ()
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
    for rname in roles:
        role = (await session.execute(select(Role).where(Role.name == rname))).scalar_one()
        session.add(UserPlatformRole(user_id=uid, role_id=role.id, is_active=True))
    await session.flush()
    tok, _, _ = create_access_token(uid, roles=["donor", *roles])
    return tok, uid


async def test_langgraph_orchestration_conditional_routing_pause_and_resume(
    p10_client: tuple[AsyncClient, AsyncSession],
) -> None:
    client, session = p10_client
    donor_tok, _ = await _make_user(client, session, "orch_donor")
    reviewer_tok, _ = await _make_user(
        client,
        session,
        "orch_rev",
        roles=("admin", "human_reviewer", "logistics_coordinator", "verifier"),
    )

    org_res = await client.post(
        "/api/v1/organisations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={"name": "Orch Bakery", "org_type": "donor"},
    )
    org_id = org_res.json()["id"]
    loc_res = await client.post(
        f"/api/v1/organisations/{org_id}/locations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={
            "label": "Main",
            "address_line_1": "10 Orch St",
            "city": "San Francisco",
            "latitude": "37.774900",
            "longitude": "-122.419400",
        },
    )
    loc_id = loc_res.json()["id"]

    cat = (await session.execute(select(FoodCategory).limit(1))).scalar_one()
    now = datetime.now(timezone.utc)
    don_res = await client.post(
        "/api/v1/donations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={
            "donor_organisation_id": org_id,
            "pickup_location_id": loc_id,
            "title": "Orch Surplus",
            "pickup_window_start": (now + timedelta(hours=2)).isoformat(),
            "pickup_window_end": (now + timedelta(hours=5)).isoformat(),
            "items": [
                {
                    "food_category_id": str(cat.id),
                    "name": "Loaves",
                    "quantity": "15.00",
                    "unit": "kg",
                    "estimated_weight_kg": "15.00",
                    "storage_requirement": "ambient",
                }
            ],
        },
    )
    donation_id = don_res.json()["id"]

    # 1. Start orchestration with stop_on_donor_clarification=True -> pauses at surplus_food_analysis
    o1 = await client.post(
        "/api/v1/orchestrations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={"donation_id": donation_id, "stop_on_donor_clarification": True},
    )
    assert o1.status_code == 201
    assert o1.json()["overall_status"] == "waiting_for_human"
    assert o1.json()["pending_human_actions"] == ["donor_clarification"]

    # 2. Submit & move to safety_pending, start orchestration -> pauses at human_safety_review
    await client.post(f"/api/v1/donations/{donation_id}/submit", headers={"Authorization": f"Bearer {donor_tok}"})
    await client.post(
        f"/api/v1/donations/{donation_id}/safety-submit",
        headers={"Authorization": f"Bearer {donor_tok}"},
    )
    o2 = await client.post(
        "/api/v1/orchestrations",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"donation_id": donation_id, "persist_safety_assessment": True},
    )
    assert o2.status_code == 201
    wf_id = o2.json()["workflow_id"]
    assert o2.json()["overall_status"] == "waiting_for_human"
    assert o2.json()["pending_human_actions"] == ["human_safety_review"]
    assess_id = o2.json()["agent_results"]["food_safety_compliance"]["output"]["recorded_assessment_id"]
    assert assess_id is not None

    # 3. Authorised human reviewer approves -> resume orchestration -> blocks at ngo_matching (no verified NGOs in range)
    rev_res = await client.post(
        f"/api/v1/safety-assessments/{assess_id}/reviews",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"decision": "approved", "rationale": "Human approved"},
    )
    assert rev_res.status_code == 201

    resumed = await client.post(
        f"/api/v1/orchestrations/{wf_id}/resume",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
        json={"note": "Safety approved"},
    )
    assert resumed.status_code == 200
    assert resumed.json()["current_stage"] == "ngo_matching"
    assert resumed.json()["overall_status"] == "blocked"

    # 4. Status retrieval and cancellation on a new workflow
    get_res = await client.get(
        f"/api/v1/orchestrations/{wf_id}",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
    )
    assert get_res.status_code == 200

    cancel_res = await client.post(
        f"/api/v1/orchestrations/{wf_id}/cancel",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["overall_status"] == "cancelled"


async def test_rag_ingestion_retrieval_citations_and_insufficient_evidence(
    p10_client: tuple[AsyncClient, AsyncSession],
) -> None:
    client, session = p10_client
    admin_tok, _ = await _make_user(client, session, "rag_admin", roles=("admin",))

    # Ingest document with deterministic test embedding provider
    emb_provider = DeterministicTestEmbeddingProvider(dim=384)
    doc = await ingest_document(
        session,
        KnowledgeDocumentCreate(
            title="FSSAI Surplus Food Sharing Guidance",
            source_name="FSSAI",
            source_url="https://fssai.gov.in/",
            jurisdiction="India",
            version="2023",
            raw_text="Surplus food sharing in India requires hygienic containers and donor traceability records.",
        ),
        embedding_provider=emb_provider,
    )
    assert doc.id is not None

    # Vector retrieval with mocked/deterministic embeddings
    citations, mode, emb_name, conf = await retrieve_passages(
        session,
        "India hygienic containers traceability",
        jurisdiction="India",
        embedding_provider=emb_provider,
    )
    assert mode == "vector_semantic"
    assert emb_name == "deterministic_hash"
    assert len(citations) >= 1
    assert citations[0].source_name == "FSSAI"
    assert citations[0].jurisdiction == "India"
    assert conf > 0

    # API query endpoint (lexical fallback when EMBEDDING_PROVIDER=unavailable)
    q_res = await client.post(
        "/api/v1/rag/query",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"query": "allergen packaging FDA", "top_k": 3, "use_llm": False},
    )
    assert q_res.status_code == 200
    body = q_res.json()
    assert body["insufficient_evidence"] is False
    assert len(body["citations"]) >= 1
    assert body["llm_used"] is False
    assert "human safety review remains mandatory" in body["safety_notice"].lower()

    # Query with no matching terms -> insufficient_evidence=True
    none_res = await client.post(
        "/api/v1/rag/query",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"query": "quantum aerospace propulsion", "top_k": 3},
    )
    assert none_res.status_code == 200
    assert none_res.json()["insufficient_evidence"] is True


async def test_mcp_tools_and_llm_status_endpoints(
    p10_client: tuple[AsyncClient, AsyncSession],
) -> None:
    client, session = p10_client
    donor_tok, _ = await _make_user(client, session, "mcp_donor")
    admin_tok, _ = await _make_user(client, session, "mcp_admin", roles=("admin",))

    # LLM runtime status
    llm_res = await client.get("/api/v1/llm/status", headers={"Authorization": f"Bearer {donor_tok}"})
    assert llm_res.status_code == 200
    assert "anthropic_api_key" not in llm_res.json()

    # List MCP tools
    tools_res = await client.get("/api/v1/mcp/tools", headers={"Authorization": f"Bearer {donor_tok}"})
    assert tools_res.status_code == 200
    assert len(tools_res.json()) == 7

    # Read-only tool execution
    rules_res = await client.post(
        "/api/v1/mcp/tools/get_food_safety_rules/execute",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={"arguments": {}},
    )
    assert rules_res.status_code == 200
    assert rules_res.json()["result"]["count"] >= 4

    # Permission enforcement: get_impact_summary requires admin/operator/reviewer/verifier
    forbidden_res = await client.post(
        "/api/v1/mcp/tools/get_impact_summary/execute",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={"arguments": {}},
    )
    assert forbidden_res.status_code == 403

    allowed_res = await client.post(
        "/api/v1/mcp/tools/get_impact_summary/execute",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"arguments": {}},
    )
    assert allowed_res.status_code == 200
