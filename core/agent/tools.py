"""The agent's tools: BTC's 9 business tools reached through `mcp-catalog` and `mcp-order` (`order__*`), plus
`privacy__delete_data` (ours, QT-06) and `memory__search` (ours, over `mcp-memory`, read-only).

This file is the harness policy layer; the servers hold no notion of a call:
- Tool names use `__` instead of `.` (`crm.get_customer` → `crm__get_customer`); argument names follow
  `schemas/tools.schema.json`.
- `on` (call date) comes from `CallState.on`; hidden from the LLM.
- PII: the LLM never sees a phone number. `customer_phone` is filled from `state.customer` (or from the vault
  via `phone_ref="[PHONE_n]"` for another recipient); addresses are `[ADDRESS_n]` tokens restored from the
  vault; phones in results are replaced by vault tokens (`core/agent/pii.py`).
- `crm__get_customer` returns full data only for the customer identified in `state.customer` (known, verified);
  otherwise names and honorifics only. `order__status` returns full orders only for that customer's orders.
- `order__create` only takes a SKU quoted in this call (`pricing__get_quote`, a variant of a quoted product
  counts) or in the Call Brief; otherwise `{"error": "sku_not_quoted"}`.
- Server failures: timeout → `{"error": "tool_timeout"}`, protocol error → `{"error": "tool_error"}`; the
  prompt tells the agent to say it will check again rather than invent a result.
"""

from __future__ import annotations

import asyncio
import json
from datetime import date, datetime, timedelta
from typing import Annotated, Literal

import re
import unicodedata

from langchain.tools import ToolRuntime
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, ConfigDict, Field

from core.observability import sent as sent_calls
from core.btc.mock_tools import load_btc_tools  # noqa: F401 (re-exported for tests)
from core.agent import pii
from core.agent.context import CallContext
from core.agent.judge.state import ADDRESS_WORD_RX, SENTENCE_RX
from core.agent.prompts import CLOCK, CLOSING_CUE
from core.agent.state import CallState
from core.mcp.client import MCPClient, ToolError
from core.mcp.proxies import MEMORY, server_for
from core.agent.router import fold
from core.memory import variants
from core.memory.consolidate import tool_calls

ADDRESS_REF = ("Địa chỉ giao MỚI NHẤT khách chọn, đầy đủ cả số nhà. Khách vừa nói (còn là chữ): chép phần địa chỉ, không kèm lời dẫn; khách chỉ nhắc lại tên đường để "
               "xác nhận thì truyền địa chỉ đầy đủ đã nói. Đã hiện thành [ADDRESS_n] trong hội "
               "thoại: truyền đúng token đó; không tự đặt số n. Trong Call Brief: chép địa chỉ, không viết 'địa chỉ cũ'")
PHONE_REF = "SĐT người nhận nếu khác SĐT khách, dạng [PHONE_n]; bỏ trống = SĐT khách"


class QuoteLine(BaseModel):
    sku: str = Field(description="SKU hoặc variant_sku")
    qty: int = Field(default=1, description="Số máy")


class OrderLine(QuoteLine):
    price_vnd: int = Field(description="Giá MỘT máy sau KM (units[].final_price_vnd của pricing__quote_order)")


def _mixed_types_note(items: list[dict]) -> str:
    """Sized goods and unsized ones under one search ("RunLite": shoes and socks): the model must not mix them up."""
    plain = [x["name"] for x in items if x.get("name") and not x.get("variants")]
    sized = [x["name"] for x in items if x.get("name") and x.get("variants")]
    if not plain or not sized:
        return ""
    return (f"kết quả gồm nhiều loại hàng: có size / màu: {', '.join(sized)}; không chia size / màu: {', '.join(plain)}. "
            "Trả lời và lên đơn đúng loại khách nói, không lấy size, chất liệu, giá của loại này cho loại kia")


def in_memory_client() -> MCPClient:
    """Client over in-process `mcp-catalog` + `mcp-order` sharing one BTC state (tests, and callers without servers)."""
    from mcp_servers.catalog.server import btc_servers

    return MCPClient(btc_servers(load_btc_tools())).start()


# An hour or a part of the day in a customer turn. Parts of the day: accented text, or unaccented chat next to "mai /
# nay" (folded alone, "sáng" is also "sang" and "tối" is "tôi").
HOUR_RX = re.compile(CLOCK + r"|\b(mot|hai|ba|bon|nam|sau|bay|tam|chin|muoi|muoi mot|muoi hai) gio\b|"
                     r"\b(sang|trua|chieu|toi) (mai|nay)\b|\b(goi|nhan) (luon|ngay)\b|\bbay gio\b|\bgio em goi\b")  # or "now"
# A day named by the customer ("mai", "thứ 6", "ngày 20", "20/10", "tuần sau", "chủ nhật"...); folded text.
DAY_REF_RX = re.compile(r"\bmai\b|\bmot\b|\bkia\b|\bthu (2|3|4|5|6|7|hai|ba|tu|nam|sau|bay)\b|chu nhat|\bcn\b|\bngay\b|"
                        r"\d{1,2}/\d{1,2}|\btuan\b|hom (sau|khac|kia)|\bbua\b")
DAY_PART_RX = re.compile(r"\b(sáng|trưa|chiều(?! (?:cao|dài|rộng|sâu))|tối(?! (?:đa|thiểu))|đêm|khuya|giờ hành chính)\b")
TIME_TURNS = 3  # customer turns a said time stays valid for


def _time_missing(state: CallState) -> bool:
    """No recent customer turn (the last `TIME_TURNS`, after the last booking) names an hour or a part of the day.
    Never on the closing turn (nobody to ask)."""
    said: list[str] = []
    for m in state.get("messages", []):
        if isinstance(m, HumanMessage):
            said.append(m.text)
        elif isinstance(m, ToolMessage) and m.name == "schedule__callback" and '"callback_id"' in str(m.content):
            said = said[-1:]  # keep the turn that booked: it may be corrected right away
    if not said or said[-1] == CLOSING_CUE:
        return False
    return not any(HOUR_RX.search(fold(t)) or DAY_PART_RX.search(unicodedata.normalize("NFC", t).lower())
                   for t in said[-TIME_TURNS:])


# How a customer names a colour of the catalog: accented text, or "mau <colour>" typed without accents.
SPOKEN_COLORS = {"den": r"đen|mau den", "trang": r"trắng|mau trang", "xam": r"xám|ghi|mau xam", "be": r"be|kem",
                 "navy": r"navy|xanh|mau xanh"}


def _unsaid_variant(state: CallState, sku: str) -> dict[str, str]:
    """{"size", "color"} of the variant that nobody named: not in a customer turn, the Call Brief or the customer's
    orders. A dimension with one choice only, and a SKU already known from the brief or an order, count as named."""
    info = variants.variant_of(sku)
    if info is None:
        return {}
    messages = state.get("messages", [])
    brief = json.dumps(state.get("brief") or {}, ensure_ascii=False, default=str)
    orders = " ".join(str(m.content) for m in messages if isinstance(m, ToolMessage) and m.name == "order__status")
    if sku in brief or sku in orders:
        return {}
    said = " ".join(m.text for m in messages if isinstance(m, HumanMessage))
    facts = (state.get("brief") or {}).get("profile_facts") or {}
    said += "".join(f" size {facts[k]['value']} màu {facts[k]['value']}" for k in ("size", "color") if k in facts)
    said = unicodedata.normalize("NFC", said).lower()
    siblings = [variants.variant_of(v) for v in variants.variants_of(info["parent"])]
    unsaid = {}
    for key in ("size", "color"):
        value = variants.fold(info[key])
        if len({variants.fold(v[key]) for v in siblings}) < 2:
            continue
        if key == "color":
            rx, text = rf"\b(?:{SPOKEN_COLORS.get(value, re.escape(value))})\b", said
        elif value.isdigit():
            rx, text = rf"(?<![\d.,]){value}(?![\d.,]|\s?(?:m2|m²|k\b|tr|h\b|giờ|%))", said
        else:  # letter sizes: "size m", "cỡ xl"; a lone "xl"
            rx, text = rf"\b(?:size|sai|cỡ|co)\s*{value}\b" + ("|\\bxl\\b" if value == "xl" else ""), said
        if not re.search(rx, text):
            unsaid[key] = value
    return unsaid


