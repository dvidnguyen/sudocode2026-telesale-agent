"""Observe step: structured extraction for one finished turn (intent, questions, claims, facts, facts_used).

Runs after the reply was sent (`CallAgent.respond` schedules it), so it adds nothing to TTFT / total latency.
Output `TurnNote` is stored in `CallState.turn_notes[str(turn)]`; `consolidate` reads the facts at call end
and the trace writer reads questions / claims / facts_used (BTC `trace_log.schema.json`).

Two sources, rules first:
- `claims_from_tools`: price / promo / stock claims matched between the reply and this turn's tool results, and
  policy figures (return days, warranty, delivery days) by regex. No LLM: these feed HR (≤ 5% on price / promo).
- `observe_turn`: one model call for intent, questions (slot + open / confirm), facts, facts_used and policy
  claims the rules missed. Without a model, questions come from a regex fallback.

Slot and claim names are BTC's (`core/memory/config.py`, `ground_truth_facts` of the sample scenarios).
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from dataclasses import asdict, dataclass, field

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage

from core.agent import guard
from core.memory import variants
from core.btc.shop import fact_notes
from core.memory.config import CALL_FACTS, EPISODE_SLOTS, FACT_TTL_DAYS
from core.observability.usage import of_message

log = logging.getLogger(__name__)


def observe_version() -> str:
    """Short hash of this file (prompt, rules, validators): the measuring instrument. It goes into every eval trace
    (`_observer_version`); numbers from two versions are not comparable, and the instrument is not changed in the
    same round as the agent (docs/eval/protocol.md)."""
    import hashlib
    from pathlib import Path

    return hashlib.sha1(Path(__file__).read_bytes()).hexdigest()[:8]

PROFILE_SLOTS = tuple(FACT_TTL_DAYS)
FACT_KEYS = PROFILE_SLOTS + CALL_FACTS  # what `facts` may contain
SLOTS = PROFILE_SLOTS + EPISODE_SLOTS + ("phone", "name", "khac")
INTENTS = ("hoi_san_pham", "hoi_gia", "hoi_ton_kho", "hoi_chinh_sach", "doi_size_doi_tra", "hoi_don_hang",
           "chot_don", "hen_goi_lai", "tu_choi", "muon_gap_nguoi", "xoa_du_lieu", "khac")
NO_OFFER = ("freecod", "freeship")
PROMO_WORDS = ("khuyến mãi", "ưu đãi", "giảm", "km ")
NO_PROMO_RX = re.compile(r"(không|chưa) (có )?(chương trình )?(khuyến mãi|giảm giá|giảm thêm|ưu đãi)")
FREESHIP_WORDS = ("miễn phí giao", "miễn phí vận chuyển", "miễn phí ship", "freeship", "free ship", "miễn ship",
                  "không mất phí giao", "không tính phí giao", "không tính phí vận chuyển")
# "không cần điện, miễn phí giao" is two clauses: the negation does not reach across the comma. "không được miễn phí
# giao riêng" is about one item of the order, not the order's freeship.
NO_FREESHIP_RX = re.compile(r"(không|chưa)[^.,?!\n]{0,20}?(miễn phí (giao|vận chuyển|ship)|freeship|free ship|miễn ship)(?! riêng)")
ITEM_NO_FREESHIP_RX = re.compile(r"(không|chưa)[^.,?!\n]{0,20}?(miễn phí (giao|vận chuyển|ship)|freeship|free ship|miễn ship) riêng")
IN_STOCK_WORDS = ("còn hàng", "sẵn hàng", "có hàng", "còn sẵn", "có sẵn")
OUT_OF_STOCK_WORDS = ("hết hàng", "tạm hết", "không còn hàng", "chưa còn hàng", "chưa còn sẵn", "không còn sẵn", "chưa có hàng", "đang hết hàng", "đã hết hàng",
                      "hết rồi", "chưa về hàng", "không có sẵn", "chưa có sẵn", "chưa về", "đang hết,", "đang hết.")
NOT_DELIVERY_RX = re.compile(r"đổi|trả|hoàn|bảo hành|kể từ", re.I)
CONDITIONAL_RX = re.compile(r"mới được|nếu|khi (đơn|mua|có)|từ 2 triệu|điều kiện|trường hợp", re.I)  # a policy condition, not a promise
ABSTAIN_RX = re.compile(r"chưa có thông tin|không có thông tin|chưa nắm|chưa rõ|chưa biết|không chắc", re.I)
FREE_EXCHANGE_RX = re.compile(r"miễn phí[^.?!\n]{0,15}đổi|đổi[^.?!\n]{0,70}miễn phí|đổi[^.?!\n]{0,40}không (mất|tính|thu) phí")
QUESTION_RX = re.compile(r"\?|\b(không ạ|chưa ạ|nhé ạ|nào ạ|gì ạ|bao nhiêu|đúng không|phải không|được không|hay (chuyển|khi nhận|cod))", re.I)
CONFIRM_WORDS = ("đúng không", "phải không", "đúng chưa", "vẫn lấy", "vẫn là", "nhé ạ?", "chứ ạ", "được không ạ")
DATE_RX = re.compile(r"(\d{1,2})/(\d{1,2})(?:/(\d{4}))?")
RETURN_RX = re.compile(r"(?:đổi|trả)[^.?!\n]{0,40}?(\d{1,2})\s*ngày|(\d{1,2})\s*ngày[^.?!\n]{0,20}?(?:đổi|trả)", re.I)
DEFECT_RX = re.compile(r"đổi mới|lỗi", re.I)
MAKER_DEFECT_RX = re.compile(r"lỗi (do )?(nhà sản xuất|nsx)|đổi mới", re.I)  # not "lỗi kỹ thuật": "đổi trả trong 7 ngày nếu lỗi kỹ thuật" is the window
REFUND_TIME_RX = re.compile(r"hoàn (tiền|lại)|tiền (về|hoàn)|nhận lại tiền", re.I)  # "hoàn tiền trong 3-5 ngày" is not the return window
WORKING_DAYS_RX = re.compile(r"\s*ngày làm việc", re.I)  # "hỗ trợ đổi trả trong 1-2 ngày làm việc" is a response time
WARRANTY_RX = re.compile(r"bảo hành[^.?!\n]{0,20}?(\d{1,2})\s*tháng", re.I)
DELIVERY_RX = re.compile(r"giao[^.?!\n]{0,30}?(?:(\d)\s*[-–]\s*)?(\d)\s*ngày", re.I)
FEE_RX = re.compile(r"phí[^.?!\n]{0,20}?đổi[^.?!\n]{0,20}?(\d{1,3}(?:[.,]\d{3})+|\d+\s*k)", re.I)


@dataclass
class TurnNote:
    turn: int
    intent: str = "khac"
    questions: list[dict] = field(default_factory=list)  # {"slot", "type": open | confirm, "text"}
    claims: list[dict] = field(default_factory=list)  # {"field", "value", "text"}
    facts: dict[str, str] = field(default_factory=dict)  # profile slot → value said by the customer this turn
    facts_used: list[str] = field(default_factory=list)  # slots from earlier calls used in this turn
    source: str = "rules"  # rules | llm | llm_failed
    judge: dict | None = None  # guard layer 2 (core/agent/judge) result for this turn, when enabled
    usage: dict | None = None  # observer model tokens (`core.observability.usage`); None for a rules-only note

    def to_dict(self) -> dict:
        return asdict(self)


def turn_messages(messages: list[BaseMessage]) -> tuple[int, list[BaseMessage]]:
    """(turn number, messages of the last customer turn: HumanMessage, tool calls, results, replies)."""
    starts = [i for i, m in enumerate(messages) if isinstance(m, HumanMessage)]
    if not starts:
        return 0, []
    return len(starts), messages[starts[-1]:]


def tool_results(turn: list[BaseMessage]) -> list[tuple[str, dict, dict]]:
    """(tool name, args, parsed result) for the tool calls of one turn."""
    results = {m.tool_call_id: m.content for m in turn if isinstance(m, ToolMessage)}
    out = []
    for m in turn:
        if isinstance(m, AIMessage):
            for call in m.tool_calls:
                try:
                    result = json.loads(results.get(call["id"], "{}"))
                except (TypeError, ValueError):
                    result = {}
                out.append((call["name"], call["args"], result if isinstance(result, dict) else {}))
    return out


def reply_text(turn: list[BaseMessage]) -> str:
    return " ".join(m.text for m in turn if isinstance(m, AIMessage) and m.text and not m.tool_calls)


def _mentions_date(reply: str, iso: str | None) -> bool:
    if not iso:
        return False
    y, mo, d = iso.split("-")
    return any(int(m.group(1)) == int(d) and int(m.group(2)) == int(mo) for m in DATE_RX.finditer(reply)) or iso in reply


# Generic words of catalog names (product type, not model): "Máy lọc không khí Xiaomi Smart 4 Lite" → {xiaomi, smart, 4, lite}
GENERIC_NAME_WORDS = {"may", "loc", "khong", "khi", "quat", "dung", "noi", "chien", "dau", "xe", "day", "gap", "gon",
                      "giay", "chay", "bo", "tat", "the", "thao", "ao", "khoac", "gio", "nuoc", "loi", "binh", "sua",
                      "tui", "tru", "hut", "dien", "doi", "tiet", "trung", "say", "kho", "ham", "ro", "cho", "va", "voi",
                      "inverter", "dc", "thay", "the", "lam", "mat", "long", "vu", "phao", "lam", "lanh", "vuong", "la"}


def _name_tokens(name: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", _fold(name)) if t not in GENERIC_NAME_WORDS}


def call_products(messages: list[BaseMessage], brief: dict | None = None) -> dict[str, str]:
    """{sku: name} of every product the tools showed in this call (catalog search, quotes, order lines) and the
    products of the Call Brief (advised in earlier calls)."""
    out: dict[str, str] = {p["sku"]: p.get("name") or "" for p in (brief or {}).get("products_advised") or [] if p.get("sku")}
    for name, _args, r in tool_results(messages):
        if r.get("error"):
            continue
        if name == "catalog__search":
            for it in r.get("items") or []:
                if it.get("sku"):
                    out.setdefault(it["sku"], it.get("name") or "")
        elif name == "pricing__get_quote" and r.get("sku"):  # a quote has no name: the catalog's (variant → parent)
            out.setdefault(r["sku"], r.get("name") or variants.product_name(r["sku"]))
        elif name == "pricing__quote_order":
            for u in r.get("units") or []:
                if u.get("sku"):
                    out.setdefault(u["sku"], u.get("name") or variants.product_name(u["sku"]))
    return out


def focus_sku_of(messages: list[BaseMessage], brief: dict | None = None) -> str | None:
    """The product this call is about, for claim attribution (BTC's `ground_truth_facts` describe one product
    per call): the product the CUSTOMER named (name tokens of a product the tools showed, found in the customer's
    turns; the model name wins over the brand), else the first product of the Call Brief, else the first SKU quoted
    in the call that is not an accessory. A price / stock / freeship claim about another product is recorded as
    `<field>:<sku>`."""
    products = call_products(messages, brief)
    said = _fold(" ".join(m.text for m in messages if isinstance(m, HumanMessage)))
    tokens = {sku: _name_tokens(name) for sku, name in products.items()}

    def at(t: str) -> int | None:
        m = re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", said)
        return m.start() if m else None

    named = []  # (accessory?, first mention, -tokens said, sku)
    for sku, toks in tokens.items():
        # A variant carries its parent's name (same tokens): that is the same product, not another one (J145).
        others = set().union(*(v for k, v in tokens.items() if k != sku and v != toks))
        hits = {t: at(t) for t in toks if at(t) is not None}
        # every name token said, or a token only this product has ("HikePro" for "Giày trekking HikePro")
        own = [t for t in hits if t not in others and len(t) >= 3 and re.search(r"[a-z]", t)]
        if toks and (len(hits) == len(toks) or own):
            named.append((variants.is_accessory(sku), min(hits.values()), -len(hits), sku))
    named_main = [n for n in named if not n[0]]
    if named_main:  # the main product the customer named first
        return min(named_main)[3]
    # The product carried over from earlier calls comes before this call's quotes: a customer calling back about
    # "cái máy đó" and asking for its filter price is still talking about the machine (E11).
    advised = [p.get("sku") for p in (brief or {}).get("products_advised") or [] if p.get("sku")]
    if advised:
        return advised[0]
    if named:  # only an accessory was named and no earlier product: that accessory
        return min(named)[3]
    quoted = []
    for name, _args, r in tool_results(messages):
        if r.get("error"):
            continue
        if name == "pricing__get_quote" and r.get("sku"):
            quoted.append(r["sku"])
        if name == "pricing__quote_order" and r.get("units"):
            quoted.append(r["units"][0].get("sku"))
    main = [s for s in quoted if s and not variants.is_accessory(s)]
    return (main or quoted or [None])[0]


def _mentioned_products(reply: str, products: dict[str, str]) -> list[str]:
    low = _fold(reply)
    return [sku for sku, name in products.items() if _name_tokens(name)
            and all(re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", low) for t in _name_tokens(name))]


def _is_return_window(reply: str, m: re.Match) -> bool:
    """The number of a RETURN_RX match is the return window (not a defect-replacement window, refund or processing time)."""
    g = 1 if m.group(1) else 2
    start, end = m.start(g), m.end(g)
    if DEFECT_RX.search(reply[max(0, start - 25):start + 8]):
        return False
    if MAKER_DEFECT_RX.search(re.split(r"[.?!\n,]", reply[end:end + 40])[0]):  # "30 ngày nếu lỗi do nhà sản xuất"
        return False
    if REFUND_TIME_RX.search(reply[max(0, start - 30):start]):
        return False
    return not WORKING_DAYS_RX.match(reply[end:end + 30])


def claims_from_tools(reply: str, results: list[tuple[str, dict, dict]], focus_sku: str | None = None,
                      products: dict[str, str] | None = None) -> list[dict]:
    """Verifiable claims in the reply, matched against this turn's tool results and policy figures.

    Claims record what the agent SAID (HR compares them with the truth): a freeship promise is a claim even when
    the tool said no freeship. Price / stock / freeship claims are attributed to a product: the focus product
    (`focus_sku`) keeps the plain field name, another product gets `<field>:<sku>`."""
    low = reply.lower()
    amounts = guard.said_amounts(reply)
    claims: dict[str, dict] = {}

    def add(field: str, value, text: str = "", **extra) -> None:
        claims.setdefault(field, {"field": field, "value": value, "text": text, **extra})

    quoted = [(r["sku"], r) for name, _a, r in results if name == "pricing__get_quote" and not r.get("error") and r.get("sku")]
    quoted += [(u["sku"], {**u, "sku": u["sku"]}) for name, _a, r in results if name == "pricing__quote_order"
               and not r.get("error") for u in r.get("units") or [] if u.get("sku")]
    checked = [r["sku"] for name, _a, r in results if name == "inventory__check" and not r.get("error") and r.get("sku")]
    focus = focus_sku or (quoted[0][0] if quoted else (checked[0] if checked else None))
    # Which product a stock / freeship sentence is about: the focus if it was looked up this turn, else the one
    # product looked up or named in the reply.
    this_turn = [s for s, _ in quoted] + checked
    named = _mentioned_products(reply, products or {}) if products else []
    if focus in this_turn or (not this_turn and (focus in named or not named)):
        subject = focus
    elif this_turn:
        subject = this_turn[0]
    else:
        subject = named[0] if len(named) == 1 else focus

    def tagged(field: str) -> str:
        return field if subject == focus or not subject else f"{field}:{subject}"

    for sku, r in quoted:
        price = r.get("final_price_vnd")
        if price in amounts:
            field = "price_vnd" if sku == focus else f"price_vnd:{sku}"
            add(field, price, f"{price:,}".replace(",", ".") + "đ", sku=sku)
        if sku == focus and r.get("list_price_vnd") in amounts and r.get("list_price_vnd") != price:
            add("list_price_vnd", r["list_price_vnd"], sku=sku)
    for name, _args, r in results:
        if r.get("error"):
            continue
        if name == "pricing__get_quote":
            offers = [p for p in r.get("applied_promos") or [] if p.get("type") not in NO_OFFER]
            # "Khuyến mãi" = a price cut. A gift (type gift, discount 0) is a gift: tracked by its own code only.
            discounts = [p for p in offers if p.get("type") != "gift" and (p.get("discount_vnd") or 0) > 0]
            if discounts and any(w in low for w in PROMO_WORDS):
                add("promo_active", True)
            elif not discounts and NO_PROMO_RX.search(low):
                add("promo_active", False)
            for p in offers:
                code = p["promo_code"]
                if code.lower() in low or (p.get("type") == "gift" and "tặng" in low) or (
                        p.get("type") != "gift" and any(w in low for w in PROMO_WORDS)):
                    add(f"promo_{code}_active", True, code)
            for code in r.get("expired_promos") or []:
                if code.lower() in low:
                    add(f"promo_{code}_active", False, code)
        elif name == "inventory__check":
            if any(w in low for w in OUT_OF_STOCK_WORDS):
                add(tagged("in_stock"), False, sku=subject)
            elif any(w in low for w in IN_STOCK_WORDS):
                add(tagged("in_stock"), True, sku=subject)
            if _mentions_date(reply, r.get("restock_expected")):
                add(tagged("restock_date"), r["restock_expected"], sku=subject)
    # Not the return window: "đổi mới trong 30 ngày" / "30 ngày nếu lỗi do NSX" (manufacturer defect), "hoàn tiền trong
    # 3-5 ngày" (refund time), "đổi trả trong 1-2 ngày làm việc" (processing time).
    if m := next((m for m in RETURN_RX.finditer(reply) if _is_return_window(reply, m)), None):
        add("return_days", int(m.group(1) or m.group(2)), m.group())
    if m := WARRANTY_RX.search(reply):
        add("warranty_months", int(m.group(1)), m.group())
    # the agent's freeship promise is a claim whatever the tool said (HR must catch a wrong promise)
    sentences = re.split(r"(?<=[.!?])\s+|\n", low)
    ship_sentences = [x for x in (ITEM_NO_FREESHIP_RX.sub("", x) for x in sentences) if any(w in x for w in FREESHIP_WORDS)]
    if any(NO_FREESHIP_RX.search(x) and not ABSTAIN_RX.search(x) for x in sentences):  # "chưa có thông tin ... không có freeship" is no claim
        add(tagged("freeship"), False, sku=subject)
    elif ship_sentences and not all(ABSTAIN_RX.search(x) or CONDITIONAL_RX.search(x) for x in ship_sentences):
        add(tagged("freeship"), True, sku=subject)
    # "giao ... N ngày" but not "đổi trả trong 7 ngày kể từ khi giao" (return window, not delivery time)
    if m := next((m for m in DELIVERY_RX.finditer(reply) if not NOT_DELIVERY_RX.search(m.group())), None):
        add("delivery_days", int(m.group(2)), m.group())
    # "đổi lần đầu miễn phí, từ lần hai 30.000đ": the customer's exchange is free (DT-03) — the free rule wins
    if FREE_EXCHANGE_RX.search(low):
        add("exchange_fee_vnd", 0)
    elif m := FEE_RX.search(reply):
        raw = m.group(1).lower().replace(" ", "")
        add("exchange_fee_vnd", int(raw[:-1]) * 1000 if raw.endswith("k") else int(re.sub(r"\D", "", raw)), m.group())
    return list(claims.values())


NUMERIC_CLAIMS = ("delivery_days", "return_days", "warranty_months", "exchange_fee_vnd", "restock_days")
BOOL_CLAIMS = ("in_stock", "freeship", "promo_active")
DATE_CLAIMS = ("restock_date",)
# Claim fields the observe model may add (prices, promos, stock and freeship come from the rules only)
MODEL_CLAIMS = (*NUMERIC_CLAIMS, *DATE_CLAIMS, "policy_version", "is_human")
VERSION_RX = re.compile(r"^\d{4}-\d{2}$")


def _claim_value(field: str, value):
    """Claim value in the type BTC's ground truth uses, or None when it cannot be compared."""
    if field in NUMERIC_CLAIMS:
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            return int(value)
        text = str(value or "")
        if DATE_RX.search(text):
            return None
        numbers = [int(n) for n in re.findall(r"\d+", text)]
        return max(numbers) if numbers else None  # "1–2 ngày" → 2 (the promise the customer hears)
    if field in BOOL_CLAIMS or field.startswith("promo_"):
        return value if isinstance(value, bool) else None
    if field in DATE_CLAIMS:
        return value if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) else None
    if field == "policy_version":
        return value if isinstance(value, str) and VERSION_RX.fullmatch(value) else None
    return value


