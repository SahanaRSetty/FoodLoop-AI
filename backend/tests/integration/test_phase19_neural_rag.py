"""Integration tests for Phase 19 neural RAG embeddings, pgvector retrieval, and re-embedding on foodloop_test."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.security import create_access_token
from app.database.models import Role, User, UserPlatformRole
from app.database.session import get_db
from app.main import create_app
from app.rag.embeddings.provider import DeterministicTestEmbeddingProvider
from app.rag.ingestion.pipeline import ingest_document
from app.schemas.rag import KnowledgeDocumentCreate

pytestmark = pytest.mark.integration


@pytest.fixture
async def p19_client() -> AsyncIterator[tuple[AsyncClient, AsyncSession]]:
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
) -> str:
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
        existing_role = (
            await session.execute(
                select(UserPlatformRole).where(
                    UserPlatformRole.user_id == uid,
                    UserPlatformRole.role_id == role.id,
                )
            )
        ).scalar_one_or_none()
        if existing_role is None:
            session.add(UserPlatformRole(user_id=uid, role_id=role.id, is_active=True))
    await session.commit()
    token, _, _ = create_access_token(str(uid), roles=list(roles))
    return token


async def test_phase19_neural_rag_end_to_end_and_reembed(
    p19_client: tuple[AsyncClient, AsyncSession],
) -> None:
    client, session = p19_client
    admin_tok = await _make_user(client, session, "p19_admin", roles=("admin",))
    donor_tok = await _make_user(client, session, "p19_donor", roles=("donor",))

    # 1. Verify status reports active neural provider
    status_res = await client.get(
        "/api/v1/rag/status",
        headers={"Authorization": f"Bearer {donor_tok}"},
    )
    assert status_res.status_code == 200
    status_body = status_res.json()
    assert status_body["provider"] == "neural_onnx"
    assert status_body["model"] == "sentence-transformers/all-MiniLM-L6-v2"
    assert status_body["dimension"] == 384
    assert status_body["available"] is True

    # 2. Ingest authoritative guidance using the real neural provider via API
    doc_res = await client.post(
        "/api/v1/rag/documents",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "title": "FSSAI Chilled Dairy Transport Standard",
            "source_name": "FSSAI",
            "source_url": "https://fssai.gov.in/",
            "jurisdiction": "India",
            "version": "2024",
            "raw_text": (
                "Perishable milk and dairy products require continuous cold storage "
                "during vehicle transport and hygienic sealed containers."
            ),
        },
    )
    assert doc_res.status_code == 201

    # 3. Paraphrased semantic query retrieves the document via pgvector
    q_res = await client.post(
        "/api/v1/rag/query",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={
            "query": "refrigerated milk cold chain",
            "jurisdiction": "India",
            "source_name": "FSSAI",
            "top_k": 3,
            "use_llm": False,
        },
    )
    assert q_res.status_code == 200
    q_body = q_res.json()
    assert q_body["retrieval_mode"] == "vector_semantic"
    assert q_body["embedding_provider"] == "neural_onnx"
    assert q_body["embedding_model"] == "sentence-transformers/all-MiniLM-L6-v2"
    assert q_body["insufficient_evidence"] is False
    assert len(q_body["citations"]) >= 1
    assert q_body["citations"][0]["source_name"] == "FSSAI"
    assert q_body["citations"][0]["jurisdiction"] == "India"
    assert "human safety review remains mandatory" in q_body["safety_notice"].lower()

    # 4. Unrelated query returns insufficient_evidence=True
    unrel_res = await client.post(
        "/api/v1/rag/query",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={"query": "quantum orbital rocket propulsion fuel", "top_k": 3},
    )
    assert unrel_res.status_code == 200
    assert unrel_res.json()["insufficient_evidence"] is True

    # 5. Stale deterministic embeddings are detected and re-embedded safely
    await ingest_document(
        session,
        KnowledgeDocumentCreate(
            title="Legacy Bakery Allergen Packaging Note",
            source_name="FDA",
            jurisdiction="US",
            version="2023",
            raw_text="Baked goods donated in bulk must declare wheat, gluten, and nut allergens clearly.",
        ),
        embedding_provider=DeterministicTestEmbeddingProvider(dim=384),
    )

    stale_status = (
        await client.get("/api/v1/rag/status", headers={"Authorization": f"Bearer {admin_tok}"})
    ).json()
    assert stale_status["stale_or_missing_chunks"] >= 1

    # Donor cannot trigger reembed (RBAC enforced)
    forbidden = await client.post(
        "/api/v1/rag/reembed",
        headers={"Authorization": f"Bearer {donor_tok}"},
    )
    assert forbidden.status_code == 403

    # Admin re-embeds stale chunks
    reembed_res = await client.post(
        "/api/v1/rag/reembed",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert reembed_res.status_code == 200
    reembed_body = reembed_res.json()
    assert reembed_body["chunks_reembedded"] >= 1
    assert reembed_body["chunks_failed"] == 0
    assert reembed_body["model"] == "sentence-transformers/all-MiniLM-L6-v2"
