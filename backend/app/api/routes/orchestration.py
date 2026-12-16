"""LangGraph orchestration and LLM runtime status endpoints (Phase 10)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.orchestrator import (
    cancel_orchestration,
    get_orchestration,
    resume_orchestration,
    start_orchestration,
)
from app.agents.orchestrator.state import (
    OrchestrationResult,
    OrchestrationResumeRequest,
    OrchestrationStartRequest,
)
from app.agents.shared.llm import get_llm_runtime_status
from app.api.dependencies.auth import AuthenticatedUser, get_current_user
from app.database.session import get_db

router = APIRouter(tags=["AI Orchestration & LLM"])


@router.get("/llm/status")
async def read_llm_status(
    current: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    """Return non-secret LLM and embedding runtime status."""
    _ = current
    return get_llm_runtime_status()


@router.post("/orchestrations", response_model=OrchestrationResult, status_code=status.HTTP_201_CREATED)
async def create_orchestration(
    payload: OrchestrationStartRequest,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrchestrationResult:
    """Start a LangGraph multi-agent workflow for a donation."""
    return await start_orchestration(db, current, payload)


@router.get("/orchestrations/{workflow_id}", response_model=OrchestrationResult)
async def read_orchestration(
    workflow_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrchestrationResult:
    """Get orchestration status, stage, and agent results."""
    return await get_orchestration(db, current, workflow_id)


@router.post("/orchestrations/{workflow_id}/resume", response_model=OrchestrationResult)
async def resume_workflow(
    workflow_id: uuid.UUID,
    payload: OrchestrationResumeRequest | None = None,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrchestrationResult:
    """Resume an orchestration workflow after an authorised human decision."""
    return await resume_orchestration(
        db,
        current,
        workflow_id,
        payload or OrchestrationResumeRequest(),
    )


@router.post("/orchestrations/{workflow_id}/cancel", response_model=OrchestrationResult)
async def cancel_workflow(
    workflow_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrchestrationResult:
    """Cancel an active or waiting orchestration workflow."""
    return await cancel_orchestration(db, current, workflow_id)
