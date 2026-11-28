"""Write calls really sent to the shop tools in a turn, for the trace (no effect on model input).

BTC traces list only calls that reached the tool, with the executed arguments (answers 11/2026): the harness fills
`customer_phone` and the handoff brief fields the model never writes, and it refuses some calls before sending."""

from __future__ import annotations

from contextvars import ContextVar

# Tools the harness may refuse before sending, or whose required arguments it fills (schemas/tools.schema.json).
TRACKED = ("order__create", "order__update", "schedule__callback", "handoff__transfer")

_SENT: ContextVar[dict | None] = ContextVar("sent_calls", default=None)


def start() -> None:
    _SENT.set({})


def record(tool_call_id: str, extra: dict | None = None) -> None:
    """The call `tool_call_id` is being sent; `extra` = arguments added by the harness."""
    bucket = _SENT.get()
    if bucket is not None:
        bucket[tool_call_id] = extra or {}


def drain() -> dict[str, dict] | None:
    """{tool_call_id: extra} since `start()`, or None when nothing is being recorded."""
    bucket = _SENT.get()
    _SENT.set(None)
    return bucket
