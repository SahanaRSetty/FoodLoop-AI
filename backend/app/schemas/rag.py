"""Pydantic schemas for RAG document ingestion, chunking, retrieval, and cited answers."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class KnowledgeDocumentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    source_name: str = Field(min_length=1, max_length=200)
    source_url: str | None = Field(default=None, max_length=500)
    jurisdiction: str | None = Field(default=None, max_length=100)
    document_type: str = Field(default="food_safety_guidance", min_length=1, max_length=64)
    publication_date: date | None = None
    version: str | None = Field(default=None, max_length=64)
    raw_text: str = Field(min_length=1)


class KnowledgeDocumentResponse(ORMModel):
    id: uuid.UUID
    title: str
    source_name: str
    source_url: str | None
    jurisdiction: str | None
    document_type: str
    publication_date: date | None
    retrieval_timestamp: datetime
    version: str | None
    is_active: bool
    content_hash: str
    created_at: datetime


class RetrievedCitation(BaseModel):
    document_id: uuid.UUID
    chunk_id: uuid.UUID
    chunk_index: int
    title: str
    source_name: str
    source_url: str | None
    jurisdiction: str | None
    version: str | None
    passage: str
    relevance_score: float = Field(ge=0.0, le=1.0)
    embedding_model: str | None = None


class RagQueryRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    jurisdiction: str | None = Field(default=None, max_length=100)
    source_name: str | None = Field(default=None, max_length=200)
    top_k: int = Field(default=5, ge=1, le=20)
    similarity_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    hybrid_ranking: bool = True
    use_llm: bool = False


class RagQueryResponse(BaseModel):
    query: str
    retrieval_mode: Literal["vector_semantic", "lexical_fallback"]
    embedding_provider: str
    embedding_model: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    insufficient_evidence: bool
    citations: list[RetrievedCitation]
    answer: str
    llm_used: bool = False
    safety_notice: str = (
        "Retrieved guidance is informational only. No AI agent, LLM, or RAG response may "
        "independently certify food as safe; human safety review remains mandatory."
    )


class RagStatusResponse(BaseModel):
    provider: str
    model: str | None
    dimension: int
    available: bool
    status_message: str
    total_documents: int
    active_documents: int
    total_chunks: int
    chunks_with_active_model: int
    stale_or_missing_chunks: int
    similarity_threshold: float


class ReembedResponse(BaseModel):
    provider: str
    model: str | None
    documents_processed: int
    chunks_reembedded: int
    chunks_failed: int
    status_message: str
