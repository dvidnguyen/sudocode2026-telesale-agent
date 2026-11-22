"""One client for every MCP server the harness talks to.

Sessions live on a dedicated thread with its own event loop, kept open for the whole process, so the
harness can call a tool from async code (`await client.call(...)`) or from sync code that sits inside the
graph (`client.call_sync(...)`: identity CRM lookup, Call Brief freshness checks) without re-entering the
running loop. Local stdio calls take milliseconds, so the short block is acceptable.

Each server has its own task (`_Runner`): anyio cancel scopes must be closed by the task that opened them,
and a server that died can be restarted alone (`call` reconnects once, then raises `ToolError`).

Servers: `StdioServerParameters` (subprocess, production) or a FastMCP object (in-memory, tests), by name.
Results: `structuredContent` when present, else the JSON in the first text block; `isError` → `ToolError`.
"""

from __future__ import annotations

import asyncio
import time
import json
import logging
import threading
from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from typing import Any

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.fastmcp import FastMCP

from core.observability import timing
from mcp.shared.exceptions import McpError
from mcp.shared.memory import create_connected_server_and_client_session
from mcp.types import CallToolResult

log = logging.getLogger(__name__)
ServerSpec = StdioServerParameters | FastMCP
DEFAULT_TIMEOUT_S = 5.0
# A dead or closed transport: worth one reconnect. Business / protocol errors are not in this list.
TRANSPORT_ERRORS = (anyio.ClosedResourceError, anyio.BrokenResourceError, anyio.EndOfStream, McpError,
                    ConnectionError, OSError)


class ToolError(RuntimeError):
    """The server reported `isError`, or the transport failed even after one reconnect."""


class _Runner:
    """One server: a task that opens the session, holds it, and closes it in the same task."""

    def __init__(self, name: str, spec: ServerSpec):
        self.name, self.spec = name, spec
        self.session: ClientSession | None = None
        self.stop = asyncio.Event()
        self.ready: asyncio.Future = asyncio.get_running_loop().create_future()
        self.task = asyncio.create_task(self._run(), name=f"mcp-{name}")

    async def _run(self) -> None:
        try:
            async with AsyncExitStack() as stack:
                if isinstance(self.spec, FastMCP):
                    self.session = await stack.enter_async_context(
                        create_connected_server_and_client_session(self.spec))
                else:
                    read, write = await stack.enter_async_context(stdio_client(self.spec))
                    self.session = await stack.enter_async_context(ClientSession(read, write))
                    await self.session.initialize()
                self.ready.set_result(None)
                await self.stop.wait()
        except BaseException as exc:
            if not self.ready.done():
                self.ready.set_exception(exc)
            elif not isinstance(exc, asyncio.CancelledError):
                log.warning("mcp server %s closed: %s", self.name, type(exc).__name__)
        finally:
            self.session = None


