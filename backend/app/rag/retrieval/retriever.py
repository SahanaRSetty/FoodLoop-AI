"""Semantic (pgvector) and lexical-fallback retrieval for FoodLoop AI RAG."""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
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


def _dedupe_key(content: str) -> str:
    return re.sub(r"\s+", " ", content.strip().lower())[:180]


async def retrieve_passages(
    db: AsyncSession,
    query: str,
    *,
    jurisdiction: str | None = None,
    source_name: str | None = None,
    top_k: int = 5,
    similarity_threshold: float | None = None,
    hybrid_ranking: bool = True,
    embedding_provider: EmbeddingProvider | None = None,
) -> tuple[list[RetrievedCitation], str, str, float]:
    """Retrieve relevant chunks with citations.

    Returns: (citations, retrieval_mode, embedding_provider_name, confidence)
    """
    settings = get_settings()
    provider = embedding_provider or get_embedding_provider()
    threshold = settings.rag_similarity_threshold if similarity_threshold is None else similarity_threshold
    q_tokens = _tokenize(query)

    query_vec = await provider.embed_query(query) if provider.is_available else None

    # Try pgvector cosine distance retrieval if query_vec is available and chunks match the active model
    if query_vec is not None and len(query_vec) == settings.embedding_dim and provider.model_name:
        dist_expr = KnowledgeChunk.embedding.cosine_distance(query_vec)
        stmt = (
            select(KnowledgeChunk, KnowledgeDocument, dist_expr.label("distance"))
            .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
            .where(
                KnowledgeDocument.is_active.is_(True),
                KnowledgeChunk.embedding.is_not(None),
                KnowledgeChunk.embedding_model == provider.model_name,
            )
        )
        if jurisdiction:
            stmt = stmt.where(KnowledgeDocument.jurisdiction.ilike(f"%{jurisdiction.strip()}%"))
        if source_name:
            stmt = stmt.where(KnowledgeDocument.source_name.ilike(f"%{source_name.strip()}%"))
        candidate_limit = max(top_k * 3, 15)
        stmt = stmt.order_by(dist_expr).limit(candidate_limit)
        rows = (await db.execute(stmt)).all()
        if rows:
            w_sem = settings.rag_hybrid_weight_semantic
            ranked: list[tuple[float, KnowledgeChunk, KnowledgeDocument]] = []
            seen_keys: set[str] = set()
            for chunk, doc, distance in rows:
                sem_score = max(0.0, min(1.0, 1.0 - float(distance)))
                if sem_score < threshold:
                    continue
                key = _dedupe_key(chunk.content)
                if key in seen_keys:
                    continue
                seen_keys.add(key)

                if hybrid_ranking and q_tokens:
                    c_tokens = _tokenize(f"{doc.title} {doc.source_name} {chunk.content}")
                    lex_score = (len(q_tokens & c_tokens) / len(q_tokens)) if c_tokens else 0.0
                    score = round(min(1.0, (w_sem * sem_score) + ((1.0 - w_sem) * lex_score)), 4)
                else:
                    score = round(sem_score, 4)

                if score > 0.0:
                    ranked.append((score, chunk, doc))

            ranked.sort(key=lambda item: item[0], reverse=True)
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
                    embedding_model=chunk.embedding_model,
                )
                for score, chunk, doc in ranked[:top_k]
            ]
            top_conf = citations[0].relevance_score if citations else 0.0
            return citations, "vector_semantic", provider.provider_name, top_conf

    # Clearly disclosed lexical fallback when embeddings are unavailable or unindexed for the active model
    stmt_lex = (
        select(KnowledgeChunk, KnowledgeDocument)
        .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
        .where(KnowledgeDocument.is_active.is_(True))
    )
    if jurisdiction:
        stmt_lex = stmt_lex.where(KnowledgeDocument.jurisdiction.ilike(f"%{jurisdiction.strip()}%"))
    if source_name:
        stmt_lex = stmt_lex.where(KnowledgeDocument.source_name.ilike(f"%{source_name.strip()}%"))

    all_rows = (await db.execute(stmt_lex)).all()
    scored: list[tuple[float, KnowledgeChunk, KnowledgeDocument]] = []
    seen_lex: set[str] = set()
    for chunk, doc in all_rows:
        c_tokens = _tokenize(f"{doc.title} {doc.source_name} {chunk.content}")
        if not q_tokens or not c_tokens:
            continue
        overlap = len(q_tokens & c_tokens)
        if overlap > 0:
            key = _dedupe_key(chunk.content)
            if key in seen_lex:
                continue
            seen_lex.add(key)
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
            embedding_model=chunk.embedding_model,
        )
        for score, chunk, doc in top_rows
    ]
    top_conf = citations[0].relevance_score if citations else 0.0
    return citations, "lexical_fallback", provider.provider_name, top_conf