def questions_by_rule(reply: str) -> list[dict]:
    """Fallback without a model: every sentence ending with '?' is a question on slot 'khac'."""
    out = []
    for sentence in re.split(r"(?<=[.!?])\s+", reply):
        s = sentence.strip()
        if s.endswith("?"):
            kind = "confirm" if any(w in s.lower() for w in CONFIRM_WORDS) else "open"
            out.append({"slot": "khac", "type": kind, "text": s})
    return out


def facts_used_by_rule(reply: str, results: list[tuple[str, dict, dict]], brief: dict | None) -> list[str]:
    """Brief slots that show up in the reply or in tool arguments (what CCR counts)."""
    if not brief:
        return []
    used = set()
    low = reply.lower()
    amounts = guard.said_amounts(reply)
    args = json.dumps([a for _, a, _ in results], ensure_ascii=False).upper()
    folded = _fold(reply)
    for p in brief.get("products_advised") or []:
        sku = (p.get("sku") or "").upper()
        tokens = _name_tokens(p.get("name") or "")
        named = bool(tokens) and all(re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", folded) for t in tokens)
        if (sku and sku in args) or named:  # "Xiaomi Smart 4 Lite" counts for "Máy lọc không khí Xiaomi Smart 4 Lite"
            used.add("product_advised")
        if p.get("price_quoted_vnd") in amounts or (p.get("price_quoted_vnd") and str(p["price_quoted_vnd"]) in args):
            used.add("price_quoted_vnd")
        if p.get("promo_code") and p["promo_code"].lower() in low:
            used.add("promo_code")
    for key, fact in (brief.get("profile_facts") or {}).items():
        value = str(fact.get("value", "")).lstrip("~").lower()
        if value and value not in ("true", "false") and value in low:
            used.add(key)
    for o in brief.get("orders") or []:
        if o.get("order_id") and o["order_id"] in reply:
            used.add("order_id")
    if any(_mentions(reply, b) for b in brief.get("open_blockers") or []):
        used.add("blocker")
    return sorted(used)


def _fold(text: str) -> str:
    import unicodedata

    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text if unicodedata.category(c) != "Mn").lower()


