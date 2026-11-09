"""MCP servers of the harness (C.3): `catalog` wraps BTC's business mock tools, `memory` wraps long-term memory.

Each server is a FastMCP app (`mcp` SDK 1.x) run over stdio by the harness (`core/mcp/client.py`) or by
any MCP client (`uv run mcp dev mcp_servers/catalog/server.py` for the inspector).
"""