async def _busy_slot(callbacks, callback_at: str, earlier: list) -> dict | None:
    """`slot_busy` result when the team calendar is full at `callback_at` (Google Calendar, part C), else None.
    No calendar, a time out of hours (BTC moves it), a time the customer kept after hearing it is full, or any
    calendar error: None, the booking goes on as without the integration."""
    calendar = getattr(callbacks, "calendar", None)
    if calendar is None:
        return None
    if any(name == "schedule__callback" and r.get("error") == "slot_busy" and r.get("requested") == callback_at
           for _t, name, _a, r in earlier):
        return None  # told it is full, the customer still wants it
    from core.integrations import slots

    try:
        start = slots.local(callback_at)
        if not slots.open_at(start):
            return None
        busy = await calendar.busy(*slots.window(start))
    except Exception:
        return None
    if slots.is_free(start, busy, callbacks.capacity):
        return None
    free = [t.strftime("%Y-%m-%dT%H:%M") for t in slots.free_slots(start, busy, callbacks.capacity)]
    return {"error": "slot_busy", "requested": callback_at, "free": free,
            "detail": "Khung giờ này bên em đã kín lịch gọi lại, chưa đặt lịch. Báo khách và hỏi khách chọn một giờ "
                      "trong `free`; khách chọn giờ nào thì gọi lại tool với giờ đó. Khách vẫn muốn đúng giờ cũ thì gọi "
                      "lại tool đúng giờ cũ. Không nói là đã đặt lịch."}


UNKNOWN_SKU = ("Mã này không có trong catalog (mã sai, KHÔNG phải hết hàng). Gọi catalog__search theo tên mẫu khách "
               "nói để lấy đúng SKU rồi tra lại; không báo khách là hết hàng.")


# "giày thể thao trắng size 43": the catalog matches every word against the product name, so a size or colour in the
# query finds nothing although the variant exists.
VARIANT_QUERY_RX = re.compile(r"\b(?:size|cỡ)\s*\d{2}\b|\b(?:màu\s+)?(?:trắng|đen|xám|xanh|hồng)\b|\bmàu\s+\w+", re.I)


# Words of a product name that name its kind, not the model: "Máy lọc không khí AirPure Y" is chosen by "AirPure Y".
KIND_WORDS = frozenset("may loc khong khi nuoc giay chay bo sneaker trekking quat dung thap noi chien hut sua dien doi ao "
                       "khoac gio xe day binh tat the thao ham tiet trung ghe o to".split())


def _model_words(text: str) -> set[str]:
    """Like `_tokens` but single letters stay: they tell "AirPure X" from "AirPure Y"."""
    plain = unicodedata.normalize("NFKD", text.lower().replace("đ", "d")).encode("ascii", "ignore").decode()
    return set(re.findall(r"[a-z]+|\d+", plain))


def exchange_confirmed(action: str, name: str, new_variant_sku: str, said: list[str]) -> bool:
    """Whether the new item of an exchange appears in what the customer said in this call or in the reply they just
    answered (`said`): the size for `exchange_size`, every model word of the name for `exchange_product`."""
    if action == "exchange_size":
        size = re.search(r"-(\d{2}|XXL|XL|S|M|L)(?:-|$)", new_variant_sku or "")
        wanted = {size.group(1).lower()} if size else set()
    else:
        wanted = _model_words(name) - KIND_WORDS
    return not wanted or any(wanted <= _model_words(text) for text in said)


def _sku(value: str | None) -> str | None:
    return value.strip().upper() if isinstance(value, str) else value


def _tokens(text: str) -> list[str]:
    """Lower-case words without accents, split at letter / digit edges: 'PPSU 240ml' -> ppsu 240 ml."""
    plain = unicodedata.normalize("NFKD", text.lower().replace("đ", "d")).encode("ascii", "ignore").decode()
    return [w for w in re.findall(r"[a-z]+|\d+(?:\.\d+)?", plain) if len(w) >= 2 or w.isdigit()]


def _overlap(query_words: list[str], item_words: list[str]) -> int:
    """How many query words match an item word: equal, or one is a prefix of the other (3+ letters)."""
    def match(a: str, b: str) -> bool:
        return a == b or (min(len(a), len(b)) >= 3 and (a.startswith(b) or b.startswith(a)))
    return sum(1 for q in set(query_words) if any(match(q, w) for w in item_words))


NEAR_MAX = 5  # items a relaxed catalog search returns
# Color words the model writes in made-up codes → the catalog's variant color.
COLOR_WORDS = {"black": "den", "den": "den", "white": "trang", "trang": "trang", "gray": "xam", "grey": "xam",
               "xam": "xam", "beige": "be", "be": "be", "navy": "navy"}
GENERIC_WORDS = {"may", "loc", "khong", "khi", "nuoc", "giay", "ao", "quat", "noi", "chien", "the", "thao", "chay", "bo"}


# Words that say nothing about which model the customer means (variant and filler words).
FILLER_WORDS = {"size", "mau", "cho", "cua", "loai", "mua", "can", "tim", "hoi", "con", "em", "anh", "chi", "thay", "do", "xanh",
                "hong", "nau", "vang", "ghi", "kem", "cam", *COLOR_WORDS}


def _missing_words(query: str, items: list[dict]) -> list[str]:
    """Distinctive words of `query` (brand, model, capacity) that no single item has; [] = an item names the model."""
    words = [w for w in dict.fromkeys(_tokens(query)) if w not in GENERIC_WORDS and w not in FILLER_WORDS]
    best = list(words)
    for it in items:
        have = _tokens(f"{it.get('name', '')} {it.get('sku', '')}")
        gap = [w for w in words if not _overlap([w], have)]
        if len(gap) < len(best):
            best = gap
    return best if items else words


def _near_note(query: str, items: list[dict], base: str) -> str:
    """The note for relaxed results: plain when an item has every distinctive word, else a 'not that model' warning."""
    gap = _missing_words(query, items)
    if not gap:
        return base
    return (f"Không có mẫu khớp đủ ({', '.join(gap)} không thấy trong catalog). Các mẫu dưới là gợi ý gần giống: nếu một mẫu "
            "đúng là mẫu khách hỏi (cùng hãng, thông số) thì dùng; nếu khác thì nói rõ mẫu khách nêu hiện không có, "
            "mẫu này khác ở điểm nào, và hỏi lại khách trước khi báo giá hoặc chốt")


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", fold(text or "")) if w not in GENERIC_WORDS}


def _one_product(items: list[dict], query: str) -> str | None:
    """The single product `query` names among search `items`: the only item, else the only non-accessory, else
    the only item whose name words are exactly the query words ("AirPure X", not "Màng lọc AirPure X")."""
    if len(items) == 1:
        return items[0]["sku"]
    main = [it for it in items if not variants.is_accessory(it["sku"])]
    if len(main) == 1:
        return main[0]["sku"]
    exact = [it for it in main if _words(it.get("name", "")) == _words(query)]
    return exact[0]["sku"] if len(exact) == 1 else None


def _is_variant_word(word: str) -> bool:
    """A size ("42", "L") or colour ("BLACK", "den") word of a made-up variant code."""
    w = fold(word)
    return w in COLOR_WORDS or bool(re.fullmatch(r"\d{2}|xs|s|m|l|xl|xxl", w))


def _variant_of(item: dict, words: list[str]) -> str | None:
    """The variant of `item` with the size and / or color among `words` (["BLACK", "42"]); None when not unique."""
    low = [fold(w) for w in words]
    color = next((COLOR_WORDS[w] for w in low if w in COLOR_WORDS), None)
    size = next((w.upper() for w in low if re.fullmatch(r"\d{2}|xs|s|m|l|xl|xxl", w)), None)
    if not (color or size):
        return None
    hits = [v["variant_sku"] for v in item.get("variants") or []
            if (not color or v.get("color") == color) and (not size or str(v.get("size")).upper() == size)]
    return hits[0] if len(hits) == 1 else None


def _quoted(state: CallState) -> set[str]:
    """SKUs quoted in this call (not just a parent product listed in the Call Brief)."""
    quoted = set()
    for _, name, _, r in tool_calls(state.get("messages", [])):
        if r.get("error"):
            continue
        if name == "pricing__get_quote" and r.get("sku"):
            quoted.add(r["sku"])
        elif name == "pricing__quote_order":
            quoted |= {u["sku"] for u in r.get("units", []) if u.get("sku")}
    return quoted


def _offered(state: CallState) -> set[str]:
    """SKUs the customer was offered: quoted in this call or listed in the Call Brief."""
    brief = state.get("brief") or {}
    return _quoted(state) | {p["sku"] for p in brief.get("products_advised", [])}


def _is_offered(sku: str | None, offered: set[str]) -> bool:
    return bool(sku) and any(sku == s or sku.startswith(f"{s}-") for s in offered)


