from __future__ import annotations
from datetime import UTC, datetime


def make_trace(state: dict) -> dict:
    """Tạo trace từ state của lượt chạy."""
    return {
        "session_id": state["request"].get("session_id"),
        "route": state.get("route"),
        "tool_results": state.get("tool_results", []),
        "guardrail": state.get("guardrail", {}),
        "created_at": datetime.now(UTC).isoformat(),
    }