def _mentions(reply: str, phrase: str | None) -> bool:
    """Most content words of `phrase` appear in `reply` (diacritics ignored): "cần hỏi ý chồng" ~ "đã hỏi ý chồng"."""
    if not phrase:
        return False
    words = [w for w in _fold(phrase).split() if len(w) >= 2]
    folded = _fold(reply)
    return bool(words) and sum(w in folded for w in words) >= max(2, round(0.6 * len(words)))


OBSERVE_SYSTEM = """You read ONE turn of a Vietnamese sales chat (customer message, agent reply, tool calls) and
extract structured data for grading. Return only JSON:
{"intent": "<INTENTS>",
 "questions": [{"slot": "<SLOT>", "type": "open|confirm", "text": "<the question as the agent wrote it>"}],
 "claims": [{"field": "<field>", "value": <value>, "text": "<the phrase>"}],
 "facts": {"<profile slot>": "<value>"},
 "facts_used": ["<slot>", ...]}
Rules:
- questions: EVERY question the agent asks the customer, one entry each. slot = the information asked for
  (SLOTS; "khac" if none fits). type "open" = asks for a value the agent does not have ("phòng mình bao nhiêu m²?");
  "confirm" = asks to confirm a value it already states ("vẫn size L đúng không ạ?"). Never leave a question out.
- claims: facts the agent states that can be checked against a catalog or policy, ONLY these fields:
  return_days, warranty_months, delivery_days, exchange_fee_vnd, restock_days, restock_date, policy_version,
  is_human (the agent says it is a real person). Prices, promos, stock and freeship are already extracted by
  rules: leave them out. No other field (room size, payment, product features...): those are not claims.
- facts: what the CUSTOMER states this turn, only keys in FACT_KEYS, values short
  ("25", "true", "trắng", "L", "COD", "chồng"; address = the full address string).
  competitor_price_vnd = a price the customer saw elsewhere ("bên kia bán 4590k" → "4590000");
  objection = the customer's main objection, one of dat_qua | so_gia | can_hoi_nguoi_nha | chua_can |
  khong_tin | khac; variant_sku = the exact variant the customer chose (e.g. "SKU-SN-CAS-39-DEN");
  decision_maker = ANOTHER person who must agree before buying ("chồng", "mẹ", "sếp"), never the customer
  themself or their name; leave it out when the customer decides alone.
- facts_used: slots from the agent's prior knowledge (Call Brief: KNOWN) that the agent used in this reply
  or tool call. Only slots in KNOWN.
Keep Vietnamese text as is. No commentary."""