def _unconfirmed_old_address(state: CallState, address: str) -> str | None:
    """Date of the remembered address when it is past its TTL, is the one being used, and the agent has not read it
    back before the customer's last turn (so there was nothing to agree to); None when it may be used."""
    fact = ((state.get("brief") or {}).get("profile_facts") or {}).get("address") or {}
    words = lambda text: re.findall(r"\w+", fold(text or ""))  # noqa: E731
    remembered = words(str(fact.get("value")))
    if not fact.get("stale") or not fact.get("value") or words(address) != remembered:
        return None
    messages = state.get("messages", [])
    last_customer = max((i for i, m in enumerate(messages) if isinstance(m, HumanMessage)), default=0)
    said = [pii.restore(m.text, state.get("pii")) for m in messages[:last_customer] if isinstance(m, AIMessage) and m.text]
    said += [pii.restore(m.text, state.get("pii")) for m in messages if isinstance(m, HumanMessage)]  # they gave it themselves
    start = " ".join(remembered[:3])  # "15 le loi": enough to tell the address was named
    return None if any(start in " ".join(words(t)) for t in said) else str(fact.get("observed_at") or "trước đây")


# "về 25 Lê Văn Lương", "số 8 ngõ 61", "102 Hai Bà Trưng": a place cue or the start, a house number, then a name. A number
# followed by a unit is a quantity, a price or a time.
HOUSE_RX = re.compile(r"(?:^|[.,;:!?]\s*|\b(?:về|tới|đến|qua|sang|ở|tại|giao|ship|gửi|thành|là|chỉ|nhà|số|ra|cho)\s+)(?:số\s+)?\d{1,4}[a-d]?(?:/\d+)*\s+"
                      r"(?!(?:cái|chiếc|máy|bộ|hộp|gói|túi|đôi|thùng|con|m2|m²|mét|triệu|tr|củ|nghìn|ngàn|k|đ|đồng|vnd|giờ|h|tiếng|phút|ngày|tuần|tháng|năm|"
                      r"người|lần|rưỡi|giây|nha|nhé|luôn|sao|tuổi|sáng|chiều|tối|trưa|mẫu|sản)\b)[^\W\d]", re.I)


MOVE_RX = re.compile(r"\b(giao|ship|gửi|chuyển|đổi)\b|\[ADDRESS_", re.I)


def said_address(text: str) -> str:
    """The clauses of a customer turn that name a place to deliver to, as said ("" when there are none)."""
    best = ""
    for sentence in SENTENCE_RX.split(text):
        clauses = sentence.split(",")
        hit = [bool(ADDRESS_WORD_RX.search(c) or HOUSE_RX.search(c.strip()) or "[ADDRESS_" in c) for c in clauses]
        if any(hit):
            best = ",".join(clauses[hit.index(True):len(hit) - hit[::-1].index(True)]).strip()
    return best


def _last_customer_text(state: CallState) -> str:
    return next((m.text for m in reversed(state.get("messages", [])) if isinstance(m, HumanMessage)), "")


def _known_addresses(state: CallState) -> list[str]:
    """What the model may pass as the address: the call's tokens, newest first, then the remembered one."""
    tokens = [t for t in reversed(list(state.get("pii") or {})) if t.startswith("[ADDRESS_")]
    fact = ((state.get("brief") or {}).get("profile_facts") or {}).get("address") or {}
    return [*tokens, *([f'"{fact["value"]}" (Call Brief)'] if fact.get("value") else [])]


def _address_problem(state: CallState, address: str, real: str) -> dict | None:
    """Error for an address the customer did not choose: a token with nothing behind it, a pointer ("địa chỉ cũ"), or a
    known address while they just named another place in this turn (asked once per turn: the model may keep it)."""
    messages = state.get("messages", [])
    last = max((i for i, m in enumerate(messages) if isinstance(m, HumanMessage)), default=0)
    turn = _last_customer_text(state)
    said = said_address(turn)
    if real.startswith("[ADDRESS_") or pii.points_elsewhere(real):
        if said and said not in (state.get("pii") or {}):
            return {"error": "invalid_address", "detail": f"{address} không phải địa chỉ. Khách vừa nói chỗ giao trong lượt này: \"{turn}\". Gọi "
                    "lại order__create NGAY với phần địa chỉ trong câu đó (từ số nhà / thôn ấp đến hết tỉnh), không hỏi lại khách."}
        known = _known_addresses(state)
        return {"error": "invalid_address", "detail": f"{address} không phải địa chỉ. Chưa tạo đơn. "
                + (f"Địa chỉ đã biết: {', '.join(known)}; gọi lại với đúng địa chỉ khách chọn." if known else "Xin khách địa chỉ giao "
                   "(số nhà, đường, phường / xã, quận / huyện, tỉnh).")}
    words = lambda text: set(re.findall(r"\w+", fold(text)))  # noqa: E731
    if not HOUSE_RX.search(said) and not MOVE_RX.search(said):
        return None  # a district or a street named in passing
    if not said or words(pii.restore(said, state.get("pii")) or "") <= words(real) or _same_place(said, real):
        return None
    asked = any(m.name == "order__create" and '"address_changed"' in str(m.content)
                for m in messages[last + 1:] if isinstance(m, ToolMessage))
    if asked:
        return None
    return {"error": "address_changed", "detail": f"Lượt này khách nói: \"{turn}\", khác địa chỉ em truyền. Chưa tạo đơn. Khách đổi chỗ giao thì gọi "
            "lại NGAY với phần địa chỉ mới trong câu đó (từ số nhà / thôn ấp đến hết tỉnh); khách chỉ nhắc chỗ đó chứ không đổi thì gọi lại y như cũ. Không hỏi lại khách."}


def _full_address(state: CallState, real: str) -> str:
    """The complete address of the call that `real` is a part of ("Nguyễn Văn Đậu" said to confirm "273/15 Nguyễn Văn Đậu, Phú
    Nhuận"), newest first; `real` itself when there is none."""
    words = lambda text: set(re.findall(r"\w+", fold(text)))  # noqa: E731
    part = words(real)
    if not part:
        return real
    vault = state.get("pii") or {}
    said = [pii.restore(t, vault) for t in reversed(list(vault)) if t.startswith("[ADDRESS_")]
    fact = ((state.get("brief") or {}).get("profile_facts") or {}).get("address") or {}
    said.append(str(fact.get("value") or ""))
    return next((a for a in said if "[ADDRESS_" not in a and part < words(a) and len(words(a)) >= len(part) + 2), real)


def _same_place(said: str, real: str) -> bool:
    """The first words with a house number or a name agree: the address was passed, the customer said more around it."""
    folded = " ".join(re.findall(r"\w+", fold(said)))
    start = re.findall(r"\w+", fold(real))[:3]
    return len(start) == 3 and " ".join(start) in folded


def _full_access(customer: dict) -> bool:
    """Known and verified: tools may return that customer's orders and history."""
    return customer.get("status") == "known" and customer.get("verified", True)


class HandoffBrief(BaseModel):
    """What the model writes for BTC `schemas/handoff_brief.schema.json`. The harness fills the rest from the call
    state (`customer_phone`, `customer_id`, `customer_name` when missing, `channel`, `facts_confirmed`, `generated_at`),
    so the schema the model sees stays short (tool schemas are sent on every model call)."""

    model_config = ConfigDict(extra="ignore")  # a model that still sends the harness-filled fields is not an error

    escalation_reason: Literal[
        "cau_hoi_y_te", "ngoai_pham_vi_tai_lieu", "khach_yeu_cau_gap_nguoi",
        "khieu_nai_nghiem_trong", "loi_he_thong", "khach_mat_kien_nhan", "khac",
    ]
    escalation_reason_detail: str | None = Field(None, description="Câu khách hỏi khiến phải chuyển, nguyên văn")
    conversation_summary: str = Field(description="2–5 câu: khách cần gì, đã tư vấn gì, đang ở đâu", min_length=20, max_length=800)
    product_advised: str | None = Field(description="SKU đã tư vấn, null nếu chưa")
    price_quoted_vnd: int | None = Field(description="Giá đã báo, null nếu chưa")
    open_questions: list[str] = Field(description="Câu khách hỏi chưa trả lời được")
    next_action: str = Field(description="Người nhận nên làm gì")
    customer_name: str | None = None
    promo_code: str | None = None


# How many items the customer asked for, in their own words ("lấy thêm 1 máy", "ừ 2 cái"): folded text, a number
# (digits or a word) before a unit, in a turn with a buying word. Ambiguous words ("sáu" = "sau", "tư" = "từ") are left out.
QTY_WORDS = {"mot": 1, "hai": 2, "ba": 3, "bon": 4, "nam": 5, "bay": 7, "tam": 8, "chin": 9, "muoi": 10}
QTY_RX = re.compile(r"\b(them\s+)?(\d{1,2}|" + "|".join(QTY_WORDS) + r")\s+(may|cai|chiec|bo|doi|hop|goi|chai|tui|thung|con)\b")
BUY_RX = re.compile(r"\b(lay|mua|dat|len don|chot|them|u|ok|dung|giao|ship)\b")


