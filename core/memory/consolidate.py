"""End-of-call consolidation: one finished call → episode, events and profile facts (long-term memory).

- Tool events (`source="tool"`): read from the tool calls and results in the call, no LLM.
- Turn notes (`core/agent/observe.py`, written after each reply): profile facts per turn with their source turn.
  Two values of one slot in the same call → the later one supersedes the earlier (customer changed their mind).
- LLM events (`source="llm"`): one model call over the masked transcript → products still being considered
  (ranked, with a reason), blockers, open questions, objections with how they were handled, commitments made to the
  customer (quoted from the agent's own replies), sentiment, summary, outcome; profile facts only for slots the turn
  notes did not cover. The call runs on the agent side (`extract_call`, the runtime's `extractor` role); the
  result reaches `consolidate` as `extracted`, so the writer (in-process or the `mcp-memory` server) needs no model.
- Outcome: tool results decide first (order → chot_don, handoff → chuyen_may, callback → hen_goi_lai), the
  model only when no tool settled it.
Returns `ConsolidateResult`: every write as `{"key", "value", "op": set | supersede | delete, "source",
"customer_id"}` (BTC trace `memory_writes`). Runs once per session (an existing episode = already consolidated)
and only for a known CRM customer. A call with a confirmed data deletion request (`privacy__delete_data`)
deletes the customer's memory instead.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections.abc import Callable
from dataclasses import asdict, dataclass, field

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage

from core.btc.shop import fact_notes, profile_facts
from core.observability import usage
from core.identity.extract import mask
from core.memory import LongTermMemory
from core.memory import variants
from core.memory.config import CALL_FACTS, OBJECTION_TYPES, OUTCOMES, SENTIMENTS, MemoryConfig
from core.observability.tracing import step

NAMED_PRODUCTS_MAX = 2  # products named by the customer kept when nothing was quoted

DELETE_TOOL = "privacy__delete_data"  # customer confirmed a data deletion request in the call
NO_OFFER = ("freecod", "freeship")  # promos applied to every order; not remembered as the quoted offer
ADDRESS_WORDS = ("số", "đường", "ngõ", "hẻm", "phường", "quận", "huyện", "xã", "tỉnh", "tp", "thành phố")
# Shape checks per profile key; a value that fails is not written (no junk in long-term memory).
# decision_maker must name a relation (another person), not "true" or the caller's own "chị Dung".
DECIDER_RX = re.compile(r"(?<!\w)(chồng|vợ|ông xã|bà xã|mẹ|má|bố|ba|cha|bố mẹ|ba mẹ|con|ông bà|anh trai|chị gái|"
                        r"em trai|em gái|người nhà|gia đình|sếp|bạn)(?!\w)", re.IGNORECASE)
VALID: dict[str, Callable[[str], bool]] = {
    "room_area_m2": lambda v: v.isdigit(),
    "size": lambda v: len(v) <= 10 and not re.search(r"[,/]| và | hoặc ", v),  # one size, not "M, L"
    "budget_vnd": lambda v: v.lstrip("~").isdigit(),
    "has_children": lambda v: v in ("true", "false"),
    "payment": lambda v: v.upper() in ("COD", "BANK", "MOMO", "ZALOPAY"),
    "honorific": lambda v: v.lower() in ("anh", "chị", "cô", "chú", "bác", "em", "ông", "bà"),
    "color": lambda v: len(v) <= 20 and not re.search(r"[,/]| và | hoặc ", v),
    "decision_maker": lambda v: len(v) <= 30 and bool(DECIDER_RX.search(v)),
    "competitor_price_vnd": lambda v: v.isdigit() and int(v) >= 1000,
    "objection": lambda v: v in OBJECTION_TYPES,
    "variant_sku": lambda v: v.upper().startswith("SKU-"),
    "address": lambda v: not v.startswith("[PHONE") and not re.fullmatch(r"[\d\s.+()-]+", v) and (v.startswith("[ADDRESS_") or (
        len(v) >= 10 and (any(c.isdigit() for c in v) or any(w in v.lower().split() for w in ADDRESS_WORDS)))),
}

VALID |= {key: (lambda v, allowed=tuple(fact["values"]): v in allowed)
          for key, fact in profile_facts().items() if fact.get("values")}


@dataclass
class Event:
    type: str
    payload: dict
    turn: int | None = None


@dataclass
class ConsolidateResult:
    """What one call changed in long-term memory. Falsy when nothing was written."""

    written: bool = False
    deleted: bool = False  # QT-06 data deletion
    outcome: str | None = None
    summary_ok: bool = False  # False = extraction failed, episode left open for `core.memory.sweep`
    writes: list[dict] = field(default_factory=list)  # BTC memory_writes
    events: list[dict] = field(default_factory=list)  # [{"type", "payload", "turn", "source"}]
    open_questions: list[str] | None = None
    open_questions_status: str = "skipped"  # valid, missing, invalid, error, or skipped
    uncertain_cases: list[dict] | None = None  # optional C5 signals; validated by the consumer
    message_fingerprint: str | None = None
    usage: dict | None = None  # extractor tokens (`core.observability.usage`); None when no model call was made

    def __bool__(self) -> bool:
        return self.written or self.deleted


def fold(text: str) -> str:
    """Lowercase without diacritics, for loose comparison of blockers."""
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return re.sub(r"\s+", " ", "".join(c for c in text if unicodedata.category(c) != "Mn").lower()).strip()


def same_item(a: str, b: str) -> bool:
    fa, fb = fold(a), fold(b)
    return bool(fa) and bool(fb) and (fa == fb or fa in fb or fb in fa)


# Slot name of each tool event payload field, for the writes list (BTC slot vocabulary).
EVENT_SLOTS = {
    "product_advised": (("sku", "product_advised"),),
    "price_quoted": (("price_quoted_vnd", "price_quoted_vnd"), ("promo_codes", "promo_code")),
    "order_created": (("order_id", "order_id"), ("sku", "variant_sku"), ("payment", "payment")),
    "order_updated": (("new_variant_sku", "variant_sku"), ("price_quoted_vnd", "price_quoted_vnd")),
    "callback_scheduled": (("callback_at", "callback_at"),),
}


def turn_facts(turn_notes: dict | None) -> list[tuple[int, str, str]]:
    """(turn, slot, value) from the turn notes, in turn order."""
    out = []
    for turn, note in sorted((turn_notes or {}).items(), key=lambda kv: int(kv[0])):
        for key, value in (note.get("facts") or {}).items():
            if isinstance(value, str) and value.strip():
                out.append((int(turn), key, value.strip()))
    return out


def outcome_from_tools(events: list[Event]) -> str | None:
    """Outcome settled by tool results, in priority order; None when no tool decides it."""
    types = {e.type for e in events}
    if "handoff" in types:
        return "chuyen_may"
    if "order_created" in types:
        return "chot_don"
    if "callback_scheduled" in types:
        return "hen_goi_lai"
    return None


@dataclass
class Extracted:
    facts: dict[str, str] = field(default_factory=dict)  # profile key → value
    blockers: list[str] = field(default_factory=list)
    resolved: list[str] = field(default_factory=list)  # ids of earlier blocker_raised / question_open events
    questions: list[str] = field(default_factory=list)
    considering: list[dict] = field(default_factory=list)  # [{"sku", "reason"}], most likely first
    summary: str | None = None  # None = extraction failed; episode stays open for a later sweep
    outcome: str = "khac"
    open_questions: list[str] | None = None
    open_questions_status: str = "error"
    uncertain_cases: list[dict] | None = None
    objections: list[dict] = field(default_factory=list)  # [{"type", "text", "handling", "resolved", "turn"}]
    commitments: list[dict] = field(default_factory=list)  # [{"text", "quote", "turn"}]; the quote is in that reply
    sentiment: dict | None = None  # {"value", "reason"}
    usage: dict | None = None  # tokens of the model call (`core.observability.usage.of_message`)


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
    unit_price: dict[str, int] = {}  # order_id → unit price seen in order__status / order__create results
    for turn, name, args, result in tool_calls(messages):
        if result.get("error"):
            continue
        for o in result.get("orders") or [] if name == "order__status" else []:
            if o.get("order_id") and isinstance(o.get("price_vnd"), int):
                unit_price[o["order_id"]] = o["price_vnd"]
        if name == "inventory__check" and result.get("sku") and result["sku"] not in advised \
                and not variants.is_accessory(result["sku"]):
            advised.add(result["sku"])  # J145: a variant checked for stock is what the customer is considering
            events.append(Event("product_advised", {"sku": result["sku"]}, turn))
        if name == "pricing__quote_order":  # a multi-item total: every line is a quoted product (J062)
            for u in result.get("units") or []:
                sku = u.get("sku")
                if not sku or variants.is_accessory(sku):
                    continue
                if sku not in advised:
                    advised.add(sku)
                    events.append(Event("product_advised", {"sku": sku}, turn))
                    events.append(Event("price_quoted", {
                        "sku": sku, "list_price_vnd": u.get("list_price_vnd"), "price_quoted_vnd": u.get("final_price_vnd"),
                        "promo_codes": [p["promo_code"] for p in u.get("applied_promos", []) if p.get("type") not in NO_OFFER],
                        "quoted_on": on}, turn))
        if name == "pricing__get_quote" and result.get("sku"):
            sku = result["sku"]
            if sku not in advised and not variants.is_accessory(sku):  # a spare part's price is not the product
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
                # the price of the new variant: the order's unit price plus the difference the tool returned (J091)
                "price_quoted_vnd": (unit_price[args["order_id"]] + result["price_diff_vnd"]
                                     if args.get("order_id") in unit_price and isinstance(result.get("price_diff_vnd"), int)
                                     and args.get("action") in ("exchange_size", "exchange_product") else None),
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
        if name == "pricing__quote_order" and not result.get("error"):
            for u in result.get("units") or []:
                if u.get("sku") and u["sku"] not in out:
                    out[u["sku"]] = {"sku": u["sku"], "name": names.get(u["sku"], u["sku"]), "price_quoted_vnd": u.get("final_price_vnd")}
    return list(out.values())


def transcript(messages: list[BaseMessage]) -> str:
    """Customer lines and final agent replies, phone and long numbers masked."""
    finals = {turn: reply for turn, _, reply in final_replies(messages)}
    lines, turn = [], 0
    if 0 in finals:
        lines.append(f"Turn 0 Agent: {mask(finals[0].text, {}, [])}")
    for m in messages:
        if isinstance(m, HumanMessage):
            turn += 1
            lines.append(f"Turn {turn} Khách: {mask(m.text, {}, [])}")
            if turn in finals:
                lines.append(f"Turn {turn} Agent: {mask(finals[turn].text, {}, [])}")
    return "\n".join(lines)


def message_fingerprint(messages: list[BaseMessage]) -> str:
    """Identify the checkpoint actually inspected by consolidation."""
    relevant = []
    for message in messages:
        if isinstance(message, AIMessage):
            relevant.append(("ai", message.content, message.tool_calls, message.response_metadata.get("fallback")))
        elif isinstance(message, HumanMessage):
            relevant.append(("human", message.content))
        elif isinstance(message, ToolMessage):
            relevant.append(("tool", message.content, message.tool_call_id))
    data = json.dumps(relevant, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def final_replies(messages: list[BaseMessage]) -> list[tuple[int, str | None, AIMessage]]:
    """Final non-tool AI reply for each customer turn, plus an orphan reply if present."""
    turns, customer, final, turn = [], None, None, 0
    for message in messages:
        if isinstance(message, HumanMessage):
            if final is not None:
                turns.append((turn, customer, final))
            turn += 1
            customer, final = message.text, None
        elif isinstance(message, AIMessage) and message.text and not message.tool_calls:
            final = message
    if final is not None:
        turns.append((turn, customer, final))
    return turns


EXTRACT_SYSTEM = """You read one finished Vietnamese sales call and write what must be remembered for the next call.
Return only JSON:
{"facts": {"<key>": <value>}, "considering": [{"sku": "<sku>", "reason": "..."}], "blockers": ["..."],
 "resolved": ["<id>"], "open_questions": ["..."],
 "uncertain_cases": [{"question": "...", "turn": 1, "answered_later_turn": null}],
 "objections": [{"type": "<objection>", "text": "...", "handling": "...", "resolved": false, "turn": 1}],
 "commitments": [{"text": "...", "quote": "...", "turn": 1}],
 "sentiment": {"value": "<sentiment>", "reason": "..."},
 "summary": "...", "outcome": "<outcome>"}
