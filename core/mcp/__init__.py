"""MCP client side of the harness: sessions to `mcp-catalog` / `mcp-memory` and the proxies the loop uses."""

from core.mcp.client import MCPClient, ToolError

__all__ = ["MCPClient", "ToolError"]
