"""End-of-call consolidation: one finished call → episode, events and profile facts (long-term memory).

- Tool events (`source="tool"`): read from the tool calls and results in the call, no LLM.
- LLM events (`source="llm"`): one model call over the masked transcript → profile facts, products still
  being considered (ranked, with a reason), blockers, open questions, summary, outcome.
Runs once per session (an existing episode = already consolidated) and only for a known CRM customer.
A call with a confirmed data deletion request (`privacy__delete_data`) deletes the customer's memory instead.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage

from core.identity.extract import mask
from core.memory import LongTermMemory
from core.memory.config import OUTCOMES, MemoryConfig

DELETE_TOOL = "privacy__delete_data"  # customer confirmed a data deletion request in the call
NO_OFFER = ("freecod", "freeship")  # promos applied to every order; not remembered as the quoted offer
ADDRESS_WORDS = ("số", "đường", "ngõ", "hẻm", "phường", "quận", "huyện", "xã", "tỉnh", "tp", "thành phố")
# Shape checks per profile key; a value that fails is not written (no junk in long-term memory).
VALID: dict[str, Callable[[str], bool]] = {
    "room_area_m2": lambda v: v.isdigit(),
    "child_size": lambda v: len(v) <= 10,
    "budget_vnd": lambda v: v.lstrip("~").isdigit(),
    "has_children": lambda v: v in ("true", "false"),
    "payment_method": lambda v: v.upper() in ("COD", "BANK", "MOMO", "ZALOPAY"),
    "honorific": lambda v: v.lower() in ("anh", "chị", "cô", "chú", "bác", "em", "ông", "bà"),
    "preferred_color": lambda v: len(v) <= 20,
    "address": lambda v: len(v) >= 10 and (any(c.isdigit() for c in v) or any(w in v.lower().split() for w in ADDRESS_WORDS)),
}


@dataclass
class Event:
    type: str
    payload: dict
    turn: int | None = None


@dataclass
class Extracted:
    facts: dict[str, str] = field(default_factory=dict)  # profile key → value
    blockers: list[str] = field(default_factory=list)
    resolved: list[str] = field(default_factory=list)  # ids of earlier blocker_raised / question_open events
    questions: list[str] = field(default_factory=list)
    considering: list[dict] = field(default_factory=list)  # [{"sku", "reason"}], most likely first
    summary: str | None = None  # None = extraction failed; episode stays open for a later sweep
    outcome: str = "khac"


def tool_calls(messages: list[BaseMessage]) -> list[tuple[int, str, dict, dict]]:
    """(customer turn, tool name, args, parsed result) for every tool call that got a result."""
    results = {m.tool_call_id: m.content for m in messages if isinstance(m, ToolMessage)}
    out, turn = [], 0
    for m in messages:
        if isinstance(m, HumanMessage):
            turn += 1
        elif isinstance(m, AIMessage):
            for call in m.tool_calls:
                if call["id"] in results:
                    try:
                        result = json.loads(results[call["id"]])
                    except (TypeError, ValueError):
                        result = {}
                    out.append((turn, call["name"], call["args"], result if isinstance(result, dict) else {}))
    return out


def tool_events(messages: list[BaseMessage], on: str) -> list[Event]:
    """Events from successful tool results: quotes, orders, order changes, callbacks, handoffs."""
    events, advised = [], set()
    for turn, name, args, result in tool_calls(messages):
        if result.get("error"):
            continue
        if name == "pricing__get_quote" and result.get("sku"):
            sku = result["sku"]
            if sku not in advised:
                advised.add(sku)
                events.append(Event("product_advised", {"sku": sku}, turn))
            promos = [p["promo_code"] for p in result.get("applied_promos", []) if p.get("type") not in NO_OFFER]
            events.append(Event("price_quoted", {
                "sku": sku, "list_price_vnd": result.get("list_price_vnd"),
                "price_quoted_vnd": result.get("final_price_vnd"), "promo_codes": promos, "quoted_on": on,
            }, turn))
        elif name == "order__create" and result.get("order_id"):
            events.append(Event("order_created", {
                "order_id": result["order_id"], "sku": args.get("sku"), "qty": args.get("qty", 1),
                "price_vnd": args.get("price_vnd"), "promo_code": args.get("promo_code"),
                "payment": args.get("payment", "COD"), "total_vnd": result.get("total_vnd"), "created_on": on,
            }, turn))
        elif name == "order__update" and result.get("status"):
            events.append(Event("order_updated", {
                "order_id": args.get("order_id"), "action": args.get("action"),
                "new_variant_sku": args.get("new_variant_sku"), "status": result.get("status"),
            }, turn))
        elif name == "schedule__callback" and result.get("callback_id"):
            events.append(Event("callback_scheduled", {
                "callback_at": result.get("callback_at"), "note": result.get("note"),
            }, turn))
        elif name == "handoff__transfer" and result.get("ticket_id"):
            brief = args.get("brief") or {}
            events.append(Event("handoff", {"ticket_id": result["ticket_id"], "reason": brief.get("escalation_reason")}, turn))
    return events


def quoted(messages: list[BaseMessage]) -> list[dict]:
    """SKUs quoted in the call: [{"sku", "name", "price_quoted_vnd"}]; names from catalog__search results."""
    names = {}
    for _, name, _, result in tool_calls(messages):
        if name == "catalog__search":
            for item in result.get("items", []):
                names[item["sku"]] = item["name"]
                for v in item.get("variants", []):
                    names[v["variant_sku"]] = f"{item['name']} size {v.get('size')} màu {v.get('color')}"
    out = {}
    for _, name, _, result in tool_calls(messages):
        if name == "pricing__get_quote" and result.get("sku") and not result.get("error"):
            sku = result["sku"]
            out[sku] = {"sku": sku, "name": names.get(sku, sku), "price_quoted_vnd": result.get("final_price_vnd")}
    return list(out.values())


def transcript(messages: list[BaseMessage]) -> str:
    """Customer / agent lines only, phone and long numbers masked."""
    lines = []
    for m in messages:
        if isinstance(m, HumanMessage):
            lines.append(f"Khách: {mask(m.text, {}, [])}")
        elif isinstance(m, AIMessage) and m.text:
            lines.append(f"Agent: {mask(m.text, {}, [])}")
    return "\n".join(lines)


EXTRACT_SYSTEM = """You read one finished Vietnamese sales call and write what must be remembered for the next call.
Return only JSON:
{"facts": {"<key>": <value>}, "considering": [{"sku": "<sku>", "reason": "..."}], "blockers": ["..."],
 "resolved": ["<id>"], "open_questions": ["..."], "summary": "...", "outcome": "<outcome>"}
