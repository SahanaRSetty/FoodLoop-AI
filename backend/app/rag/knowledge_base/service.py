"""High-level RAG knowledge base query, citation assembly, and audit logging."""

from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.shared.llm import LLMGateway
from app.api.dependencies.auth import AuthenticatedUser
from app.core.config import get_settings
from app.database.models import AuditEvent, KnowledgeChunk, KnowledgeDocument
from app.rag.embeddings.provider import (
    EmbeddingProvider,
    get_embedding_provider,
    get_embedding_provider_status,
)
from app.rag.ingestion.pipeline import reembed_stale_documents
from app.rag.retrieval.retriever import retrieve_passages
from app.schemas.rag import (
    RagQueryRequest,
    RagQueryResponse,
    RagStatusResponse,
    ReembedResponse,
)


class _RagSynthesizedAnswer(BaseModel):
    summary: str


async def list_knowledge_documents(db: AsyncSession) -> list[KnowledgeDocument]:
    stmt = (
        select(KnowledgeDocument)
        .where(KnowledgeDocument.is_active.is_(True))
        .order_by(KnowledgeDocument.created_at.desc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def get_rag_status(
    db: AsyncSession,
    *,
    embedding_provider: EmbeddingProvider | None = None,
) -> RagStatusResponse:
    settings = get_settings()
    if embedding_provider is not None:
        status_info = {
            "provider": embedding_provider.provider_name,
            "model": embedding_provider.model_name,
            "dimension": embedding_provider.dimension,
            "available": embedding_provider.is_available,
            "status_message": embedding_provider.status_message,
        }
    else:
        status_info = get_embedding_provider_status()

    total_docs = int((await db.execute(select(func.count(KnowledgeDocument.id)))).scalar_one() or 0)
    active_docs = int(
        (
            await db.execute(
                select(func.count(KnowledgeDocument.id)).where(KnowledgeDocument.is_active.is_(True))
            )
        ).scalar_one()
        or 0
    )
    total_chunks = int(
        (
            await db.execute(
                select(func.count(KnowledgeChunk.id))
                .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
                .where(KnowledgeDocument.is_active.is_(True))
            )
        ).scalar_one()
        or 0
    )
    active_model = status_info["model"]
    if active_model:
        matching_chunks = int(
            (
                await db.execute(
                    select(func.count(KnowledgeChunk.id))
                    .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
                    .where(
                        KnowledgeDocument.is_active.is_(True),
                        KnowledgeChunk.embedding.is_not(None),
                        KnowledgeChunk.embedding_model == active_model,
                    )
                )
            ).scalar_one()
            or 0
        )
    else:
        matching_chunks = 0

    return RagStatusResponse(
        provider=str(status_info["provider"]),
        model=status_info["model"],
        dimension=int(status_info["dimension"]),
        available=bool(status_info["available"]),
        status_message=str(status_info["status_message"]),
        total_documents=total_docs,
        active_documents=active_docs,
        total_chunks=total_chunks,
        chunks_with_active_model=matching_chunks,
        stale_or_missing_chunks=max(0, total_chunks - matching_chunks),
        similarity_threshold=settings.rag_similarity_threshold,
    )


async def reembed_knowledge_base(
    db: AsyncSession,
    current_user: AuthenticatedUser,
    *,
    embedding_provider: EmbeddingProvider | None = None,
) -> ReembedResponse:
    result = await reembed_stale_documents(db, embedding_provider=embedding_provider)
    db.add(
        AuditEvent(
            entity_type="rag_embeddings",
            entity_id=current_user.user.id,
            action="rag_reembed_executed",
            actor_type="user",
            actor_user_id=current_user.user.id,
            after_state=result,
        )
    )
    await db.commit()
    return ReembedResponse(**result)


async def query_knowledge_base(
    db: AsyncSession,
    current_user: AuthenticatedUser,
    payload: RagQueryRequest,
    *,
    embedding_provider: EmbeddingProvider | None = None,
    llm_gateway: LLMGateway | None = None,
) -> RagQueryResponse:
    provider = embedding_provider or get_embedding_provider()
    citations, retrieval_mode, emb_name, confidence = await retrieve_passages(
        db,
        payload.query,
        jurisdiction=payload.jurisdiction,
        source_name=payload.source_name,
        top_k=payload.top_k,
        similarity_threshold=payload.similarity_threshold,
        hybrid_ranking=payload.hybrid_ranking,
        embedding_provider=provider,
    )
    insufficient = len(citations) == 0 or (retrieval_mode == "lexical_fallback" and confidence < 0.15)

    db.add(
        AuditEvent(
            entity_type="rag_retrieval",
            entity_id=current_user.user.id,
            action="rag_query_executed",
            actor_type="user",
            actor_user_id=current_user.user.id,
            after_state={
                "retrieval_mode": retrieval_mode,
                "embedding_provider": emb_name,
                "embedding_model": provider.model_name,
                "citation_count": len(citations),
                "confidence": confidence,
                "insufficient_evidence": insufficient,
            },
        )
    )
    await db.commit()

    if insufficient:
        return RagQueryResponse(
            query=payload.query,
            retrieval_mode=retrieval_mode,  # type: ignore[arg-type]
            embedding_provider=emb_name,
            embedding_model=provider.model_name,
            confidence=confidence,
            insufficient_evidence=True,
            citations=citations,
            answer=(
                "Insufficient authoritative food-safety evidence was found in the knowledge base "
                "to answer this query. Please consult a human food-safety reviewer or ingest "
                "relevant jurisdiction-specific documentation."
            ),
            llm_used=False,
        )

    llm_used = False
    if payload.use_llm:
        gateway = llm_gateway or LLMGateway()
        context_text = "\n\n".join(
            f"[{i}] {c.title} ({c.source_name}, {c.jurisdiction or 'N/A'}): {c.passage}"
            for i, c in enumerate(citations, start=1)
        )
        llm_res = await gateway.generate_structured(
            system_prompt=(
                "Summarize ONLY the retrieved food-safety passages with citations. "
                "Never invent numeric thresholds, never certify food as safe, and preserve jurisdiction."
            ),
            user_prompt=f"Query: {payload.query}\n\nPassages:\n{context_text}\n\nRespond as JSON: {{\"summary\": \"...\"}}",
            response_model=_RagSynthesizedAnswer,
            requested_mode="llm_assisted",
        )
        if llm_res.used_llm and llm_res.parsed_output is not None:
            llm_used = True
            answer = llm_res.parsed_output.summary
        else:
            answer = _deterministic_citation_answer(citations)
    else:
        answer = _deterministic_citation_answer(citations)

    return RagQueryResponse(
        query=payload.query,
        retrieval_mode=retrieval_mode,  # type: ignore[arg-type]
        embedding_provider=emb_name,
        embedding_model=provider.model_name,
        confidence=confidence,
        insufficient_evidence=False,
        citations=citations,
        answer=answer,
        llm_used=llm_used,
    )


def _deterministic_citation_answer(citations: list) -> str:
    lines = ["Retrieved authoritative guidance (cite-only deterministic summary):"]
    for idx, c in enumerate(citations, start=1):
        lines.append(
            f"[{idx}] {c.source_name} ({c.jurisdiction or 'Unspecified jurisdiction'}): {c.passage}"
        )
    return "\n".join(lines)
