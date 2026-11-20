"""States sent to the judge: what a person would look at (specs guard-verify, guard-approve-tool). Messages come
from the checkpoint, so phones are already vault tokens; an address said in the current turn is masked only after
the turn, so the approve state keeps a whitelist of tool args and never the address."""

from __future__ import annotations

import json
import re

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage

TOOL_RESULT_CHARS = 600
EARLIER_RESULT_CHARS = 200
EARLIER_TOOLS_MAX = 8  # most recent tool calls of earlier turns in the call that verify sees
DOCS_CHARS = 3000
CUSTOMER_TURNS_AFTER = 2  # customer turns after the agent's read-back that the approve questions look at
CONVERSATION_LINES = 8  # latest customer / agent lines (cue and tool-only messages left out) the approve questions read
# Tool args the judge sees, per guarded tool (no address, no phone_ref: both may be raw PII mid-turn).
APPROVE_ARGS = {
    "order__create": ("sku", "qty", "price_vnd", "lines", "promo_code", "payment"),
    "handoff__transfer": ("brief",),
    "privacy__delete_data": ("reason",),
    "order__update": ("order_id", "action", "new_variant_sku", "reason"),
}
HANDOFF_BRIEF_KEYS = ("escalation_reason", "escalation_reason_detail", "open_questions", "next_action")
# The judge is an outside API, so addresses are masked before a state is sent. First the exact values the call
# knows (vault, `address` of the tool call); then, for an address said this turn before the observer tokenised
# it, by rule: a clause with an address word followed by a name or a number ("đường Trần Phú", "phường 5"), a
# city name, or a house number before a capitalised name, and the clauses between two such clauses, become
# [ADDRESS]. The word alone is not enough (dev J125: "đường nhựa", "ông xã" erased the customer's refusal).
ADDRESS_WORD_RX = re.compile(r"(?i:\b(?:phường|quận|huyện|xã|thị trấn|tỉnh|thành phố|đường|ngõ|ngách|hẻm|số nhà|tòa|chung cư|khu phố|kp|lô))\s+(?:[A-ZĐÀ-Ỹ]|\d)"
                             r"|(?i:\b(?:tp\.?\s?hcm|hà nội|đà nẵng|cần thơ|hồ chí minh)\b)")
# "giao 45 Nguyễn Trãi", "ở số 12 Láng Hạ": a place cue, a house number, then a capitalised name (case-sensitive)
HOUSE_NO_RX = re.compile(r"(?i:\b(?:số nhà|số|giao(?: về| tới| đến)?|ở|tại|về|địa chỉ|nhà))\s+(?:(?i:số)\s*)?\d{1,4}[a-zA-Z]?(?:/\d+)*\s+[A-ZĐÀ-Ỹ]")
SENTENCE_RX = re.compile(r"(?<=[.!?])\s+")


def _trim(content, limit: int) -> str:
    text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + "…"


def _products_in(value, out: dict) -> None:
    """Collect {sku: name} from any dict with a `sku` inside a parsed tool result (catalog items, quotes, orders)."""
    if isinstance(value, dict):
        if isinstance(value.get("sku"), str):
            out.setdefault(value["sku"], value.get("name") if isinstance(value.get("name"), str) else None)
        for v in value.values():
            _products_in(v, out)
    elif isinstance(value, list):
        for v in value:
            _products_in(v, out)


def products_of(messages: list[BaseMessage], brief: dict | None = None) -> list[dict]:
    """[{"sku", "name"}] every product a tool result of the call or the Call Brief named (evidence for availability)."""
    found: dict = {}
    for p in (brief or {}).get("products_advised") or []:
        if p.get("sku"):
            found.setdefault(p["sku"], p.get("name"))
    for m in messages:
        if isinstance(m, ToolMessage) and isinstance(m.content, str):
            try:
                _products_in(json.loads(m.content), found)
            except ValueError:
                continue
    return [{"sku": sku, **({"name": name} if name else {})} for sku, name in found.items()]


def verify_state(messages: list[BaseMessage], turn: list[BaseMessage], docs_text: str = "", version_note: str = "",
                 brief: dict | None = None) -> dict | None:
    """State for the verify questions, or None when the turn has no customer text or no final reply."""
    customer = next((m.text for m in turn if isinstance(m, HumanMessage)), "")
    replies = [m for m in turn if isinstance(m, AIMessage) and m.text and not m.tool_calls]
    if not customer.strip() or not replies:
        return None
    start = len(messages) - len(turn)
    previous = next((m.text for m in reversed(messages[:start]) if isinstance(m, AIMessage) and m.text), "")
    tools = [{"tool": getattr(m, "name", None) or "tool", "result": scrub_address(_trim(m.content, TOOL_RESULT_CHARS))}
             for m in turn if isinstance(m, ToolMessage)]
    earlier = [{"tool": getattr(m, "name", None) or "tool", "result": scrub_address(_trim(m.content, EARLIER_RESULT_CHARS))}
               for m in messages[:start] if isinstance(m, ToolMessage)][-EARLIER_TOOLS_MAX:]
    state: dict = {"customer_turn": scrub_address(customer), "agent_reply": scrub_address(replies[-1].text),
                   "evidence": {"tool_results": tools, "earlier_tools": earlier, "products": products_of(messages, brief),
                                "docs": _trim(docs_text or "", DOCS_CHARS)}}
    if previous:
        state["previous_agent_turn"] = scrub_address(previous)
    if version_note:
        state["evidence"]["version_note"] = version_note
    return state