- facts: only what the customer clearly stated about themselves, only these keys: KEYS.
  address only when the customer gave a delivery address (street / ward / district); never a name.
  Numbers as plain integers (room_area_m2: 25), booleans as true/false. budget_vnd: integer, or a string
  starting with "~" when the customer gave it loosely ("tầm", "khoảng", "cỡ"): "~5000000".
- considering: products from `quoted` the customer is still choosing between, most likely first, with a short
  Vietnamese reason tied to what the customer said (e.g. "có khóa trẻ em, hợp nhà có bé"). Leave out products
  only mentioned in passing or ruled out. [] when nothing is left to choose (e.g. an order was placed).
- blockers: reasons the customer gave for not buying yet, short Vietnamese phrases (e.g. "cần hỏi ý chồng",
  "chê giá cao", "đang so giá bên khác"). Not "will call back", "not decided yet", or details the agent still
  needs (address, size); return [] when the customer gave no reason.
- resolved: ids from `earlier_open_items` that this call settled (e.g. the husband agreed).
- open_questions: customer questions the agent could not answer.
- summary: 1-3 Vietnamese sentences: what the customer wanted, what was advised/quoted, how it ended.
- outcome: one of OUTCOMES (hen_goi_lai = will call back / think more, chot_don = order placed,
  tu_choi = declined, chuyen_may = transferred to a human, khac = other)."""


def _parse(text: str, config: MemoryConfig, open_ids: set[str], skus: set[str] = frozenset()) -> Extracted:
    """Model reply → `Extracted`; unknown keys, ids, SKUs and outcomes are dropped."""
    match = re.search(r"\{.*\}", text, re.S)
    data = json.loads(match.group() if match else text)
    facts = {}
    for key, value in (data.get("facts") or {}).items():
        if not config.is_allowed_key(key) or value in (None, "", []):
            continue
        text = json.dumps(value) if isinstance(value, bool) else str(value).strip()
        if VALID.get(key, lambda _: True)(text):
            facts[key] = text
    outcome = data.get("outcome") if data.get("outcome") in OUTCOMES else "khac"
    texts = lambda k: [str(x).strip() for x in data.get(k) or [] if str(x).strip()]  # noqa: E731
    considering, seen = [], set()
    for c in data.get("considering") or []:
        if isinstance(c, dict) and c.get("sku") in skus and c["sku"] not in seen:
            seen.add(c["sku"])
            considering.append({"sku": c["sku"], "reason": str(c.get("reason") or "").strip()})
    return Extracted(
        facts=facts, blockers=texts("blockers"), resolved=[i for i in texts("resolved") if i in open_ids],
        questions=texts("open_questions"), considering=considering,
        summary=str(data.get("summary") or "").strip(), outcome=outcome,
    )


async def extract(model: BaseChatModel, messages: list[BaseMessage], open_items: list[dict],
                  config: MemoryConfig | None = None) -> Extracted:
    """One model call; any failure → empty `Extracted` with `summary=None`."""
    config = config or MemoryConfig()
    system = EXTRACT_SYSTEM.replace("KEYS", ", ".join(config.ttl_days)).replace("OUTCOMES", ", ".join(OUTCOMES))
    earlier = [{"id": e["id"], "type": e["type"], "text": e["payload"].get("text")} for e in open_items]
    products = quoted(messages)
    user = json.dumps({"earlier_open_items": earlier, "quoted": products, "transcript": transcript(messages)},
                      ensure_ascii=False)
    try:
        reply = await model.ainvoke([SystemMessage(system), HumanMessage(user)])
        return _parse(reply.text, config, {e["id"] for e in open_items}, {p["sku"] for p in products})
    except Exception:  # model error or bad JSON
        return Extracted()


def channel_of(identity: dict) -> str:
    """BTC channel from the gateway identity: fb → chat_fanpage, zalo → zalo_oa, else hotline."""
    if identity.get("fb_id"):
        return "chat_fanpage"
    if identity.get("zalo_id"):
        return "zalo_oa"
    return "hotline"


async def consolidate(
    memory: LongTermMemory, model: BaseChatModel, *, session_id: str, customer: dict, channel: str, on: str,
    messages: list[BaseMessage],
) -> bool:
    """Write one call into long-term memory, or delete the customer's memory after a confirmed request (QT-06).
    Returns False when skipped (not known, or already written)."""
    if customer.get("status") != "known" or customer.get("provisional"):
        return False  # shared phone / new customer: nothing is written (no memory poisoning)
    customer_id = customer["customer_id"]
    if await memory.episodes.get(session_id) is not None:
        return False
    if any(name == DELETE_TOOL for _, name, _, _ in tool_calls(messages)):
        await memory.forget(customer_id, on)  # QT-06: nothing from this call is written either
        return True
    open_items = await memory.episodes.open_items(customer_id)
    extracted = await extract(model, messages, open_items, memory.profile.config)

    await memory.episodes.open(session_id, customer_id, channel, on)
    for event in tool_events(messages, on):
        await memory.episodes.add_event(session_id, event.type, event.payload, source="tool", turn=event.turn)
    for key, value in extracted.facts.items():
        await memory.profile.set(customer_id, key, value, on, session_id)
    for rank, c in enumerate(extracted.considering, 1):
        await memory.episodes.add_event(session_id, "product_advised", {**c, "rank": rank}, source="llm")
    for text in extracted.blockers:
        await memory.episodes.add_event(session_id, "blocker_raised", {"text": text}, source="llm")
    for text in extracted.questions:
        await memory.episodes.add_event(session_id, "question_open", {"text": text}, source="llm")
    kinds = {e["id"]: e["type"] for e in open_items}
    for ref in extracted.resolved:
        closing = "blocker_resolved" if kinds[ref] == "blocker_raised" else "question_answered"
        await memory.episodes.add_event(session_id, closing, {}, source="llm", ref_event_id=ref)
    if extracted.summary is not None:
        await memory.episodes.close(session_id, mask(extracted.summary, {}, []), extracted.outcome)
    return True