def stated_qty(texts: list[str]) -> tuple[set[int], str] | None:
    """(quantities the order may have, the customer's words) from the latest customer turn that states one quantity
    with a buying word; None when no turn does or that turn names several quantities ("4 cái quạt với 1 cái nồi").
    "thêm N" right after another quantity in this call also allows the sum (2 cái, then "thêm 1 cái" = 3)."""
    said = []
    for text in texts:
        folded = fold(text)
        if text.startswith("[Hệ thống:") or not BUY_RX.search(folded):
            continue
        found = {(int(m.group(2)) if m.group(2).isdigit() else QTY_WORDS[m.group(2)], bool(m.group(1)))
                 for m in QTY_RX.finditer(folded)}
        if found:
            said.append((found, text))
    if not said or len({n for n, _ in said[-1][0]}) != 1:
        return None
    n, more = next(iter(said[-1][0]))
    allowed = {n}
    if more and len(said) > 1 and len({m for m, _ in said[-2][0]}) == 1:
        allowed.add(next(iter(said[-2][0]))[0] + n)
    return allowed, said[-1][1]


WEEKDAYS = ("thứ Hai", "thứ Ba", "thứ Tư", "thứ Năm", "thứ Sáu", "thứ Bảy", "Chủ nhật")


def callback_say(result: dict) -> str:
    """How to tell the customer the booked time: weekday, date and hour as booked ("thứ Bảy 17/10 lúc 10:00"), and
    that it was moved when the requested time fell on a day off or outside call hours (J093 / J094)."""
    try:
        at = datetime.fromisoformat(str(result["callback_at"]))
    except (KeyError, ValueError):
        return ""
    text = f"{WEEKDAYS[at.weekday()]} {at.day}/{at.month} lúc {at:%H:%M}"
    return f"Đã đặt: {text}" + (" (đã dời so với giờ khách chọn, báo rõ lý do)" if result.get("moved_from") else "") + \
        ". Đọc lại đúng thứ, ngày và giờ này cho khách."