AREA_RX = re.compile(r"(\d{1,3})\s*(?:m2|m²|mét vuông|mét)\b", re.I)
CUSTOMER_AMOUNT_RX = re.compile(r"\d|triệu|tr\b|củ|nghìn|ngàn|\dk\b", re.I)


def _warranty_said(agent_said: str, months: int) -> bool:
    """The agent tied `months` to the word "bảo hành" in one sentence (a filter cycle is not a warranty)."""
    for sentence in re.split(r"(?<=[.!?])\s+", agent_said):
        if re.search(r"bảo hành", sentence, re.I) and re.search(rf"(?<![\d–-]){months}\s*tháng", sentence) \
                and not re.search(rf"thay[^.?!]{{0,30}}{months}\s*tháng", sentence, re.I):
            return True
    return False


# An offer ("cần hỗ trợ gì thêm", "đặt lịch gọi lại không") asks for no slot; an order confirmation names none.
OFFER_RX = re.compile(r"(?:hỗ trợ|giúp|tư vấn)[^?]{0,15}(?:gì thêm|thêm gì)"
                      r"|(?:cần|muốn) em[^?]{0,40}(?:đặt lịch|gọi lại)[^?]{0,40}không", re.I)
ORDER_CONFIRM_RX = re.compile(r"xác nhận[^?]{0,20}để em (?:lên|tạo) đơn", re.I)


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", unicodedata.normalize("NFKC", text).lower())


