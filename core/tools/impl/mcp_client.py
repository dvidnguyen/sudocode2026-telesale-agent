from __future__ import annotations

import json
import os
import sys
from contextlib import AsyncExitStack
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class MCPTools:
    def __init__(self, module: str):
        self.module = module
        self.stack = AsyncExitStack()
        self.session = None

    async def __aenter__(self):
        root = Path(__file__).resolve().parents[3]
        # Child tools never need LLM credentials. Limit inherited environment explicitly.
        env = {k: v for k, v in os.environ.items() if k.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "COMSPEC", "PATHEXT"}}
        env.update(PYTHONPATH=str(root), PYTHONIOENCODING="utf-8")
        params = StdioServerParameters(command=sys.executable, args=["-m", self.module], cwd=str(root), env=env)
        try:
            read, write = await self.stack.enter_async_context(stdio_client(params))
            self.session = await self.stack.enter_async_context(ClientSession(read, write))
            await self.session.initialize()
            return self
        except BaseException:
            await self.stack.aclose()
            raise

    async def __aexit__(self, *args):
        await self.stack.aclose()

    async def list_tools(self):
        result = await self.session.list_tools()
        return [{"name": t.name, "description": t.description or t.name, "parameters": t.inputSchema} for t in result.tools]

    async def call(self, name: str, args: dict):
        result = await self.session.call_tool(name, args)
        if result.isError:
            return {"error": "mcp_tool_error"}
        structured = result.structuredContent
        if structured is not None:
            return structured
        for content in result.content:
            if content.type == "text":
                try:
                    return json.loads(content.text)
                except ValueError:
                    return {"error": "invalid_tool_result"}
        return {"error": "empty_tool_result"}
