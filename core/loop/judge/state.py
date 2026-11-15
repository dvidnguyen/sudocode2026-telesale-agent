"""The `verify` state: what a person would look at to judge the reply (spec guard-verify). Messages come from the
checkpoint, so phones / addresses are already vault tokens. Tool results are trimmed, docs are the masked block."""

from __future__ import annotations

import json

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage

TOOL_RESULT_CHARS = 600
DOCS_CHARS = 3000


def _trim(content, limit: int) -> str:
    text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + "…"


def verify_state(messages: list[BaseMessage], turn: list[BaseMessage], docs_text: str = "", version_note: str = "") -> dict | None:
    """State for the verify questions, or None when the turn has no customer text or no final reply."""
    customer = next((m.text for m in turn if isinstance(m, HumanMessage)), "")
    replies = [m for m in turn if isinstance(m, AIMessage) and m.text and not m.tool_calls]
    if not customer.strip() or not replies:
        return None
    start = len(messages) - len(turn)
    previous = next((m.text for m in reversed(messages[:start]) if isinstance(m, AIMessage) and m.text), "")
    tools = [{"tool": getattr(m, "name", None) or "tool", "result": _trim(m.content, TOOL_RESULT_CHARS)}
             for m in turn if isinstance(m, ToolMessage)]
    state: dict = {"customer_turn": customer, "agent_reply": replies[-1].text,
                   "evidence": {"tool_results": tools, "docs": _trim(docs_text or "", DOCS_CHARS)}}
    if previous:
        state["previous_agent_turn"] = previous
    if version_note:
        state["evidence"]["version_note"] = version_note
    return state
