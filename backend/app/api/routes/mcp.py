"""Controlled MCP tool discovery and execution endpoints (Phase 10)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_current_user
from app.database.session import get_db
from app.mcp.tools import mcp_tool_registry

router = APIRouter(prefix="/mcp", tags=["MCP Tools"])


class McpExecuteRequest(BaseModel):
    arguments: dict[str, Any] = Field(default_factory=dict)


@router.get("/tools")
async def list_mcp_tools(
    current: AuthenticatedUser = Depends(get_current_user),
) -> list[dict[str, Any]]:
    """List registered FoodLoop AI MCP tools and input schemas."""
    _ = current
    return mcp_tool_registry.list_tools()


@router.post("/tools/{tool_name}/execute")
async def execute_mcp_tool(
    tool_name: str,
    payload: McpExecuteRequest,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Execute an authorised FoodLoop AI MCP tool with validated arguments."""
    return await mcp_tool_registry.execute_tool(
        tool_name,
        payload.arguments,
        db=db,
        current_user=current,
    )
