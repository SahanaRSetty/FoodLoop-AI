"""Agent discovery and execution endpoints (Phase 9)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.registry import agent_registry, get_execution_result
from app.agents.schemas import (
    AgentExecutionRequest,
    AgentExecutionResult,
    AgentMetadata,
)
from app.api.dependencies.auth import AuthenticatedUser, get_current_user
from app.database.session import get_db

router = APIRouter(prefix="/agents", tags=["AI Agents"])


@router.get("", response_model=list[AgentMetadata])
async def list_agents(
    current: AuthenticatedUser = Depends(get_current_user),
) -> list[AgentMetadata]:
    """List all seven registered FoodLoop AI agents and their capabilities."""
    return agent_registry.list_metadata()


@router.get("/executions/{execution_id}", response_model=AgentExecutionResult[Any])
async def read_agent_execution(
    execution_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
) -> AgentExecutionResult[Any]:
    """Retrieve a stored agent execution result."""
    return await get_execution_result(execution_id, current)


@router.get("/{agent_id}", response_model=AgentMetadata)
async def get_agent_detail(
    agent_id: str,
    current: AuthenticatedUser = Depends(get_current_user),
) -> AgentMetadata:
    """Get metadata, tools, and input/output schemas for a specific agent."""
    return agent_registry.get(agent_id).metadata()


@router.post("/{agent_id}/execute", response_model=AgentExecutionResult[Any])
async def execute_agent(
    agent_id: str,
    payload: AgentExecutionRequest,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AgentExecutionResult[Any]:
    """Execute an agent with validated input in deterministic (or future LLM-assisted) mode."""
    return await agent_registry.execute(
        agent_id,
        raw_input=payload.input,
        execution_mode=payload.execution_mode,
        db=db,
        current_user=current,
    )
