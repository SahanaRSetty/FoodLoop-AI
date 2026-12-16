"""MCP SDK server adapter exposing FoodLoop AI's controlled tool catalog."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from app.mcp.tools import mcp_tool_registry

mcp_server = FastMCP("foodloop-ai")


def get_mcp_server() -> FastMCP:
    """Return the configured FastMCP server adapter."""
    return mcp_server


__all__ = ["get_mcp_server", "mcp_server", "mcp_tool_registry"]
