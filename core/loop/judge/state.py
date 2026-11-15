"""States sent to the judge: what a person would look at (specs guard-verify, guard-approve-tool). Messages come
from the checkpoint, so phones are already vault tokens; an address said in the current turn is masked only after
the turn, so the approve state keeps a whitelist of tool args and never the address."""

from __future__ import annotations

import json

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage

TOOL_RESULT_CHARS = 600
DOCS_CHARS = 3000
CUSTOMER_TURNS_AFTER = 2  # customer turns after the agent's read-back that the approve questions look at
# Tool args the judge sees, per guarded tool (no address, no phone_ref: both may be raw PII mid-turn).
APPROVE_ARGS = {
    "order__create": ("sku", "qty", "price_vnd", "lines", "promo_code", "payment"),
    "handoff__transfer": ("brief",),
    "privacy__delete_data": ("reason",),
}
HANDOFF_BRIEF_KEYS = ("escalation_reason", "escalation_reason_detail", "open_questions", "next_action")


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


def _args_of(name: str, args: dict) -> dict:
    kept = {k: args[k] for k in APPROVE_ARGS.get(name, ()) if args.get(k) is not None}
    if name == "handoff__transfer" and isinstance(kept.get("brief"), dict):
        kept["brief"] = {k: v for k, v in kept["brief"].items() if k in HANDOFF_BRIEF_KEYS and v}
    return kept


def approve_state(messages: list[BaseMessage], call: dict, brief: dict | None = None) -> dict:
    """State for the approve questions about `call` (the last message carries it): the agent's read-back before the
    customer's latest turns, those turns, what the agent says beside the call, and the products advised so far."""
    humans = [i for i, m in enumerate(messages) if isinstance(m, HumanMessage)]
    last_h = humans[-1] if humans else 0
    recap_at = next((i for i in range(last_h - 1, -1, -1) if isinstance(messages[i], AIMessage) and messages[i].text), None)
    after = [m.text for m in messages[(recap_at + 1 if recap_at is not None else 0):] if isinstance(m, HumanMessage) and m.text]
    state: dict = {"tool_call": {"name": call["name"], "args": _args_of(call["name"], call.get("args") or {})},
                   "customer_turns_after": after[-CUSTOMER_TURNS_AFTER:]}
    if recap_at is not None:
        state["agent_recap"] = messages[recap_at].text
    now = messages[-1].text if messages and isinstance(messages[-1], AIMessage) else ""
    if now:
        state["agent_now"] = now
    products = [{"sku": p.get("sku"), "name": p.get("name")} for p in (brief or {}).get("products_advised") or [] if p.get("sku")]
    if products:
        state["brief_products"] = products
    return state