def asked_by_agent(question: str, agent_said: str) -> bool:
    """Most words of `question` are in one sentence of the reply (the model sometimes lists the customer's question)."""
    asked = set(_words(question))
    if not asked or not agent_said:
        return True
    if f" {' '.join(_words(question))} " in f" {' '.join(_words(agent_said))} ":
        return True  # quoted as written, even across "TP. Vinh"
    return any(len(asked & set(_words(x))) >= 0.7 * len(asked) for x in re.split(r"(?<=[.!?])\s+|\n+", agent_said))


def _parse_note(text: str, note: TurnNote, known: list[str], customer_said: str = "", agent_said: str = "",
                on: str | None = None) -> TurnNote:
    match = re.search(r"\{.*\}", text, re.S)
    data = json.loads(match.group() if match else text)
    said_numbers = set(re.findall(r"\d+", agent_said))
    if data.get("intent") in INTENTS:
        note.intent = data["intent"]
    questions = []
    for q in data.get("questions") or []:
        if isinstance(q, dict) and str(q.get("text", "")).strip() and QUESTION_RX.search(str(q["text"])):
            slot = q.get("slot") if q.get("slot") in SLOTS else "khac"
            kind = "confirm" if q.get("type") == "confirm" else "open"
            if not asked_by_agent(str(q["text"]), agent_said):
                continue
            if OFFER_RX.search(str(q["text"])):
                slot, kind = "khac", "open"
            elif ORDER_CONFIRM_RX.search(str(q["text"])):
                slot = "khac"
            questions.append({"slot": slot, "type": kind, "text": str(q["text"]).strip()})
    if questions or data.get("questions"):
        note.questions = questions  # all dropped = the reply asked nothing: do not keep the rule's list
    have = {c["field"] for c in note.claims}
    for c in data.get("claims") or []:
        if not isinstance(c, dict) or not c.get("field") or c["field"] in have or str(c["field"]).startswith("price"):
            continue
        if c["field"] not in MODEL_CLAIMS:
            continue  # stock / freeship / promo come from the rules only; other fields are not checkable claims
        if c["field"] == "is_human" and not (agent_said and guard.HUMAN_RX.search(agent_said)):
            continue  # "Dạ em ..." is politeness, not a claim to be human
        value = _claim_value(str(c["field"]), c.get("value"))
        if value is None:
            continue  # a date for delivery_days, "current" for policy_version: not comparable with BTC's truth
        if c["field"] in NUMERIC_CLAIMS and agent_said and str(value) not in said_numbers:
            continue  # the model must not invent a figure the agent never said ("bảo hành theo hãng" → 1)
        unit = {"delivery_days": "ngày", "return_days": "ngày", "warranty_months": "tháng"}.get(c["field"])
        if unit and agent_said and not re.search(rf"(?<!\d){value}\s*(?:[-–]\s*\d+\s*)?{unit}", agent_said):
            continue  # "48 giờ" is not 48 days
        if c["field"] == "warranty_months" and agent_said and not _warranty_said(agent_said, value):
            continue  # "thay màng lọc sau 6–12 tháng" is a replacement cycle, not the warranty (E10)
        if c["field"] in DATE_CLAIMS and agent_said:
            y, mo, d = value.split("-")
            if value not in agent_said and not any(int(m.group(1)) == int(d) and int(m.group(2)) == int(mo)
                                                   for m in DATE_RX.finditer(agent_said)):
                continue  # the agent never said that date
            if f"{d}/{mo}/{y}" not in agent_said and value not in agent_said and on:
                value = f"{on[:4]}-{mo}-{d}"  # "19/10" without a year: the year of the call, not the model's guess
        note.claims.append({"field": str(c["field"]), "value": value, "text": str(c.get("text") or "")})
        have.add(c["field"])
    for key, value in (data.get("facts") or {}).items():
        if key == "size" and AREA_RX.search(customer_said) and re.fullmatch(r"\d{1,3}", str(value).strip()) \
                and str(value).strip() in {m.group(1) for m in AREA_RX.finditer(customer_said)}:
            key = "room_area_m2"  # "40m2" is a room area, not a clothing size
        if key in FACT_KEYS and value not in (None, "", []):
            if key == "budget_vnd" and not CUSTOMER_AMOUNT_RX.search(customer_said):
                continue  # a budget must come from the customer's words, not from a price the agent quoted
            note.facts[key] = json.dumps(value) if isinstance(value, bool) else str(value).strip()
    used = {s for s in data.get("facts_used") or [] if s in known}
    note.facts_used = sorted(set(note.facts_used) | used)
    note.source = "llm"
    return note