@dataclass
class MCPClient:
    """Named MCP sessions on a background loop. Use as `with MCPClient(specs) as client:` or `start()` / `close()`."""

    specs: dict[str, ServerSpec]
    timeout_s: float = DEFAULT_TIMEOUT_S
    _loop: asyncio.AbstractEventLoop | None = field(default=None, init=False, repr=False)
    _thread: threading.Thread | None = field(default=None, init=False, repr=False)
    _runners: dict[str, _Runner] = field(default_factory=dict, init=False, repr=False)
    reconnects: int = field(default=0, init=False)  # how many times a server was restarted

    # --- lifecycle --------------------------------------------------------------------------------
    def start(self) -> MCPClient:
        if self._loop is not None:
            return self
        import sys
        loop = asyncio.ProactorEventLoop() if sys.platform == "win32" else asyncio.new_event_loop()
        thread = threading.Thread(target=loop.run_forever, name="mcp-client", daemon=True)
        thread.start()
        self._loop, self._thread = loop, thread
        try:
            for name in self.specs:
                asyncio.run_coroutine_threadsafe(self._launch(name), loop).result(timeout=60)
        except BaseException:
            self.close()
            raise
        return self

    def close(self) -> None:
        if self._loop is None:
            return
        try:
            asyncio.run_coroutine_threadsafe(self._stop_all(), self._loop).result(timeout=30)
        finally:
            self._loop.call_soon_threadsafe(self._loop.stop)
            if self._thread is not None:
                self._thread.join(timeout=5)
            self._loop, self._thread = None, None
            self._runners.clear()

    def __enter__(self) -> MCPClient:
        return self.start()

    def __exit__(self, *exc) -> None:
        self.close()

    async def _launch(self, name: str) -> None:
        runner = _Runner(name, self.specs[name])
        await runner.ready
        self._runners[name] = runner

    async def _stop_one(self, name: str) -> None:
        runner = self._runners.pop(name, None)
        if runner is None:
            return
        runner.stop.set()
        try:
            await asyncio.wait_for(runner.task, 10)
        except (asyncio.TimeoutError, Exception) as exc:  # a stuck transport must not block the rest
            log.warning("mcp server %s did not stop cleanly: %s", name, type(exc).__name__)
            runner.task.cancel()

    async def _stop_all(self) -> None:
        for name in list(self._runners):
            await self._stop_one(name)

    async def _restart(self, name: str) -> None:
        await self._stop_one(name)
        await self._launch(name)
        self.reconnects += 1
        log.warning("mcp server %s reconnected", name)

    def reconnect(self, name: str) -> None:
        """Restart one server now (sync). `call` does this by itself after a transport failure."""
        assert self._loop is not None, "MCPClient not started"
        asyncio.run_coroutine_threadsafe(self._restart(name), self._loop).result(timeout=60)

    def simulate_disconnect(self, name: str) -> None:
        """Test hook: close a server's session without restarting it (as if the process died)."""
        assert self._loop is not None, "MCPClient not started"
        asyncio.run_coroutine_threadsafe(self._stop_one(name), self._loop).result(timeout=30)

    # --- calls ----------------------------------------------------------------------------------
    def servers(self) -> list[str]:
        return list(self.specs)

    async def list_tools(self, server: str) -> list[dict]:
        """[{name, description, read_only}] of one server."""
        result = await self._run(self._session(server).list_tools())
        return [{"name": t.name, "description": t.description or "",
                 "read_only": bool(t.annotations and t.annotations.readOnlyHint)} for t in result.tools]

    async def call(self, server: str, tool: str, args: dict[str, Any] | None = None,
                   timeout_s: float | None = None) -> dict:
        """Call a tool; dict result. Timeout → `{"error": "tool_timeout"}`; dead transport → one reconnect and
        retry; still failing or `isError` → `ToolError`. Timing is recorded for the trace (`_tool_ms`)."""
        started = time.perf_counter()
        try:
            return await self._call(server, tool, args, timeout_s)
        finally:
            timing.record(f"{server}.{tool}", round((time.perf_counter() - started) * 1000))

    async def _call(self, server: str, tool: str, args: dict[str, Any] | None,
                    timeout_s: float | None) -> dict:
        for attempt in (1, 2):
            try:
                session = self._session(server)
                result = await self._run(session.call_tool(tool, args or {}), timeout_s)
                return parse(result)
            except asyncio.TimeoutError:
                log.warning("mcp %s.%s timed out", server, tool)
                return {"error": "tool_timeout", "detail": f"{server}.{tool} > {timeout_s or self.timeout_s}s"}
            except _Dead:
                pass  # no session: reconnect below
            except TRANSPORT_ERRORS as exc:
                log.warning("mcp %s.%s transport error: %s", server, tool, type(exc).__name__)
            if attempt == 2:
                raise ToolError(f"{server} unavailable after reconnect")
            try:
                await self._run(self._restart(server), 60)
            except Exception as exc:
                raise ToolError(f"{server} restart failed: {type(exc).__name__}") from exc
        raise AssertionError("unreachable")

    def call_sync(self, server: str, tool: str, args: dict[str, Any] | None = None,
                  timeout_s: float | None = None) -> dict:
        """`call` from sync code (identity CRM lookup, brief freshness checks)."""
        assert self._loop is not None, "MCPClient not started"
        future = asyncio.run_coroutine_threadsafe(self.call(server, tool, args, timeout_s), self._loop)
        return future.result(timeout=(timeout_s or self.timeout_s) + 70)

    def sync_tool(self, server: str, tool: str) -> Callable[..., dict]:
        """A sync callable `fn(**args) -> dict` bound to one tool (shape of BTC's `TOOLS[...]`)."""
        return lambda **args: self.call_sync(server, tool, args)

    def _session(self, server: str) -> ClientSession:
        runner = self._runners.get(server)
        if runner is None or runner.session is None:
            raise _Dead(server)
        return runner.session

    async def _run(self, coro: Awaitable, timeout_s: float | None = None):
        """Run a coroutine on the client loop and await it from any loop."""
        assert self._loop is not None, "MCPClient not started"
        future = asyncio.run_coroutine_threadsafe(asyncio.wait_for(coro, timeout_s or self.timeout_s), self._loop)
        return await asyncio.wrap_future(future)


class _Dead(Exception):
    """No live session for this server (never started, stopped, or died)."""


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
