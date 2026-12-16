"""High-level RAG knowledge base query, citation assembly, and audit logging."""

from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.shared.llm import LLMGateway
from app.api.dependencies.auth import AuthenticatedUser
from app.database.models import AuditEvent, KnowledgeDocument
from app.rag.embeddings.provider import EmbeddingProvider
from app.rag.retrieval.retriever import retrieve_passages
from app.schemas.rag import RagQueryRequest, RagQueryResponse


class _RagSynthesizedAnswer(BaseModel):
    summary: str


async def list_knowledge_documents(db: AsyncSession) -> list[KnowledgeDocument]:
    stmt = (
        select(KnowledgeDocument)
        .where(KnowledgeDocument.is_active.is_(True))
        .order_by(KnowledgeDocument.created_at.desc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def query_knowledge_base(
    db: AsyncSession,
    current_user: AuthenticatedUser,
    payload: RagQueryRequest,
    *,
    embedding_provider: EmbeddingProvider | None = None,
    llm_gateway: LLMGateway | None = None,
) -> RagQueryResponse:
    citations, retrieval_mode, emb_name, confidence = await retrieve_passages(
        db,
        payload.query,
        jurisdiction=payload.jurisdiction,
        top_k=payload.top_k,
        embedding_provider=embedding_provider,
    )
    insufficient = len(citations) == 0 or confidence < 0.15

    db.add(
        AuditEvent(
            entity_type="rag_retrieval",
            entity_id=current_user.user.id,
            action="rag_query_executed",
            actor_type="user",
            actor_user_id=current_user.user.id,
            after_state={
                "retrieval_mode": retrieval_mode,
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