- facts: only what the customer clearly stated about themselves, only these keys: KEYS.
  address only when the customer gave a delivery address (street / ward / district); never a name.
  decision_maker only when ANOTHER person must agree before buying ("chồng", "mẹ", "sếp"); never the customer
  themself, their name, or true/false; leave it out when the customer decides alone.
  size / color: ONE value, the one the customer settled on last (moved from "M đen" to "L be" → size "L",
  color "be"); never a list such as "M, L".
  Numbers as plain integers (room_area_m2: 25), booleans as true/false. budget_vnd: integer, or a string
  starting with "~" when the customer gave it loosely ("tầm", "khoảng", "cỡ"): "~5000000".
- considering: products from `quoted` the customer is still choosing between (never a spare part or accessory
  asked about for a product, such as a replacement filter: list the product itself), most likely first, with a short
  Vietnamese reason tied to what the customer said (e.g. "có khóa trẻ em, hợp nhà có bé"). Leave out products
  only mentioned in passing or ruled out. [] when nothing is left to choose (e.g. an order was placed).
  The product the customer asked about by name stays first unless the customer moved away from it; a product the
  agent suggested counts only when the customer showed interest in it.
- blockers: reasons the customer gave for not buying yet, short Vietnamese phrases (e.g. "cần hỏi ý chồng",
  "chê giá cao", "đang so giá bên khác"). Not "will call back", "not decided yet", or details the agent still
  needs (address, size); return [] when the customer gave no reason.
