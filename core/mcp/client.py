"""One client for every MCP server the harness talks to.

Sessions live on a dedicated thread with its own event loop, kept open for the whole process, so the
harness can call a tool from async code (`await client.call(...)`) or from sync code that sits inside the
graph (`client.call_sync(...)`: identity CRM lookup, Call Brief freshness checks) without re-entering the
running loop. Local stdio calls take milliseconds, so the short block is acceptable.

Servers: `StdioServerParameters` (subprocess, production) or a FastMCP object (in-memory, tests), by name.
Results: `structuredContent` when present, else the JSON in the first text block; `isError` → `ToolError`.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session
from mcp.types import CallToolResult

log = logging.getLogger(__name__)
ServerSpec = StdioServerParameters | FastMCP
DEFAULT_TIMEOUT_S = 5.0


class ToolError(RuntimeError):
    """The server reported `isError` (protocol-level or unexpected failure inside the tool)."""


@dataclass
class MCPClient:
    """Named MCP sessions on a background loop. Use as `with MCPClient(specs) as client:` or `start()` / `close()`."""

    specs: dict[str, ServerSpec]
    timeout_s: float = DEFAULT_TIMEOUT_S
    _loop: asyncio.AbstractEventLoop | None = field(default=None, init=False, repr=False)
    _thread: threading.Thread | None = field(default=None, init=False, repr=False)
    _sessions: dict[str, ClientSession] = field(default_factory=dict, init=False, repr=False)
    _stop: asyncio.Event | None = field(default=None, init=False, repr=False)
    _manager: Any = field(default=None, init=False, repr=False)  # concurrent.futures.Future of `_run_sessions`

    # --- lifecycle --------------------------------------------------------------------------------
    def start(self) -> MCPClient:
        """Open every session on the client loop. Sessions are entered and exited by one task (`_run_sessions`):
        anyio cancel scopes must close in the task that opened them."""
        if self._loop is not None:
            return self
        loop = asyncio.new_event_loop()
        thread = threading.Thread(target=loop.run_forever, name="mcp-client", daemon=True)
        thread.start()
        self._loop, self._thread = loop, thread
        ready: asyncio.Future = asyncio.run_coroutine_threadsafe(self._ready_future(), loop).result()
        self._manager = asyncio.run_coroutine_threadsafe(self._run_sessions(ready), loop)
        asyncio.run_coroutine_threadsafe(self._await(ready), loop).result(timeout=60)
        return self

    def close(self) -> None:
        if self._loop is None:
            return
        try:
            self._loop.call_soon_threadsafe(self._stop.set)
            self._manager.result(timeout=30)
        finally:
            self._loop.call_soon_threadsafe(self._loop.stop)
            if self._thread is not None:
                self._thread.join(timeout=5)
            self._loop, self._thread, self._manager = None, None, None
            self._sessions.clear()

    def __enter__(self) -> MCPClient:
        return self.start()

    def __exit__(self, *exc) -> None:
        self.close()

    async def _ready_future(self) -> asyncio.Future:
        self._stop = asyncio.Event()
        return asyncio.get_running_loop().create_future()

    @staticmethod
    async def _await(future: asyncio.Future) -> None:
        await future

    async def _run_sessions(self, ready: asyncio.Future) -> None:
        """Open all sessions, report ready (or the error), then hold them until `close()`."""
        assert self._stop is not None
        try:
            async with AsyncExitStack() as stack:
                for name, spec in self.specs.items():
                    self._sessions[name] = await self._open(stack, spec)
                ready.set_result(None)
                await self._stop.wait()
        except BaseException as exc:
            if not ready.done():
                ready.set_exception(exc)
            else:
                raise

    @staticmethod
    async def _open(stack: AsyncExitStack, spec: ServerSpec) -> ClientSession:
        if isinstance(spec, FastMCP):
            return await stack.enter_async_context(create_connected_server_and_client_session(spec))
        read, write = await stack.enter_async_context(stdio_client(spec))
        session = await stack.enter_async_context(ClientSession(read, write))
        await session.initialize()
        return session

    # --- calls ----------------------------------------------------------------------------------
    def servers(self) -> list[str]:
        return list(self._sessions)

    async def list_tools(self, server: str) -> list[dict]:
        """[{name, description, read_only}] of one server."""
        result = await self._run(self._sessions[server].list_tools())
        return [{"name": t.name, "description": t.description or "",
                 "read_only": bool(t.annotations and t.annotations.readOnlyHint)} for t in result.tools]

    async def call(self, server: str, tool: str, args: dict[str, Any] | None = None,
                   timeout_s: float | None = None) -> dict:
        """Call a tool; dict result. Timeout → `{"error": "tool_timeout"}`, server failure → `ToolError`."""
        session = self._sessions[server]
        try:
            result = await self._run(session.call_tool(tool, args or {}), timeout_s)
        except asyncio.TimeoutError:
            log.warning("mcp %s.%s timed out", server, tool)
            return {"error": "tool_timeout", "detail": f"{server}.{tool} > {timeout_s or self.timeout_s}s"}
        return parse(result)

    def call_sync(self, server: str, tool: str, args: dict[str, Any] | None = None,
                  timeout_s: float | None = None) -> dict:
        """`call` from sync code (identity CRM lookup, brief freshness checks)."""
        assert self._loop is not None, "MCPClient not started"
        future = asyncio.run_coroutine_threadsafe(self.call(server, tool, args, timeout_s), self._loop)
        return future.result(timeout=(timeout_s or self.timeout_s) + 1)

    def sync_tool(self, server: str, tool: str) -> Callable[..., dict]:
        """A sync callable `fn(**args) -> dict` bound to one tool (shape of BTC's `TOOLS[...]`)."""
        return lambda **args: self.call_sync(server, tool, args)

    async def _run(self, coro: Awaitable, timeout_s: float | None = None):
        """Run a session coroutine on the client loop and await it from any loop."""
        assert self._loop is not None, "MCPClient not started"
        future = asyncio.run_coroutine_threadsafe(asyncio.wait_for(coro, timeout_s or self.timeout_s), self._loop)
        return await asyncio.wrap_future(future)


def parse(result: CallToolResult) -> dict:
    """Dict out of a tool result: structured content first, else the JSON in the first text block."""
    if result.isError:
        text = next((c.text for c in result.content if c.type == "text"), "")
        raise ToolError(text or "tool error")
    if result.structuredContent is not None:
        data = result.structuredContent
        return data.get("result", data) if isinstance(data, dict) and set(data) == {"result"} else data
    text = next((c.text for c in result.content if c.type == "text"), "")
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return {"text": text}
    return data if isinstance(data, dict) else {"result": data}