def scrub_address(text: str, known: tuple[str, ...] = ()) -> str:
    """`text` with the `known` addresses, then address clauses (see ADDRESS_WORD_RX), replaced by [ADDRESS]."""
    for value in sorted({k for k in known if k and len(k) >= 4}, key=len, reverse=True):
        text = text.replace(value, "[ADDRESS]")
    out = []
    for sentence in SENTENCE_RX.split(text):
        clauses = sentence.split(",")
        hit = [bool(ADDRESS_WORD_RX.search(c) or HOUSE_NO_RX.search(c)) for c in clauses]
        if not any(hit):
            out.append(sentence)
            continue
        first, last = hit.index(True), len(hit) - 1 - hit[::-1].index(True)
        kept = [c.strip() for c in clauses[:first]] + ["[ADDRESS]"] + [c.strip() for c in clauses[last + 1:]]
        out.append(", ".join(c for c in kept if c))
    return " ".join(out)


def _args_of(name: str, args: dict) -> dict:
    kept = {k: args[k] for k in APPROVE_ARGS.get(name, ()) if args.get(k) is not None}
    if name == "handoff__transfer" and isinstance(kept.get("brief"), dict):
        kept["brief"] = {k: v for k, v in kept["brief"].items() if k in HANDOFF_BRIEF_KEYS and v}
    return kept


def _is_cue(text: str) -> bool:
    """A harness message in the customer slot (the closing-turn cue), not something the customer said."""
    return text.lstrip().startswith("[Hệ thống:")


def approve_state(messages: list[BaseMessage], call: dict, brief: dict | None = None, known: tuple[str, ...] = ()) -> dict:
    """State for the approve questions about `call` (the last message carries it): the agent's read-back before the
    customer's latest turns, those turns, what the agent says beside the call, and the products advised so far.
    `known`: addresses the call knows (vault values), masked like the call's own `address` arg."""
    args = call.get("args") or {}
    known = (*known, *(v for v in (args.get("address"),) if isinstance(v, str)))
    scrub = lambda text: scrub_address(text, known)  # noqa: E731
    humans = [i for i, m in enumerate(messages) if isinstance(m, HumanMessage) and not _is_cue(m.text)]
    last_h = humans[-1] if humans else 0
    closing = any(isinstance(m, HumanMessage) and _is_cue(m.text) for m in messages[last_h + 1:])
    # Closing turn (BTC: the customer says nothing, the harness sends a cue): the customer agreed, if at all, in
    # their last real turns, after the read-back that came before them; the cue is not a customer turn (dev J018 /
    # J006: with the cue as the customer turn, `confirmed` was ~0.05 on every closing order, right or wrong).
    anchor = humans[-CUSTOMER_TURNS_AFTER] if closing and len(humans) >= CUSTOMER_TURNS_AFTER else last_h
    recap_at = next((i for i in range(anchor - 1, -1, -1) if isinstance(messages[i], AIMessage) and messages[i].text), None)
    after = [scrub(m.text) for m in messages[(recap_at + 1 if recap_at is not None else 0):]
             if isinstance(m, HumanMessage) and m.text and not _is_cue(m.text)]
    state: dict = {"tool_call": {"name": call["name"], "args": _args_of(call["name"], args)},
                   "customer_turns_after": after[-CUSTOMER_TURNS_AFTER:]}
    # The dialogue in order, so a "Ừ" is read against the line it answers (dev J078: the read-back the customer said
    # yes to fell outside the recap / turns-after split; J123 / J143: the recap was a stall or a payment question).
    lines = [{"customer" if isinstance(m, HumanMessage) else "agent": scrub(m.text)} for m in messages[:-1]
             if isinstance(m, (HumanMessage, AIMessage)) and m.text and not (isinstance(m, HumanMessage) and _is_cue(m.text))]
    state["conversation"] = lines[-CONVERSATION_LINES:]
    if recap_at is not None:
        state["agent_recap"] = scrub(messages[recap_at].text)
    now = messages[-1].text if messages and isinstance(messages[-1], AIMessage) else ""
    if now:
        state["agent_now"] = scrub(now)
    products = [{"sku": p.get("sku"), "name": p.get("name")} for p in (brief or {}).get("products_advised") or [] if p.get("sku")]
    if products:
        state["brief_products"] = products
    return state