- resolved: ids from `earlier_open_items` that this call settled (e.g. the husband agreed).
- open_questions: ONLY genuine customer questions or concerns the agent still could not answer by the end of the call (exclude questions asked BY the agent to the customer, greetings, closing cues, or routine medical/human-request handoffs without a product/policy knowledge gap). Return [] if all customer questions were answered.
- uncertain_cases: use ONLY `final_replies`, never earlier draft or pre-tool text in transcript. Include ONLY genuine customer questions or concerns where the agent expressed uncertainty or lacked knowledge at any turn (never questions asked BY the agent, greetings, or routine medical/human-request handoffs), including those answered later. Use the numbered uncertainty turn; answered_later_turn is a later turn with a substantive answer, or null.
  A promise to check or handoff is not an answer. Return [] when no such cases were observed.
- objections: each reason to hesitate the customer voiced, in call order. type: OBJECTIONS. text: the customer's
  point in a short Vietnamese phrase. handling: what the agent actually did about it, from `final_replies` ("báo KM
  còn hiệu lực", "hẹn gọi lại sau khi hỏi chồng"), "" when it was not handled. resolved: true only when the customer
  accepted. turn: the customer turn.
- commitments: what the AGENT promised to do or give this customer ("giao trong 2 ngày", "10h mai em gọi lại", "giữ
  giá tới cuối tuần"). quote: the exact words from that turn's `final_replies` agent text. Not prices or product facts.
- sentiment: the customer's mood at the end, one of SENTIMENTS, with the words or behaviour that show it.
- summary: 1-3 Vietnamese sentences: what the customer wanted, what was advised/quoted, how it ended.
- outcome: one of OUTCOMES (hen_goi_lai = will call back / think more, chot_don = order placed,
  tu_choi = declined, chuyen_may = transferred to a human, khac = other)."""


def _rows(raw) -> list[dict]:
    return [r for r in raw if isinstance(r, dict)] if isinstance(raw, list) else []


def _turn(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def _objections(raw) -> list[dict]:
    return [{"type": r["type"], "text": str(r["text"]).strip()[:200], "handling": str(r.get("handling") or "").strip()[:200],
             "resolved": r.get("resolved") is True, "turn": _turn(r.get("turn"))}
            for r in _rows(raw) if r.get("type") in OBJECTION_TYPES and str(r.get("text") or "").strip()]


def _commitments(raw, replies: dict[int, str]) -> list[dict]:
    """Promises whose quote really is in the agent's reply of that turn: a promise nobody made is not remembered."""
    out = []
    for r in _rows(raw):
        text, quote, turn = str(r.get("text") or "").strip(), str(r.get("quote") or "").strip(), _turn(r.get("turn"))
        if text and len(fold(quote)) >= 6 and fold(quote) in fold(replies.get(turn, "")):
            out.append({"text": text[:200], "quote": quote[:300], "turn": turn})
    return out


def _sentiment(raw) -> dict | None:
    if not isinstance(raw, dict) or raw.get("value") not in SENTIMENTS:
        return None
    return {"value": raw["value"], "reason": str(raw.get("reason") or "").strip()[:200]}


def _parse(text: str, config: MemoryConfig, open_ids: set[str], skus: set[str] = frozenset(),
           replies: dict[int, str] | None = None) -> Extracted:
    """Model reply → `Extracted`; unknown keys, ids, SKUs and outcomes are dropped. `replies`: turn → what the agent
    said (masked), the source a commitment must quote."""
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
    raw_questions = data.get("open_questions")
    if "open_questions" not in data:
        questions_status = "missing"
    elif not isinstance(raw_questions, list) or any(
        not isinstance(q, str) or not q.strip() for q in raw_questions
    ):
        questions_status = "invalid"
    else:
        questions_status = "valid"
    texts = lambda k: [str(x).strip() for x in data.get(k) or [] if str(x).strip()]  # noqa: E731
    considering, seen = [], set()
    for c in data.get("considering") or []:
        if isinstance(c, dict) and c.get("sku") in skus and c["sku"] not in seen and not variants.is_accessory(c["sku"]):
            seen.add(c["sku"])
            considering.append({"sku": c["sku"], "reason": str(c.get("reason") or "").strip()})
    return Extracted(
        objections=_objections(data.get("objections")), commitments=_commitments(data.get("commitments"), replies or {}),
        sentiment=_sentiment(data.get("sentiment")),
        facts=facts, blockers=texts("blockers"), resolved=[i for i in texts("resolved") if i in open_ids],
        questions=[q.strip() for q in raw_questions] if questions_status == "valid" else [], considering=considering,
        open_questions=[q.strip() for q in raw_questions] if questions_status == "valid" else None,
        open_questions_status=questions_status,
        uncertain_cases=data.get("uncertain_cases") if isinstance(data.get("uncertain_cases"), list) else None,
        summary=str(data.get("summary") or "").strip(), outcome=outcome,
    )


async def extract(model: BaseChatModel, messages: list[BaseMessage], open_items: list[dict],
                  config: MemoryConfig | None = None) -> Extracted:
    """One model call; any failure → empty `Extracted` with `summary=None`."""
    config = config or MemoryConfig()
    system = EXTRACT_SYSTEM.replace("KEYS", ", ".join(config.ttl_days) + fact_notes()).replace("OUTCOMES", ", ".join(OUTCOMES))
    system = system.replace("OBJECTIONS", ", ".join(OBJECTION_TYPES)).replace("SENTIMENTS", ", ".join(SENTIMENTS))
    earlier = [{"id": e["id"], "type": e["type"], "text": e["payload"].get("text")} for e in open_items]
    products = quoted(messages)
    final = [{"turn": n, "customer": mask(customer, {}, []) if customer else None,
              "agent": mask(reply.text, {}, [])} for n, customer, reply in final_replies(messages)]
    user = json.dumps({"earlier_open_items": earlier, "quoted": products, "transcript": transcript(messages),
                       "final_replies": final}, ensure_ascii=False)
    reply = None
    try:
        reply = await model.ainvoke([SystemMessage(system), HumanMessage(user)])
        out = _parse(reply.text, config, {e["id"] for e in open_items}, {p["sku"] for p in products},
                     {f["turn"]: f["agent"] for f in final})
    except Exception:  # model error or bad JSON
        out = Extracted()
    out.usage = usage.of_message(reply)
    return out


def skip_reason(customer: dict, messages: list[BaseMessage]) -> str | None:
    """Why `consolidate` writes nothing the model is needed for: unconfirmed speaker or a deletion request."""
    if not new_caller(customer) and (customer.get("status") != "known" or customer.get("provisional")):
        return "not_known"
    if any(name == DELETE_TOOL for _, name, _, _ in tool_calls(messages)):
        return "delete"
    return None


async def extract_call(memory, model: BaseChatModel, *, session_id: str, customer: dict,
                       messages: list[BaseMessage]) -> Extracted | None:
    """End-of-call extraction on the agent side; None when `consolidate` will not need it (skipped, deletion
    request, session already written). `memory`: `LongTermMemory` or `MemoryProxy` (reads only)."""
    if skip_reason(customer, messages) or await memory.episodes.get(session_id) is not None:
        return None
    customer_id = customer.get("customer_id")
    if new_caller(customer) and customer.get("source") == "phone":  # registered at write time; earlier calls from this phone keep their open items
        customer_id = await memory.new_customer_id(customer["phone"]) or customer_id
    open_items = await memory.episodes.open_items(customer_id) if customer_id else []
    config = getattr(memory.profile, "config", None) or MemoryConfig()
    return await extract(model, messages, open_items, config)


def extracted_to_dict(extracted: Extracted | None) -> dict | None:
    return None if extracted is None else asdict(extracted)


def extracted_from_dict(data: dict | None) -> Extracted | None:
    return None if data is None else Extracted(**{k: v for k, v in data.items() if k in Extracted.__dataclass_fields__})


def channel_of(identity: dict) -> str:
    """BTC channel from the gateway identity: fb → chat_fanpage, zalo → zalo_oa, else hotline."""
    if identity.get("fb_id"):
        return "chat_fanpage"
    if identity.get("zalo_id"):
        return "zalo_oa"
    return "hotline"


END = 10**6  # turn of facts from the end-of-call extraction: after every turn


async def _reconcile_variant(memory: LongTermMemory, session_id: str, variant_at: list[tuple[int, str]],
                             last_value: dict[str, str], last_turn: dict[str, int], result, write) -> None:
    """Keep one chosen variant: a size / colour the customer settled on after the latest variant SKU of the call
    replaces that SKU (J051: "M đen" quoted at turn 1, "L be" chosen at turn 3, the next call must not order M đen).

    The matching variant of the same product is written as a `fact_stated` `variant_sku` event (the brief shows the
    latest one) and a `supersede` write with `previous`, at the turn of the change. Nothing is written when the
    variant already matches, when the change came before the latest SKU (the agent quoted the new choice), or when
    the catalog has no such variant (size and colour in the profile still hold the customer's choice).
    """
    if not variant_at:
        return
    at, current = max(variant_at, key=lambda x: x[0])
    size, color = last_value.get("size"), last_value.get("color")
    changed = max((last_turn[k] for k in ("size", "color") if k in last_turn), default=-1)
    if changed < at or variants.matches(current, size, color):
        return
    chosen = variants.resolve(current, size, color)
    if not chosen or chosen == current:
        return
    turn = None if changed == END else changed
    payload = {"key": "variant_sku", "value": chosen, "previous": current, "why": "size_color_changed"}
    await memory.episodes.add_event(session_id, "fact_stated", payload, source="llm", turn=turn)
    result.events.append({"type": "fact_stated", "payload": payload, "turn": turn, "source": "llm"})
    write("variant_sku", chosen, "supersede", turn, previous=current)


def new_caller(customer: dict) -> bool:
    """A caller the CRM does not know, identifiable from the call itself: the phone they called from, or the
    Fanpage / Zalo account they wrote from (J084: a new customer asks on Fanpage first, then calls)."""
    if customer.get("status") != "unknown":
        return False
    if customer.get("source") == "phone":
        return bool(customer.get("phone"))
    return customer.get("source") in ("fb_id", "zalo_id")


@step("memory.consolidate", drop=("memory", "model", "messages"))
async def consolidate(
    memory: LongTermMemory, model: BaseChatModel | None = None, *, session_id: str, customer: dict, channel: str,
    on: str, messages: list[BaseMessage], turn_notes: dict | None = None, vault: dict | None = None,
    extracted: Extracted | None = None,
) -> ConsolidateResult:
    """Write one call into long-term memory, or delete the customer's memory after a confirmed request (QT-06).

    `extracted`: the agent-side extraction (`extract_call`). Without it, `model` extracts here (tests, scripts);
    with neither, events and turn-note facts are written and the episode stays open for `core.memory.sweep`.

    `turn_notes`: `CallState.turn_notes` (facts per turn). `vault`: PII vault, so an `[ADDRESS_n]` token is
    stored and reported (writes list = BTC `memory_writes`) as the real address; messages keep the token.
    Falsy result when skipped (not a known customer, or already written).
    """
    result = ConsolidateResult()
    if new_caller(customer):
        if customer.get("source") == "phone":
            # not in the CRM, called from one phone: kept under the id registered for that phone
            customer = {**customer, "customer_id": await memory.register_new_customer(customer["phone"], customer["customer_id"], on)}
    elif customer.get("status") != "known" or customer.get("provisional"):
        return result  # shared phone / unconfirmed speaker: nothing is written (no memory poisoning)
    customer_id = customer["customer_id"]
    if await memory.episodes.get(session_id) is not None:
        return result
    calls = tool_calls(messages)
    if any(name == DELETE_TOOL for _, name, _, _ in calls):
        await memory.forget(customer_id, on)  # QT-06: nothing from this call is written either
        turn = next(t for t, name, _, _ in calls if name == DELETE_TOOL)
        result.deleted = True
        result.writes.append({"key": "*", "value": None, "op": "delete", "source": f"{session_id}#turn{turn}",
                              "customer_id": customer_id})
        return result
    open_items = await memory.episodes.open_items(customer_id)
    if extracted is None:
        extracted = await extract(model, messages, open_items, memory.profile.config) if model is not None else Extracted()
    result.open_questions = extracted.open_questions
    result.open_questions_status = extracted.open_questions_status
    result.uncertain_cases = extracted.uncertain_cases
    result.message_fingerprint = message_fingerprint(messages)
    result.usage = extracted.usage
    events = tool_events(messages, on)
    source = lambda turn: f"{session_id}#turn{turn}" if turn is not None else f"{session_id}#end"  # noqa: E731

    def write(key: str, value, op: str, turn: int | None, **extra) -> None:
        # The writes list is the BTC trace `memory_writes`: `memory_expectation` compares real values ("12 Láng Hạ"),
        # so an address token is restored from the vault here (messages and turn notes keep the token).
        if key == "address" and vault:
            value = vault.get(value, value)
            if "previous" in extra:
                extra["previous"] = vault.get(extra["previous"], extra["previous"])
        result.writes.append({"key": key, "value": value, "op": op, "source": source(turn), "customer_id": customer_id,
                              **extra})

    await memory.episodes.open(session_id, customer_id, channel, on)
    for event in events:
        await memory.episodes.add_event(session_id, event.type, event.payload, source="tool", turn=event.turn)
        result.events.append({"type": event.type, "payload": event.payload, "turn": event.turn, "source": "tool"})
        for payload_key, slot in EVENT_SLOTS.get(event.type, ()):
            value = event.payload.get(payload_key)
            if value not in (None, "", []):
                write(slot, value[0] if isinstance(value, list) else value, "set", event.turn)

    # Profile facts: turn notes first (with their turn), then end-of-call extraction for slots not covered.
    facts = turn_facts(turn_notes)
    covered = {key for _, key, _ in facts}
    facts += [(None, key, value) for key, value in extracted.facts.items() if key not in covered]
    last_value: dict[str, str] = {}
    last_turn: dict[str, int] = {}  # turn the final value was said (END for the end-of-call extraction)
    seen_call_facts: dict[str, str] = {}
    # Variant SKUs of this call with their turn: quotes, orders, exchanges and what the agent said.
    variant_at = [(e.turn if e.turn is not None else END, sku) for e in events
                  for sku in (e.payload.get("sku"), e.payload.get("new_variant_sku")) if variants.variant_of(sku)]
    for turn, key, value in facts:
        if key in CALL_FACTS:  # facts of this call: events, not profile; the next brief carries them over
            if not VALID[key](value) or seen_call_facts.get(key) == value:
                continue
            seen_call_facts[key] = value
            if key == "variant_sku" and variants.variant_of(value):
                variant_at.append((turn if turn is not None else END, value))
            if key == "competitor_price_vnd":
                payload = {"price_vnd": int(value)}
                await memory.episodes.add_event(session_id, "competitor_price", payload, source="llm", turn=turn)
            else:
                payload = {"key": key, "value": value}
                await memory.episodes.add_event(session_id, "fact_stated", payload, source="llm", turn=turn)
            result.events.append({"type": "competitor_price" if key == "competitor_price_vnd" else "fact_stated",
                                  "payload": payload, "turn": turn, "source": "llm"})
            write(key, int(value) if key == "competitor_price_vnd" else value, "set", turn)
            continue
        if not memory.profile.config.is_allowed_key(key) or not VALID.get(key, lambda _: True)(value):
            continue
        if key in last_value and last_value[key] != value:  # changed their mind within the call
            write(key, value, "supersede", turn, previous=last_value[key])
        elif key not in last_value:
            write(key, value, "set", turn)
        if last_value.get(key) != value:
            last_turn[key] = turn if turn is not None else END
        last_value[key] = value
    for key, value in last_value.items():
        stored = value
        if key == "address" and vault and value in vault:
            stored = vault[value]  # real address in the internal store (and in the writes list, see `write`)
        turn = last_turn.get(key)
        turn = None if turn == END else turn
        _id, op, previous = await memory.profile.write(customer_id, key, stored, on, session_id,
                                                       "llm" if turn is None else "turn", turn)
        if op == "supersede" and previous != stored:
            last = next(w for w in reversed(result.writes) if w["key"] == key and w["op"] in ("set", "supersede"))
            last["op"] = "supersede"
            last.setdefault("previous", previous)

    await _reconcile_variant(memory, session_id, variant_at, last_value, last_turn, result, write)

    for rank, c in enumerate(extracted.considering, 1):
        await memory.episodes.add_event(session_id, "product_advised", {**c, "rank": rank}, source="llm")
    if not extracted.considering and not any(e.type == "product_advised" for e in events):
        # Advised from the docs with no quote (E11): remember the products the customer named, so the next brief has them.
        said = " ".join(m.text for m in messages if isinstance(m, HumanMessage))
        for rank, sku in enumerate(variants.named_products(said)[:NAMED_PRODUCTS_MAX], 1):
            payload = {"sku": sku, "reason": "khách hỏi đúng tên mẫu, chưa báo giá", "rank": rank}
            await memory.episodes.add_event(session_id, "product_advised", payload, source="rule")
            result.events.append({"type": "product_advised", "payload": payload, "turn": None, "source": "rule"})
            write("product_advised", sku, "set", None)
    open_texts = [e["payload"].get("text") or "" for e in open_items if e["type"] == "blocker_raised"]
    for text in extracted.blockers:
        if any(same_item(text, t) for t in open_texts):
            continue  # still the same blocker as an earlier call: not raised twice
        await memory.episodes.add_event(session_id, "blocker_raised", {"text": text}, source="llm")
        result.events.append({"type": "blocker_raised", "payload": {"text": text}, "turn": None, "source": "llm"})
        write("blocker", text, "set", None)
        open_texts.append(text)
    for text in extracted.questions:
        await memory.episodes.add_event(session_id, "question_open", {"text": text}, source="llm")
    moments = [("objection", o) for o in extracted.objections] + [("commitment_made", c) for c in extracted.commitments]
    moments += [("sentiment", {**extracted.sentiment, "turn": None})] if extracted.sentiment else []
    for kind, item in moments:
        turn = item.get("turn")
        payload = {k: mask(v, {}, []) if isinstance(v, str) else v for k, v in item.items() if k != "turn"}
        await memory.episodes.add_event(session_id, kind, payload, source="llm", turn=turn)
        result.events.append({"type": kind, "payload": payload, "turn": turn, "source": "llm"})
    kinds = {e["id"]: e["type"] for e in open_items}
    for ref in extracted.resolved:
        closing = "blocker_resolved" if kinds[ref] == "blocker_raised" else "question_answered"
        await memory.episodes.add_event(session_id, closing, {}, source="llm", ref_event_id=ref)
        if kinds[ref] == "blocker_raised":
            text = next((e["payload"].get("text") for e in open_items if e["id"] == ref), None)
            write("blocker", text, "delete", None)
    outcome = outcome_from_tools(events) or extracted.outcome
    result.outcome = outcome
    if extracted.summary is not None:
        await memory.episodes.close(session_id, mask(extracted.summary, {}, []), outcome)
        result.summary_ok = True
    result.written = True
    return result
