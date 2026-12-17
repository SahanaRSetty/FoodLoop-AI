"""RAG document cleaning, chunking, and idempotent pgvector ingestion pipeline."""

from __future__ import annotations

import hashlib
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.database.models import KnowledgeChunk, KnowledgeDocument
from app.rag.embeddings.provider import EmbeddingProvider, get_embedding_provider
from app.schemas.rag import KnowledgeDocumentCreate


def clean_text(raw_text: str) -> str:
    """Normalize whitespace and strip control characters."""
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_text(text: str, *, chunk_size: int = 600, chunk_overlap: int = 80) -> list[str]:
    """Split cleaned text into overlapping character-bounded chunks on word boundaries."""
    cleaned = clean_text(text)
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    step_back = min(chunk_overlap, chunk_size // 3)
    while start < len(cleaned):
        end = min(len(cleaned), start + chunk_size)
        if end < len(cleaned):
            space_idx = cleaned.rfind(" ", start, end)
            if space_idx > start + (chunk_size // 2):
                end = space_idx
        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(cleaned):
            break
        start = max(end - step_back, start + 1)
    return chunks


async def ingest_document(
    db: AsyncSession,
    payload: KnowledgeDocumentCreate,
    *,
    embedding_provider: EmbeddingProvider | None = None,
) -> KnowledgeDocument:
    """Ingest a document idempotently, chunk it, and store embeddings when available."""
    settings = get_settings()
    cleaned = clean_text(payload.raw_text)
    content_hash = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()

    existing = (
        await db.execute(select(KnowledgeDocument).where(KnowledgeDocument.content_hash == content_hash))
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    doc = KnowledgeDocument(
        title=payload.title.strip(),
        source_name=payload.source_name.strip(),
        source_url=payload.source_url,
        jurisdiction=payload.jurisdiction,
        document_type=payload.document_type,
        publication_date=payload.publication_date,
        version=payload.version,
        is_active=True,
        raw_text=cleaned,
        content_hash=content_hash,
    )
    db.add(doc)
    await db.flush()

    chunks = chunk_text(
        cleaned,
        chunk_size=settings.rag_chunk_size,
        chunk_overlap=settings.rag_chunk_overlap,
    )
    provider = embedding_provider or get_embedding_provider()
    vectors = await provider.embed_documents(chunks) if (provider.is_available and chunks) else None
    if vectors is not None and len(vectors) != len(chunks):
        vectors = None

    for idx, content in enumerate(chunks):
        vec = vectors[idx] if vectors is not None else None
        if vec is not None and len(vec) != settings.embedding_dim:
            raise ValueError(
                f"Embedding dimension mismatch: expected {settings.embedding_dim}, got {len(vec)}"
            )
        db.add(
            KnowledgeChunk(
                document_id=doc.id,
                chunk_index=idx,
                content=content,
                token_estimate=len(content.split()),
                embedding=vec,
                embedding_model=provider.model_name if vec is not None else None,
                chunk_metadata={
                    "title": doc.title,
                    "source_name": doc.source_name,
                    "source_url": doc.source_url,
                    "jurisdiction": doc.jurisdiction,
                    "version": doc.version,
                },
            )
        )

    await db.commit()
    await db.refresh(doc)
    return doc


async def reembed_stale_documents(
    db: AsyncSession,
    *,
    embedding_provider: EmbeddingProvider | None = None,
    batch_size: int | None = None,
) -> dict[str, object]:
    """Re-embed active knowledge chunks that lack embeddings or use a different model."""
    settings = get_settings()
    provider = embedding_provider or get_embedding_provider()
    if not provider.is_available or not provider.model_name:
        return {
            "provider": provider.provider_name,
            "model": provider.model_name,
            "documents_processed": 0,
            "chunks_reembedded": 0,
            "chunks_failed": 0,
            "status_message": provider.status_message,
        }

    stmt = (
        select(KnowledgeChunk)
        .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
        .where(
            KnowledgeDocument.is_active.is_(True),
            (KnowledgeChunk.embedding.is_(None)) | (KnowledgeChunk.embedding_model != provider.model_name),
        )
        .order_by(KnowledgeChunk.document_id, KnowledgeChunk.chunk_index)
    )
    stale_chunks = list((await db.execute(stmt)).scalars().all())
    if not stale_chunks:
        return {
            "provider": provider.provider_name,
            "model": provider.model_name,
            "documents_processed": 0,
            "chunks_reembedded": 0,
            "chunks_failed": 0,
            "status_message": "All active knowledge chunks already match the active embedding model.",
        }

    effective_batch = max(1, batch_size or settings.embedding_batch_size)
    doc_ids = set()
    chunks_reembedded = 0
    chunks_failed = 0

    for start in range(0, len(stale_chunks), effective_batch):
        batch = stale_chunks[start : start + effective_batch]
        texts = [c.content for c in batch]
        vectors = await provider.embed_documents(texts)
        if not vectors or len(vectors) != len(batch):
            chunks_failed += len(batch)
            continue
        for chunk, vec in zip(batch, vectors, strict=True):
            if len(vec) != settings.embedding_dim:
                chunks_failed += 1
                continue
            chunk.embedding = vec
            chunk.embedding_model = provider.model_name
            doc_ids.add(chunk.document_id)
            chunks_reembedded += 1

    await db.commit()
    return {
        "provider": provider.provider_name,
        "model": provider.model_name,
        "documents_processed": len(doc_ids),
        "chunks_reembedded": chunks_reembedded,
        "chunks_failed": chunks_failed,
        "status_message": f"Re-embedded {chunks_reembedded} chunk(s) using {provider.model_name}.",
    }
