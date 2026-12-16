"""Semantic (pgvector) and lexical-fallback retrieval for FoodLoop AI RAG."""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import KnowledgeChunk, KnowledgeDocument
from app.rag.embeddings.provider import EmbeddingProvider, get_embedding_provider
from app.schemas.rag import RetrievedCitation

_STOPWORDS = frozenset({"the", "a", "an", "and", "or", "for", "of", "to", "in", "is", "are", "with", "on", "by"})


def _tokenize(text: str) -> set[str]:
    return {
        tok
        for tok in re.findall(r"[a-z0-9]+", text.lower())
        if len(tok) >= 2 and tok not in _STOPWORDS
    }


async def retrieve_passages(
    db: AsyncSession,
    query: str,
    *,
    jurisdiction: str | None = None,
    top_k: int = 5,
    embedding_provider: EmbeddingProvider | None = None,
) -> tuple[list[RetrievedCitation], str, str, float]:
    """Retrieve relevant chunks with citations.

    Returns: (citations, retrieval_mode, embedding_provider_name, confidence)
    """
    provider = embedding_provider or get_embedding_provider()
    query_vec = None
    if provider.is_available:
        vecs = await provider.embed_texts([query])
        if vecs:
            query_vec = vecs[0]

    # Try pgvector cosine distance retrieval if query_vec is available and chunks have embeddings
    if query_vec is not None:
        dist_expr = KnowledgeChunk.embedding.cosine_distance(query_vec)
        stmt = (
            select(KnowledgeChunk, KnowledgeDocument, dist_expr.label("distance"))
            .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
            .where(
                KnowledgeDocument.is_active.is_(True),
                KnowledgeChunk.embedding.is_not(None),
            )
        )
        if jurisdiction:
            stmt = stmt.where(KnowledgeDocument.jurisdiction.ilike(f"%{jurisdiction.strip()}%"))
        stmt = stmt.order_by(dist_expr).limit(top_k)
        rows = (await db.execute(stmt)).all()
        if rows:
            citations: list[RetrievedCitation] = []
            for chunk, doc, distance in rows:
                score = max(0.0, min(1.0, round(1.0 - float(distance), 4)))
                if score > 0.0:
                    citations.append(
                        RetrievedCitation(
                            document_id=doc.id,
                            chunk_id=chunk.id,
                            chunk_index=chunk.chunk_index,
                            title=doc.title,
                            source_name=doc.source_name,
                            source_url=doc.source_url,
                            jurisdiction=doc.jurisdiction,
                            version=doc.version,
                            passage=chunk.content,
                            relevance_score=score,
                        )
                    )
            top_conf = citations[0].relevance_score if citations else 0.0
            return citations, "vector_semantic", provider.provider_name, top_conf

    # Clearly disclosed lexical fallback when embeddings are unavailable or unindexed
    stmt_lex = (
        select(KnowledgeChunk, KnowledgeDocument)
        .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
        .where(KnowledgeDocument.is_active.is_(True))
    )
    if jurisdiction:
        stmt_lex = stmt_lex.where(KnowledgeDocument.jurisdiction.ilike(f"%{jurisdiction.strip()}%"))

    all_rows = (await db.execute(stmt_lex)).all()
    q_tokens = _tokenize(query)
    scored: list[tuple[float, KnowledgeChunk, KnowledgeDocument]] = []
    for chunk, doc in all_rows:
        c_tokens = _tokenize(f"{doc.title} {doc.source_name} {chunk.content}")
        if not q_tokens or not c_tokens:
            continue
        overlap = len(q_tokens & c_tokens)
        if overlap > 0:
            score = round(min(1.0, overlap / len(q_tokens)), 4)
            scored.append((score, chunk, doc))

    scored.sort(key=lambda item: item[0], reverse=True)
    top_rows = scored[:top_k]
    citations = [
        RetrievedCitation(
            document_id=doc.id,
            chunk_id=chunk.id,
            chunk_index=chunk.chunk_index,
            title=doc.title,
            source_name=doc.source_name,
            source_url=doc.source_url,
            jurisdiction=doc.jurisdiction,
            version=doc.version,
            passage=chunk.content,
            relevance_score=score,
        )
        for score, chunk, doc in top_rows
    ]
    top_conf = citations[0].relevance_score if citations else 0.0
    return citations, "lexical_fallback", provider.provider_name, top_conf