def build_tools(client: MCPClient | None = None, memory: bool = False, callbacks=None) -> list[BaseTool]:
    """Tools over `client` (`in_memory_client()` when None). `memory=True` adds `memory__search` (needs the
    `memory` server on the client). `callbacks`: `core.integrations.calendar_sync.CallbackHooks` (gateway only):
    `schedule__callback` checks the team Google Calendar for a free slot and tells the mirror about a moved booking."""
    client = client or in_memory_client()

    def on_of(runtime: ToolRuntime[CallContext, CallState]) -> str:
        return runtime.state.get("on") or "2026-10-15"

    def vault_of(runtime: ToolRuntime[CallContext, CallState]) -> dict:
        return runtime.state.get("pii") or {}

    def phone_of(runtime: ToolRuntime[CallContext, CallState], ref: str | None = None) -> str | None:
        """Real phone for a tool call: `ref` (vault token, or a raw phone) or the identified customer's phone."""
        if ref:
            value = pii.restore(ref, vault_of(runtime))
            if pii.is_phone(value):
                return value
        return (runtime.state.get("customer") or {}).get("phone")

    async def run(name: str, **kwargs) -> dict:
        try:
            return await client.call(server_for(name), name, {k: v for k, v in kwargs.items() if v is not None})
        except ToolError as exc:
            return {"error": "tool_error", "detail": str(exc)[:200]}

    def dump(result: dict, runtime: ToolRuntime[CallContext, CallState] | None = None) -> str:
        text = json.dumps(result, ensure_ascii=False)
        return pii.hide(text, vault_of(runtime)) if runtime is not None else text

    async def call(name: str, runtime: ToolRuntime[CallContext, CallState] | None = None, **kwargs) -> str:
        return dump(await run(name, **kwargs), runtime)

    async def _resolve_sku(value: str | None) -> str | None:
        """A catalog SKU for what the model passed: a real `SKU-...` as is; a made-up one ("SKU-F409", E16) or a
        product name ("Combi Sugocal") → the SKU when the catalog has exactly one match; else None."""
        text = _sku(value)
        if not text:
            return None
        if (await run("catalog__search", sku=text)).get("items"):
            return text
        # "SKU-F409", "SAMSUNG-AX40", "Combi Sugocal": search by the words of the code / name
        code = text[4:] if text.startswith("SKU-") else value.strip()
        queries = [code, code.replace("-", " "), re.sub(r"(?<=[A-Za-z])(?=\d)", "-", code)]
        for query in dict.fromkeys(queries):
            sku = _one_product((await run("catalog__search", query=query)).get("items") or [], query)
            if sku:
                return sku
        # "RUNLITE-2-PRO-BLACK-42": drop trailing size / colour words until one product matches, then pick its
        # variant from them. Only size / colour may be dropped: "RO9-LOI" (the filter core) is not the RO9 machine.
        words = [w for w in re.split(r"[-\s_]+", code) if w]
        for cut in range(len(words) - 1, 0, -1):
            if not all(_is_variant_word(w) for w in words[cut:]):
                break
            items = (await run("catalog__search", query=" ".join(words[:cut]))).get("items") or []
            sku = _one_product(items, " ".join(words[:cut]))
            if sku:
                item = next(it for it in items if it["sku"] == sku)
                return _variant_of(item, words[cut:]) or sku
        return None

    async def _variant_choices(sku: str, unsaid: dict[str, str], on: str | None) -> dict:
        """`variant_not_chosen` result: the in-stock variants that keep what the customer did say."""
        info = variants.variant_of(sku)
        kept = [v for v in variants.variants_of(info["parent"])
                if all(variants.fold(variants.variant_of(v)[k]) == variants.fold(info[k])
                       for k in ("size", "color") if k not in unsaid)]
        stock = await asyncio.gather(*(run("inventory__check", sku=v, on=on) for v in kept))
        free = [{"variant_sku": v, "size": variants.variant_of(v)["size"], "color": variants.variant_of(v)["color"], "in_stock": True}
                for v, r in zip(kept, stock) if r.get("in_stock")]
        names = " và ".join({"size": "size", "color": "màu"}[k] for k in unsaid)
        return {"error": "variant_not_chosen", "sku": info["parent"], "missing": list(unsaid), "available": free,
                "detail": f"Khách chưa nói {names}: không chọn thay. `available` là MỌI lựa chọn còn hàng khớp lời khách (đã "
                          f"kiểm tra tồn; rỗng = đã hết): nêu ngắn rồi hỏi khách {names}. Không cần gọi lại cho từng mã."}

    @tool("crm__get_customer")
    async def crm_get_customer(
        runtime: ToolRuntime[CallContext, CallState],
        phone: Annotated[str | None, "SĐT khách, dạng [PHONE_n]"] = None,
        zalo_id: Annotated[str | None, "Zalo ID"] = None,
        fb_id: Annotated[str | None, "Facebook ID"] = None,
    ) -> str:
        """Tra khách theo SĐT hoặc định danh kênh. Trả về customer + đơn và phiên cũ.
        `ambiguous=true` khi SĐT thuộc ≥2 hồ sơ: phải hỏi xác nhận danh tính."""
        result = await run("crm__get_customer", phone=phone_of(runtime, phone) if phone else None,
                           zalo_id=zalo_id, fb_id=fb_id)
        current = runtime.state.get("customer") or {}
        forgotten = (runtime.state.get("brief") or {}).get("forgotten")  # QT-06: treated as a new customer
        if result.get("ambiguous"):
            names = [{"name": c["name"], "honorific": c["honorific"]} for c in result["candidates"]]
            result = {"found": True, "ambiguous": True, "candidates": names}
        elif result.get("found") and (forgotten or not (
            _full_access(current) and current.get("customer_id") == result["customer_id"]
        )):
            result = {"found": True, "ambiguous": False, "name": result["name"], "honorific": result["honorific"]}
        return dump(result, runtime)

    @tool("catalog__search")
    async def catalog_search(
        query: Annotated[str | None, "Từ khóa có dấu, mọi từ phải có trong tên/hãng/danh mục/SKU"] = None,
        category: Annotated[str | None, "Tiền tố danh mục, vd 'gia-dung/may-loc-khong-khi'"] = None,
        sku: Annotated[str | None, "Mã đã thấy trong kết quả tool hoặc Call Brief. KHÔNG tự đặt mã từ tên sản phẩm; "
                                   "tìm theo tên thì dùng `query`"] = None,
        max_price_vnd: Annotated[int | None, "Giá niêm yết tối đa"] = None,
        min_room_area_m2: Annotated[int | None, "Diện tích phòng tối thiểu (máy lọc)"] = None,
        include_discontinued: Annotated[bool, "Lấy cả SKU ngừng bán"] = False,
    ) -> str:
        """Tìm sản phẩm trong catalog. Giá ở đây là giá niêm yết, chưa có khuyến mãi.
        Khách hỏi shop có những mẫu gì: tìm theo category một lần rồi kể tên, không kiểm tồn từng mẫu. Khách hỏi bảo
        hành bao lâu: gọi tool này và nói số tháng ở `attributes.warranty_months`, không chỉ nói quy trình bảo hành.
        Khách nêu tên mẫu (kể cả nhiều mẫu): tìm TỪNG mẫu bằng `query` = tên khách nói (vd 'AirPure Pro', 'Pigeon'), rồi
        mới dùng mã trong kết quả cho tool khác; mỗi mẫu một lần tìm, không đoán mã. max_price_vnd lọc cứng: rỗng nghĩa là không có mẫu trong tầm đó, không phải hết hàng. Tối đa 2 lần tìm:
        không ra thì tìm lại cùng category bỏ max_price_vnd, giới thiệu mẫu gần nhất còn hàng kèm chênh giá; vẫn
        không có thì nói hiện bên em hết loại này. Không hỏi khách nâng ngân sách, không tìm lại cùng một kiểu."""
        variant_note = ""
        if query and VARIANT_QUERY_RX.search(query):
            query = " ".join(VARIANT_QUERY_RX.sub(" ", query).split()) or None
            variant_note = "đã bỏ size / màu khỏi từ khoá; mẫu có size, màu đó hay không thì kiểm bằng inventory__check"
        args = dict(query=query, category=category, sku=_sku(sku), max_price_vnd=max_price_vnd,
                    min_room_area_m2=min_room_area_m2, include_discontinued=include_discontinued)
        result = await run("catalog__search", **args)
        if variant_note and result.get("items"):
            result = {**result, "note": variant_note}
        if note := _mixed_types_note(result.get("items") or []):
            result = {**result, "note": "; ".join(x for x in (result.get("note"), note) if x)}
        if result.get("items") or result.get("error"):
            return dump(result)
        if sku:  # a made-up code ("AirPure-Y"): the product it names
            resolved = await _resolve_sku(sku)
            if resolved and resolved != _sku(sku):
                return dump({**await run("catalog__search", **{**args, "sku": resolved}), "note": f"mã {sku} → {resolved}"})
            # no single product: the words of the code as a relaxed search ("Philips-Airfryer-6.2L" → the Philips
            # 6.2L air fryer; dev J069 said "chưa có mẫu" and never quoted it, so call 2 forgot it)
            words = re.sub(r"^SKU-", "", sku, flags=re.I).replace("-", " ")
            near = await _near(words, {**args, "sku": None})
            if near:
                return dump({"items": near, "total": len(near), "note": _near_note(
                    words, near, f"không có mã {sku}; đây là các mẫu gần nhất theo tên, chọn đúng mẫu khách hỏi")})
        if category and not (await run("catalog__search", category=category)).get("items"):
            # A category that does not exist ("giay-chay-bo") is a wrong guess, not "no product": search without it.
            fixed = await run("catalog__search", **{**args, "category": None})
            if fixed.get("items"):
                return dump({**fixed, "note": f"không có danh mục '{category}', đã tìm không theo danh mục"})
            args, result = {**args, "category": None}, fixed
        if query and max_price_vnd is None and min_room_area_m2 is None:
            near = await _near(query, args)  # every word must match in the mock: a long query finds nothing (J143)
            if near:
                return dump({"items": near, "total": len(near), "note": _near_note(
                    query, near, "không mẫu nào có đủ mọi từ; đây là các mẫu khớp nhiều từ nhất, chọn đúng mẫu khách hỏi")})
        return dump(result)

    async def _near(query: str, args: dict) -> list[dict]:
        """Items matching the most words of `query` (at least 2), best first, at most `NEAR_MAX`. Words are compared
        without accents and split at letter / digit edges, and a prefix matches ("pps" ~ "ppsu"): the model writes
        "pigeon-pps240" for "Bình sữa Pigeon PPSU 240ml" (dev J078)."""
        words = list(dict.fromkeys(_tokens(query)))
        if len(words) < 2:
            return []
        found: dict[str, dict] = {}
        for w in words:
            for it in (await run("catalog__search", **{**args, "query": w})).get("items") or []:
                found.setdefault(it["sku"], it)
        scored = sorted(((_overlap(words, _tokens(f"{it.get('name', '')} {it.get('sku', '')}")), it) for it in found.values()),
                        key=lambda x: -x[0])
        return [it for score, it in scored if score >= 2][:NEAR_MAX]

    @tool("inventory__check")
    async def inventory_check(sku: Annotated[str, "Mã lấy từ kết quả catalog__search hoặc Call Brief, không tự đặt"],
                              runtime: ToolRuntime[CallContext, CallState]) -> str:
        """Kiểm tra tồn kho tại ngày cuộc gọi. Hết hàng có thể kèm `restock_expected`;
        SKU ngừng bán kèm `successor_sku`. Chỉ truyền mã biến thể đúng size / màu khách đã nói: không chọn thay khách.
        Lỗi `variant_not_chosen`: khách chưa nói size / màu, `available` là mọi lựa chọn còn hàng (đủ để trả lời "còn
        size / màu nào") để hỏi khách: gọi MỘT lần cho một mẫu là đủ, không gọi cho từng mã."""
        resolved = await _resolve_sku(sku)
        if not resolved:
            return dump({"error": "unknown_sku", "detail": UNKNOWN_SKU})
        unsaid = _unsaid_variant(runtime.state, resolved)
        if unsaid:
            return dump(await _variant_choices(resolved, unsaid, on_of(runtime)))
        return await call("inventory__check", sku=resolved, on=on_of(runtime))

    @tool("pricing__get_quote")
    async def pricing_get_quote(
        sku: Annotated[str, "Mã lấy từ kết quả catalog__search hoặc Call Brief, không tự đặt"],
        runtime: ToolRuntime[CallContext, CallState],
        qty: Annotated[int, "Số lượng"] = 1,
        phone_ref: Annotated[str | None, PHONE_REF] = None,
        address: Annotated[str | None, "Địa chỉ giao (xét KM theo vùng), dạng [ADDRESS_n] nếu đã có"] = None,
        basket_skus: Annotated[list[str] | None, "Các SKU KHÁC trong cùng đơn, không gồm `sku`"] = None,
    ) -> str:
        """Giá cuối 1 đơn vị sau khuyến mãi còn hiệu lực tại ngày cuộc gọi (chọn KM có lợi nhất).
        Phải gọi tool này trước khi báo giá hoặc tạo đơn. `sku` lấy từ catalog__search theo tên khách nói.
        `expired_promos` = chương trình của mẫu này đã hết hạn: khách nhắc KM thấy ở đâu đó hoặc hỏi giảm thêm thì nói
        rõ chương trình đó đã hết hạn, rồi báo KM đang áp dụng."""
        resolved = await _resolve_sku(sku)
        if not resolved:
            return dump({"error": "unknown_sku", "detail": UNKNOWN_SKU})
        quote = await run(
            "pricing__get_quote", sku=resolved, on=on_of(runtime), qty=qty,
            customer_phone=phone_of(runtime, phone_ref), address=pii.restore(address, vault_of(runtime)),
            basket_skus=[_sku(s) for s in basket_skus] if basket_skus else None,
        )
        item = next(iter((await run("catalog__search", sku=resolved)).get("items") or []), {})
        attrs = item.get("attributes") or {}
        if attrs.get("discontinued") and not quote.get("error"):
            # The mock quotes a discontinued SKU at list price; order__create then fails out_of_stock (J076).
            quote = {**quote, "discontinued": True, "successor_sku": attrs.get("successor_sku"),
                     "note": "Mẫu NGỪNG BÁN, không lên đơn được: không báo giá này như giá bán; báo khách mẫu đã ngừng "
                             "và tra pricing__get_quote cho successor_sku."}
        if quote.get("expired_promos") and not quote.get("error") and not quote.get("note"):
            quote = {**quote, "note": "Chương trình " + ", ".join(quote["expired_promos"]) + " của mẫu này ĐÃ HẾT HẠN: khách "
                     "nhắc KM thấy ở đâu đó hoặc hỏi giảm thêm thì nói rõ chương trình đó đã hết hạn, rồi báo KM đang áp dụng."}
        return dump(quote, runtime)

    @tool("pricing__quote_order")
    async def pricing_quote_order(
        lines: Annotated[list[QuoteLine], "Các dòng của đơn: [{sku, qty}]"],
        runtime: ToolRuntime[CallContext, CallState],
        phone_ref: Annotated[str | None, PHONE_REF] = None,
        address: Annotated[str | None, "Địa chỉ giao (xét KM theo vùng), dạng [ADDRESS_n] nếu đã có"] = None,
    ) -> str:
        """Giá từng món và TỔNG của một đơn nhiều dòng tại ngày cuộc gọi. Dùng mỗi khi khách hỏi tổng tiền hay đặt
        từ 2 món trở lên (bất kỳ loại hàng): đọc đúng `total_vnd`, KHÔNG tự cộng giá. Bắt buộc khi đơn có từ 2 máy lọc
        không khí: chỉ một máy (rẻ nhất) được giảm 50% (AIR-2ND-50), mỗi máy tối đa một KM.
        Trả `units` (giá từng món), `total_vnd`; giá mỗi món dùng cho order__create(lines=...). Đơn mới chỉ gồm món khách
        mua lần này: món đã nằm trong đơn trước (order__status, Call Brief) không tính lại."""
        return await call(
            "pricing__quote_order", runtime,
            lines=[{"sku": await _resolve_sku(ln.sku) or _sku(ln.sku), "qty": ln.qty} for ln in lines],
            on=on_of(runtime), customer_phone=phone_of(runtime, phone_ref), address=pii.restore(address, vault_of(runtime)),
        )

    @tool("order__create")
    async def order_create(
        runtime: ToolRuntime[CallContext, CallState],
        sku: Annotated[str | None, "SKU hoặc variant_sku; bỏ trống khi dùng lines"] = None,
        qty: Annotated[int, "Số lượng"] = 1,
        price_vnd: Annotated[int | None, "Giá 1 đơn vị sau KM, từ pricing__get_quote"] = None,
        lines: Annotated[list[OrderLine] | None, "Đơn nhiều dòng, giá MỘT máy từ pricing__quote_order; "
                         "cùng SKU khác giá thì mỗi máy một dòng"] = None,
        promo_code: Annotated[str | None, "Mã KM đã báo"] = None,
        payment: Annotated[Literal["COD", "bank", "momo", "zalopay"], "Cách thanh toán"] = "COD",
        address: Annotated[str | None, ADDRESS_REF] = None,
        phone_ref: Annotated[str | None, PHONE_REF] = None,
        basket_skus: Annotated[list[str] | None, "Chỉ khi tách đơn: máy lọc không khí ở đơn khác cùng ngày"] = None,
    ) -> str:
        """Tạo MỘT đơn, sau khi em đã đọc lại đơn ở lượt trước và khách xác nhận (khách vừa nêu mua hay địa chỉ lần đầu thì đọc
        lại, chưa gọi; khách bảo chốt mà không nói cách thanh toán thì COD). sku + qty + price_vnd (một mẫu) hoặc lines (nhiều dòng). Lỗi: missing_address, sku_not_quoted,
        out_of_stock, price_mismatch (kèm expected_units), cod_limit_exceeded (COD > 10tr), address_unconfirmed (địa chỉ cũ
        chưa xác nhận: hỏi lại khách). Khách mua thêm sau một đơn cũ: chỉ lên món mới, không đưa món đã có đơn vào."""
        phone = phone_of(runtime, phone_ref)
        if not phone:
            return dump({"error": "missing_phone", "detail": "Chưa có SĐT khách. Xin khách SĐT nhận hàng rồi truyền "
                         "phone_ref=[PHONE_n]."})
        if not address:
            known = _known_addresses(runtime.state)
            said = said_address(_last_customer_text(runtime.state))
            return dump({"error": "missing_address", "detail": "Thiếu address. " + (
                f"Khách vừa nói: \"{_last_customer_text(runtime.state)}\", gọi lại ngay với phần địa chỉ trong câu đó." if said else
                f"Địa chỉ đã biết: {', '.join(known)}; khách chọn chỗ nào thì gọi lại với chỗ đó." if known else
                "Khách chưa cho địa chỉ thì KHÔNG tạo đơn: xin địa chỉ, hoặc nói em lên đơn khi có địa chỉ.")})
        real = pii.restore(address, vault_of(runtime))
        if real.startswith("[ADDRESS_") and not said_address(_last_customer_text(runtime.state)):
            # no address stands for this token and none was said in this turn: the remembered one is meant (J168)
            remembered = (((runtime.state.get("brief") or {}).get("profile_facts") or {}).get("address") or {}).get("value")
            if remembered:
                address = real = str(remembered)
        problem = _address_problem(runtime.state, address, real)
        if problem:
            return dump(problem)
        if (full := _full_address(runtime.state, real)) != real:
            address = real = full
        if pii.not_an_address(real):
            return dump({"error": "invalid_address", "detail": f"{address} không phải địa chỉ giao. Chưa tạo đơn: xin khách địa chỉ "
                         "giao (số nhà, đường, phường / xã, quận / huyện, tỉnh)."})
        old = _unconfirmed_old_address(runtime.state, real)
        if old:
            return dump({"error": "address_unconfirmed", "detail": f"Địa chỉ này ghi từ {old}, đã lâu và khách chưa xác nhận "
                         "trong cuộc này. Chưa tạo đơn: nói lại địa chỉ đó và hỏi khách còn đúng không, rồi mới tạo."})
        items = [{"sku": await _resolve_sku(ln.sku), "qty": ln.qty, "price_vnd": ln.price_vnd} for ln in lines] if lines \
            else [{"sku": await _resolve_sku(sku), "qty": qty, "price_vnd": price_vnd}]
        if any(not it["sku"] for it in items):
            return dump({"error": "unknown_sku", "detail": "Không tìm thấy mẫu này trong catalog. Gọi catalog__search để lấy "
                         "đúng SKU rồi tạo đơn lại."})
        # a product with size / colour variants is ordered by its variant SKU (J145: "SKU-JK-WND" for a jacket in size S)
        base = next((it["sku"] for it in items if variants.variants_of(it["sku"])), None)
        if base:
            return dump({"error": "variant_required", "sku": base, "variants": variants.variants_of(base),
                         "detail": f"{base} có biến thể size / màu: tạo đơn bằng mã biến thể khách chọn "
                                   "(hỏi size / màu nếu chưa biết), không dùng mã gốc."})
        # one order per product per call: lines already ordered in this call are dropped (the model lost track);
        # nothing new left → the existing order id is handed back instead of a second order
        done, existing = set(), None
        for _t, name, _a, r in tool_calls(runtime.state.get("messages", [])):
            if name == "order__create" and r.get("order_id") and not r.get("error"):
                done |= {r.get("sku")} | {ln.get("sku") for ln in r.get("lines") or []} | set(r.get("_skus") or [])
                existing = r["order_id"]
        fresh = [it for it in items if it["sku"] not in done]
        # quantity against the customer's words (E13: "lấy thêm 1 máy" ordered as 2): one product only, warned once
        if fresh and len({it["sku"] for it in fresh}) == 1:
            total = sum(it["qty"] for it in fresh)
            stated = stated_qty([m.text for m in runtime.state.get("messages", []) if isinstance(m, HumanMessage)])
            warned = any(name == "order__create" and r.get("error") == "qty_mismatch" and r.get("qty") == total
                         for _t, name, _a, r in tool_calls(runtime.state.get("messages", [])))
            if stated and total not in stated[0] and not warned:
                return dump({"error": "qty_mismatch", "qty": total, "customer_said": stated[1],
                             "detail": f"Đơn có {total} sản phẩm nhưng lời khách gần nhất là \"{stated[1]}\". Mua thêm sau "
                                       "đơn cũ thì số lượng là số khách nói mua thêm, không cộng máy đã mua. Tạo lại đơn "
                                       "đúng số khách nói; nếu khách thật sự muốn số khác thì đọc lại và hỏi xác nhận."})
        if not fresh:
            return dump({"error": "duplicate_order", "order_id": existing, "detail": "Đơn cho mẫu này đã tạo trong cuộc "
                         "gọi này rồi. Không tạo lại; đọc lại mã đơn đã có cho khách, cần đổi thì dùng order__update."})
        # a new basket that also carries a product of an earlier order (test call KB07: shoes ordered together with the
        # water filter bought the week before, a second filter order). Refused once: after asking, the model may resend.
        if len({it["sku"] for it in fresh}) > 1:
            old = {ln.get("sku"): o["order_id"] for o in (await run("order__status", customer_phone=phone)).get("orders", [])
                   if o.get("status") == "created" for ln in (o.get("lines") or [o])}
            again = sorted({it["sku"] for it in fresh} & set(old))
            asked = any(name == "order__create" and r.get("error") == "already_ordered"
                        for _t, name, _a, r in tool_calls(runtime.state.get("messages", [])))
            if again and not asked:
                return dump({"error": "already_ordered", "skus": again, "order_ids": [old[s] for s in again],
                             "detail": "Mẫu này đã nằm trong đơn trước. Đơn mới chỉ gồm món khách mua lần này: bỏ mẫu đó. "
                                       "Chỉ giữ khi khách nói muốn mua THÊM một cái nữa (hỏi lại khách)."})
        # a SKU not quoted exactly in this call (the model may know only the parent product from the Call Brief):
        # quote it now and take the price from pricing, so a promotion the brief could not show is not lost (J125)
        quoted = _quoted(runtime.state)
        per_sku = {it["sku"]: sum(1 for o in fresh if o["sku"] == it["sku"]) for it in fresh}
        for it in fresh:
            if it["sku"] not in quoted:
                q = await run("pricing__get_quote", sku=it["sku"], on=on_of(runtime), customer_phone=phone,
                              address=pii.restore(address, vault_of(runtime)))
                if q.get("error"):
                    return dump({"error": "sku_not_quoted", "detail": f"Không báo giá được mẫu {it['sku']}: {q.get('error')}."})
                # one line: pricing is authoritative; several lines of one SKU carry per-unit prices (2nd unit 50% off)
                if per_sku[it["sku"]] == 1 and isinstance(q.get("final_price_vnd"), int):
                    it["price_vnd"] = q["final_price_vnd"]
                elif it["price_vnd"] is None:
                    it["price_vnd"] = q.get("final_price_vnd")
        single = len(fresh) == 1 and not lines
        sent_calls.record(runtime.tool_call_id, {"customer_phone": phone})
        created = await run(
            "order__create", customer_phone=phone, sku=fresh[0]["sku"] if single else None, qty=fresh[0]["qty"] if single else 1,
            price_vnd=fresh[0]["price_vnd"] if single else None, lines=None if single else fresh,
            promo_code=promo_code, payment=payment, address=pii.restore(address, vault_of(runtime)), on=on_of(runtime),
            basket_skus=[_sku(s) for s in basket_skus] if basket_skus else None,
        )
        if isinstance(created, dict) and created.get("error") == "price_mismatch":
            units = created.get("expected_units") or []
            if len(units) == 1:
                created = {**created, "expected_price_vnd": units[0].get("price_vnd")}
            created["detail"] = ("Giá trong đơn khác giá hiện hành. Tạo lại đơn với đúng giá trong expected_units / "
                                 "expected_price_vnd và nói giá đó cho khách.")
        if isinstance(created, dict) and created.get("order_id") and not created.get("error"):
            # `_args`: what the shop system received (resolved SKUs, filled prices); the trace records these, not the
            # model's spelling ("Samsung-AX40"), since BTC scores the call that was made
            sent = ({"sku": fresh[0]["sku"], "qty": fresh[0]["qty"], "price_vnd": fresh[0]["price_vnd"]} if single
                    else {"lines": fresh})
            sent.update({k: v for k, v in (("promo_code", promo_code), ("payment", payment), ("address", address)) if v})
            created = {**created, "_skus": [it["sku"] for it in fresh], "_args": sent}
        return dump(created, runtime)

    @tool("order__status")
    async def order_status(
        runtime: ToolRuntime[CallContext, CallState],
        order_id: Annotated[str | None, "Mã đơn"] = None,
        by_phone: Annotated[bool, "True = tra theo SĐT khách đang nói chuyện"] = False,
    ) -> str:
        """Tra đơn theo mã đơn hoặc theo SĐT khách (gồm đơn cũ trong CRM và đơn vừa tạo)."""
        current = runtime.state.get("customer") or {}
        result = await run("order__status", order_id=order_id, customer_phone=current.get("phone") if by_phone else None)
        mine = set()
        if _full_access(current) and current.get("phone"):
            own = await run("order__status", customer_phone=current["phone"])
            mine = {o["order_id"] for o in own.get("orders", [])}
        result["orders"] = [o if o.get("order_id") in mine else {"order_id": o.get("order_id"), "status": o.get("status")}
                            for o in result.get("orders", [])]
        return dump(result, runtime)

    @tool("order__update")
    async def order_update(
        order_id: Annotated[str, "Mã đơn"],
        action: Annotated[Literal["exchange_size", "exchange_product", "return", "update_address"], "Việc cần làm"],
        runtime: ToolRuntime[CallContext, CallState],
        new_variant_sku: Annotated[str | None, "variant_sku mới, bắt buộc khi đổi size/sản phẩm"] = None,
        reason: Annotated[str | None, "Lý do"] = None,
    ) -> str:
        """Đổi size/sản phẩm, trả hàng hoặc sửa địa chỉ theo chính sách DT-03/DT-07 cho một đơn ĐÃ CÓ mã (`order_id` từ
        order__status hoặc Call Brief); gọi khi khách đã yêu cầu đúng việc đó. Khách xác nhận đơn em vừa đọc lại mà
        chưa có mã đơn là đơn mới: gọi order__create, không gọi tool này. Đổi mẫu / đổi size chỉ gọi khi khách đã TỰ NÓI mẫu
        hoặc size mới trong cuộc này và đồng ý đổi; khách mới hỏi "đổi được không" thì trả lời và hỏi muốn đổi sang gì,
        không chọn thay. Đơn `status` created = chưa giao: đổi trước khi giao, không đọc điều kiện đổi trả sau khi nhận.
        `extra_payment_vnd` là giá mẫu mới trừ số khách đã trả cho mẫu cũ: nói đúng như vậy, không đoán lý do là khuyến
        mãi hết hạn. Tool không đổi được cách thanh toán: khách muốn đổi thì nói chưa đổi được trên hệ thống và đề nghị
        chuyển nhân viên. Chưa gọi thì không nói "em đã / đang làm thủ tục". Kết quả, nói đúng nghĩa từng field:
        `fee_vnd` = phí đổi khách trả (lần đổi đầu 0đ); `extra_payment_vnd` = khách trả thêm phần chênh giá (>0 thì
        KHÔNG nói "không phát sinh phí"); `refund_vnd` = tiền shop hoàn; `refund_days` = thời gian HOÀN TIỀN, không
        phải thời gian đổi hay giao lại hàng; `status` pickup_scheduled = shop sẽ đến lấy hàng."""
        if action in ("exchange_size", "exchange_product") and new_variant_sku:
            # Safety net for consent (test call KB01: the model picked AirPure X itself and exchanged the order).
            messages = runtime.state.get("messages", [])
            humans = [i for i, m in enumerate(messages) if isinstance(m, HumanMessage)]
            said = [messages[i].text for i in humans]
            if humans:
                said += [m.text for m in messages[:humans[-1]] if isinstance(m, AIMessage) and m.text][-1:]
            item = next(iter((await run("catalog__search", sku=_sku(new_variant_sku))).get("items") or []), {})
            if not exchange_confirmed(action, item.get("name") or "", _sku(new_variant_sku), said):
                return dump({"error": "target_not_confirmed", "detail": "Khách chưa chọn mẫu / size này trong cuộc. Nói rõ "
                             "mẫu mới, giá và tiền chênh, hỏi khách đồng ý đổi không; khách đồng ý mới gọi lại."}, runtime)
        before = next(iter((await run("order__status", order_id=order_id)).get("orders") or []), {})
        sent_calls.record(runtime.tool_call_id)
        result = await run("order__update", order_id=order_id, action=action, new_variant_sku=_sku(new_variant_sku),
                           reason=reason, on=on_of(runtime))
        if isinstance(result, dict) and not result.get("error"):
            # dev J083 / J091: "lấy lại giày trong 3-5 ngày" — the tool has no pickup date; refund_days filled the gap
            result["note"] = ("Kết quả không có ngày lấy / giao hàng cụ thể: không nêu số ngày cho việc đó. refund_days "
                              "chỉ là thời gian hoàn tiền" + ("; khách trả thêm extra_payment_vnd, không nói 'không phát "
                              "sinh phí'; số đó là giá mẫu mới trừ số khách đã trả cho mẫu cũ, không giải thích bằng "
                              "khuyến mãi hết hạn" if (result.get("extra_payment_vnd") or 0) > 0 else "") + ".")
        if isinstance(result, dict) and not result.get("error") and before.get("status") == "created":
            result["note"] = (result.get("note") or "") + " Đơn CHƯA giao: không nói shop đến lấy hàng cũ hay gửi trả hàng."
        return dump(result, runtime)

    @tool("schedule__callback")
    async def schedule_callback(
        callback_at: Annotated[str, "Thời điểm ISO 'YYYY-MM-DDTHH:MM', đã quy đổi từ lời khách theo ngày cuộc gọi"],
        runtime: ToolRuntime[CallContext, CallState],
        note: Annotated[str | None, "Ghi chú cho lần gọi lại"] = None,
        phone_ref: Annotated[str | None, PHONE_REF] = None,
    ) -> str:
        """Đặt lịch để EM gọi lại khách. Gọi ngay trong lượt khách nhờ gọi lại (hoặc đồng ý đặt lịch) và đã nêu giờ
        hoặc buổi (kể cả câu ngắn "10h sáng mai nha"), một lần cho mỗi thời điểm. KHÔNG gọi khi khách nói chính
        khách sẽ gọi lại (hỏi trước có cần em đặt lịch không), hoặc mới nêu ngày mà chưa có giờ (hỏi giờ, không tự
        điền giờ). Lịch chỉ tồn tại khi tool trả `callback_id`: chưa gọi thì không nói "đã đặt / đã ghi lịch".
        Khách nói khoảng giờ ("3-5h chiều") thì đặt mốc đầu. Khách nêu buổi / giờ mà không nêu ngày ("tối sau 7h",
        "8h tối", "chiều nay") là HÔM NAY; chỉ sang ngày khác khi khách nói "mai", một thứ hay một ngày. Nếu rơi vào ngày nghỉ/ngoài giờ, lịch bị dời
        (`moved_from`) và phải báo khách thời điểm mới. Lỗi `slot_busy`: khung đó đã kín lịch, CHƯA đặt; báo khách và
        hỏi khách chọn một giờ trong `free`, khách chọn giờ nào thì gọi lại với giờ đó (khách vẫn muốn giờ cũ thì
        gọi lại đúng giờ cũ)."""
        phone = phone_of(runtime, phone_ref)
        if not phone:
            return dump({"error": "missing_phone", "detail": "Chưa có SĐT để gọi lại. Xin khách SĐT rồi truyền phone_ref."})
        if _time_missing(runtime.state):
            return dump({"error": "missing_time",
                         "detail": "Khách chưa nói giờ hay buổi nên CHƯA đặt lịch; không tự chọn giờ. Khách nhờ em gọi lại thì "
                                   "hỏi tiện giờ nào; khách nói tự gọi lại thì hỏi có cần em đặt lịch cho mình luôn không."})
        earlier = tool_calls(runtime.state.get("messages", []))
        # Outside opening hours the mock shifts BACKWARDS to 08:00 the same day, which loses a request made for the
        # evening (J093). Move it to the nearest workable slot ourselves: before opening → same day at opening; after
        # closing → next day at opening (Sunday opens 09:00, LN-01); keep the requested time as `moved_from`.
        requested, same_day = callback_at, None
        try:
            at = datetime.fromisoformat(callback_at)
        except ValueError:
            at = None
        if at is not None:
            # Safety net (J049): the customer named only an hour / part of the day ("tối sau 7h") = today, but the model
            # booked a later day. Keep the hour, use the call date.
            said = [m.text for m in runtime.state.get("messages", []) if isinstance(m, HumanMessage)]
            last = said[-1] if said else ""
            on = date.fromisoformat(on_of(runtime)) if on_of(runtime) else None
            if on and last and last != CLOSING_CUE and at.date() > on and not DAY_REF_RX.search(fold(last)) \
                    and (HOUR_RX.search(fold(last)) or DAY_PART_RX.search(unicodedata.normalize("NFC", last).lower())):
                at = at.replace(year=on.year, month=on.month, day=on.day)
                callback_at = requested = at.isoformat(timespec="minutes")
                same_day = callback_at
            opens = 9 if at.weekday() == 6 else 8
            if at.hour < opens:
                callback_at = at.replace(hour=opens, minute=0).isoformat(timespec="minutes")
            elif at.hour >= 21:
                nxt = at + timedelta(days=1)
                callback_at = nxt.replace(hour=9 if nxt.weekday() == 6 else 8, minute=0).isoformat(timespec="minutes")
        busy = await _busy_slot(callbacks, callback_at, earlier)
        if busy:
            return dump(busy, runtime)
        sent_calls.record(runtime.tool_call_id, {"customer_phone": phone})
        result = await run("schedule__callback", customer_phone=phone, callback_at=callback_at,
                           note=pii.restore(note, vault_of(runtime)),
                           requested_at=requested if callback_at != requested else None)
        if callbacks is not None and isinstance(result, dict) and result.get("callback_id"):
            booked = [r["callback_id"] for _t, name, _a, r in earlier if name == "schedule__callback" and r.get("callback_id")]
            callbacks.booked(result["callback_id"], replaces=booked[-1] if booked else None)
        if isinstance(result, dict) and result.get("callback_id"):
            result = {**result, "say": callback_say(result)}
            if same_day:  # the call actually sent (trace shows it, like order__create `_args`)
                result["_args"] = {"callback_at": same_day, **({"note": note} if note else {})}
        return dump(result, runtime)

    @tool("handoff__transfer")
    async def handoff_transfer(brief: HandoffBrief, runtime: ToolRuntime[CallContext, CallState]) -> str:
        """Chuyển máy cho người thật kèm brief. Chỉ khi y tế / khiếu nại nặng / khách đòi gặp người. Khách chỉ hỏi
        em là người hay máy thì chưa phải đòi gặp người: nói em là trợ lý AI, hỏi khách có muốn gặp nhân viên (PB-07)."""
        # One transfer per call: a second one is answered with the first ticket (the model looped on it).
        done = [r for _t, name, _a, r in tool_calls(runtime.state.get("messages", []))
                if name == "handoff__transfer" and r.get("ticket_id")]
        if done:
            return dump({"error": "already_transferred", "ticket_id": done[0]["ticket_id"],
                         "detail": "Đã chuyển máy trong cuộc này. Không gọi lại handoff__transfer; trả lời khách "
                                   "ngắn rằng nhân viên chuyên môn sẽ liên hệ."})
        payload = brief.model_dump()
        current = runtime.state.get("customer") or {}
        payload["customer_phone"] = phone_of(runtime, None) or ""
        payload["customer_id"] = current.get("customer_id") if not current.get("provisional") else None
        payload["customer_name"] = payload.get("customer_name") or current.get("name")
        payload["channel"] = runtime.state.get("channel") or None
        # BTC's HandoffBrief types these two as plain strings: leave them out rather than send null
        payload = {k: v for k, v in payload.items() if v is not None or k not in ("channel", "escalation_reason_detail")}
        payload["facts_confirmed"] = dict((runtime.state.get("brief") or {}).get("profile_facts") or {})
        payload["generated_at"] = datetime.now().isoformat(timespec="seconds")
        sent_calls.record(runtime.tool_call_id, {"brief": payload})
        return await call("handoff__transfer", runtime, brief=payload)

    @tool("privacy__delete_data")
    def privacy_delete_data(reason: Annotated[str | None, "Lời khách, ngắn"] = None) -> str:
        """Ghi nhận yêu cầu xóa dữ liệu cá nhân (QT-06). Chỉ gọi sau khi đã hỏi xác nhận lại một câu và khách
        đồng ý. Hồ sơ và lịch sử tư vấn bị xóa khi kết thúc cuộc gọi; lịch sử đơn hàng vẫn giữ."""
        return dump({"ok": True, "delete_within_hours": 72, "kept": "lịch sử đơn hàng (SĐT ẩn danh)",
                     "after": "khách gọi lại được coi là khách mới"})

    @tool("memory__search")
    async def memory_search(
        query: Annotated[str, "Từ khóa: sản phẩm, đơn, điều khách từng nói"],
        runtime: ToolRuntime[CallContext, CallState],
    ) -> str:
        """Tìm trong lịch sử các cuộc trước của chính khách này (chỉ đọc). Dùng khi khách nhắc chuyện cũ mà
        Call Brief không có."""
        current = runtime.state.get("customer") or {}
        if not _full_access(current):
            return dump({"hits": [], "detail": "Chưa xác định khách, không tra lịch sử."})
        try:
            result = await client.call(MEMORY, "memory__search", {"customer_id": current["customer_id"], "query": query})
        except ToolError as exc:
            result = {"hits": [], "error": "tool_error", "detail": str(exc)[:200]}
        return dump(result, runtime)

    tools = [
        crm_get_customer, catalog_search, inventory_check, pricing_get_quote, pricing_quote_order, order_create,
        order_status, order_update, schedule_callback, handoff_transfer, privacy_delete_data,
    ]
    return tools + [memory_search] if memory else tools