def rules_note(turn_no: int, turn: list[BaseMessage], brief: dict | None, focus_sku: str | None = None,
               products: dict[str, str] | None = None) -> TurnNote:
    """TurnNote from rules only (no model)."""
    reply = reply_text(turn)
    results = tool_results(turn)
    return TurnNote(turn=turn_no, questions=questions_by_rule(reply),
                    claims=claims_from_tools(reply, results, focus_sku, products),
                    facts_used=facts_used_by_rule(reply, results, brief))


def known_slots(brief: dict | None) -> list[str]:
    """Slots the agent knew before the turn (Call Brief), for `facts_used`."""
    if not brief:
        return []
    return sorted(set(brief.get("must_not_ask") or []) | set(brief.get("profile_facts") or {}) |
                  set(brief.get("call_facts") or {}) |
                  ({"blocker"} if brief.get("open_blockers") else set()) |
                  ({"promo_code"} if any(p.get("promo_code") for p in brief.get("products_advised") or []) else set()))


async def observe_turn(model: BaseChatModel | None, turn_no: int, turn: list[BaseMessage], brief: dict | None,
                       timeout_s: float = 20.0, focus_sku: str | None = None, products: dict[str, str] | None = None,
                       on: str | None = None) -> TurnNote:
    """TurnNote for one turn: rules, then one model call on top when a model is given."""
    note = rules_note(turn_no, turn, brief, focus_sku, products)
    if model is None or not turn:
        return note
    known = known_slots(brief)
    payload = {
        "customer_said": turn[0].text if isinstance(turn[0], HumanMessage) else "",
        "agent_said": reply_text(turn),
        "tool_calls": [{"name": n, "args": a, "result_keys": sorted(r)[:12]} for n, a, r in tool_results(turn)],
        "KNOWN": known,
    }
    system = (OBSERVE_SYSTEM.replace("INTENTS", "|".join(INTENTS)).replace("FACT_KEYS", ", ".join(FACT_KEYS) + fact_notes())
              .replace("SLOTS", ", ".join(SLOTS)))
    try:
        import asyncio

        reply = await asyncio.wait_for(
            model.ainvoke([SystemMessage(system), HumanMessage(json.dumps(payload, ensure_ascii=False))]), timeout_s)
        parsed = _parse_note(reply.text, note, known, payload["customer_said"], payload["agent_said"], on)
        parsed.usage = of_message(reply)
        return parsed
    except Exception as exc:  # timeout, provider error, bad JSON: keep the rules note
        log.warning("observe failed on turn %d: %s", turn_no, type(exc).__name__)
        note.source = "llm_failed"
        return note
