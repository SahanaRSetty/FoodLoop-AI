"""RAG knowledge base document management and retrieval endpoints (Phase 10)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_current_user, require_roles
from app.database.session import get_db
from app.rag.ingestion.pipeline import ingest_document
from app.rag.knowledge_base.service import list_knowledge_documents, query_knowledge_base
from app.schemas.rag import (
    KnowledgeDocumentCreate,
    KnowledgeDocumentResponse,
    RagQueryRequest,
    RagQueryResponse,
)

router = APIRouter(prefix="/rag", tags=["RAG Knowledge Base"])


@router.get("/documents", response_model=list[KnowledgeDocumentResponse])
async def get_documents(
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[KnowledgeDocumentResponse]:
    """List active knowledge base documents."""
    _ = current
    rows = await list_knowledge_documents(db)
    return [KnowledgeDocumentResponse.model_validate(r) for r in rows]


@router.post("/documents", response_model=KnowledgeDocumentResponse, status_code=status.HTTP_201_CREATED)
async def create_document(
    payload: KnowledgeDocumentCreate,
    current: AuthenticatedUser = Depends(require_roles("admin", "operator", "human_reviewer")),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeDocumentResponse:
    """Ingest, clean, chunk, and optionally embed a knowledge base document."""
    _ = current
    doc = await ingest_document(db, payload)
    return KnowledgeDocumentResponse.model_validate(doc)


@router.post("/query", response_model=RagQueryResponse)
async def query_rag(
    payload: RagQueryRequest,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RagQueryResponse:
    """Retrieve relevant food-safety passages with source citations."""
    return await query_knowledge_base(db, current, payload)
