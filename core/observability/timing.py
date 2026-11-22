"""Per-turn MCP tool timings for the trace (no effect on model input)."""

from __future__ import annotations

from contextvars import ContextVar

_TOOL_MS: ContextVar[list | None] = ContextVar("tool_ms", default=None)


def start() -> None:
    _TOOL_MS.set([])


def record(name: str, ms: int) -> None:
    """One MCP tool call."""
    bucket = _TOOL_MS.get()
    if bucket is not None:
        bucket.append({"name": name, "ms": int(ms)})


def drain() -> list[dict]:
    """Tool timings recorded since `start()` (and reset the bucket for the next turn)."""
    bucket = _TOOL_MS.get() or []
    _TOOL_MS.set([])
    return bucket
