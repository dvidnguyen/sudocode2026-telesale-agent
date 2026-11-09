"""Rules the reference agent must follow, checked in code (HD-01, HD-02).

Used twice: by the conversation loop to block a bad call before it reaches the transcript, and by
`quality_report` as a gate on sessions already written.
"""

from __future__ import annotations

import re
import unicodedata

# Amounts: 4.890.000 / 4,890,000 / 4890000 (not 0-leading phones / CCCD, not ids such as OD600007).
PRICE_RX = re.compile(r"(?<![\w.,])(?:[1-9]\d{0,2}(?:[.,]\d{3})+|[1-9]\d{5,})(?![\d.,]\d)")
# The agent confirming an address it already holds instead of reading it out (HD-02 allows "vẫn giao về … ").
KNOWN_ADDRESS_RX = re.compile(r"địa chỉ (cũ|trên|này|đó|như (lần|hôm) trước|lần trước|hôm trước|đã lưu|quen)", re.I)


def amounts(text: str) -> set[int]:
    """Money amounts written in `text`."""
    return {int(re.sub(r"[.,]", "", m)) for m in PRICE_RX.findall(text or "")}


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFC", (text or "").lower())
    return re.sub(r"\s+", " ", text)


def address_read_back(text: str, address: str) -> bool:
    """`text` reads out `address` (its first part: house number + street) or points at a known address."""
    if KNOWN_ADDRESS_RX.search(text or ""):
        return True
    head = _fold(address.split(",")[0])
    return bool(head) and head in _fold(text)


def customer_text(turns) -> str:
    """All customer turns joined (`turns` are ConversationTurn objects or dicts)."""
    return "\n".join((t["text"] if isinstance(t, dict) else t.text) or "" for t in turns
                     if (t["speaker"] if isinstance(t, dict) else t.speaker) == "C")


def last_agent_text(turns) -> str:
    """Text of the agent's latest spoken turn (`turns` are ConversationTurn objects or dicts)."""
    for turn in reversed(list(turns)):
        speaker = turn["speaker"] if isinstance(turn, dict) else turn.speaker
        text = turn["text"] if isinstance(turn, dict) else turn.text
        if speaker == "A" and text:
            return text
    return ""


def order_not_ready(args: dict, read_back: str, known: str | None = None, checked: set[str] | None = None) -> list[str]:
    """What is missing before `order.create(args)` may run, given the agent's last spoken turn (HD-02).

    `known`: text the address may come from (customer turns, earlier sessions, CRM); None skips that check.
    `checked`: SKUs with a successful `inventory.check` this session before this call; None skips that check.
    """
    missing = []
    if checked is not None and args.get("sku") not in checked:
        missing.append("stock_unchecked")
    if not str(args.get("address") or "").strip():
        missing.append("address")
    elif known is not None and _fold(str(args["address"]).split(",")[0]) not in _fold(known):
        missing.append("address_unknown")  # not said by the customer nor on file
    if not str(args.get("payment") or "").strip():
        missing.append("payment")
    price = args.get("price_vnd")
    qty = args.get("qty") or 1
    said = amounts(read_back)
    # A basket read-back may give only the total, which is larger than any one item's price.
    if not said or (isinstance(price, int) and not {price, price * int(qty)} & said and max(said) <= price * int(qty)):
        missing.append("read_back_price")
    if not {"address", "address_unknown"} & set(missing) and not address_read_back(read_back, str(args["address"])):
        missing.append("read_back_address")
    return missing


# VC-02: 25.000đ inner city, 35.000đ between provinces, +30.000đ for bulky goods outside the city.
SHIPPING_FEES_VND = {25_000, 35_000, 30_000, 55_000, 65_000}
# Customer cues that justify handoff.transfer (HD-04): medical / child safety questions, or asking for a person.
HANDOFF_CUES = re.compile(r"gặp (người|nhân viên)|người thật|người (có trách nhiệm|phụ trách)|quản lý|cấp trên|bác sĩ|"
                          r"thuốc|bệnh|mang thai|có bầu|cho con bú|dị ứng|an toàn cho|trẻ nhỏ|con nhỏ|người già|"
                          r"lớn tuổi|khiếu nại|tiểu đường|huyết áp", re.I)


def basket_matches(said: int, orders_total: int) -> bool:
    """The total read back equals the orders' total, or the orders' total plus a shipping fee (HD-06, VC-02)."""
    return said == orders_total or said - orders_total in SHIPPING_FEES_VND


# "tổng …" up to the end of the sentence: "tổng 11.860.000đ", "tổng cả 2 đơn vẫn 11.860.000đ".
TOTAL_RX = re.compile(r"tổng([^.?!]|[.,](?=\d))*", re.I)


def read_back_total(read_back: str) -> int | None:
    """The total said in the read-back: the largest amount after "tổng" in the same sentence, if any."""
    found = [max(said) for m in TOTAL_RX.finditer(read_back or "") if (said := amounts(m.group()))]
    return max(found) if found else None


# The agent saying a change is done (HD-02 step 5): tool name -> claim. order.update needs an existing order in the
# same sentence (an order id, "địa chỉ giao", "đơn đã đặt"...) so editing a basket before any order is not counted.
DONE_CLAIM_RX = {
    "order.create": re.compile(r"\b(đã|vừa)\s+(lên|tạo|chốt)\s+đơn\b|\blên đơn\s+(rồi|xong)\b", re.I),
    "order.update": re.compile(r"\b(đã|vừa)\s+(ghi nhận\s+)?(cập nhật|đổi|sửa)\b"
                               r"(?=[^.?!]*(OD\d|địa chỉ giao|\bđơn\s+(hàng\s+)?(của|cũ|đã)))", re.I),
    "schedule.callback": re.compile(r"\b(đã|vừa)\s+(ghi|đặt|lên)\s+lịch\b|\bghi lịch\s+rồi\b", re.I),
}


def unbacked_claims(text: str, done: set[str]) -> list[str]:
    """Tools whose result `text` announces although none of them has succeeded yet (`done`: tools that have)."""
    return [tool for tool, rx in DONE_CLAIM_RX.items() if tool not in done and rx.search(text or "")]


def checked_skus(turns) -> set[str]:
    """SKUs with a successful `inventory.check` in `turns` (ConversationTurn objects or dicts)."""
    return stock_checked([c for t in turns for c in (t.get("tool_calls") if isinstance(t, dict) else t.tool_calls) or []])


def stock_checked(calls) -> set[str]:
    """SKUs with a successful `inventory.check` among `calls` (ToolCall objects or dicts)."""
    out = set()
    for call in calls:
        name, args, result = (call["name"], call.get("args") or {}, call.get("result") or {}) if isinstance(call, dict) \
            else (call.name, call.args, call.result)
        if name == "inventory.check" and "error" not in result:
            out.add(args.get("sku"))
    return out


def update_key(args: dict) -> tuple:
    """What an `order.update` changes. The new address only travels in `reason`, so two address updates of one order
    count as the same change (no journey changes an address twice)."""
    return args.get("order_id"), args.get("action"), args.get("new_variant_sku")


def stale_amounts(text: str, stale_pool: set[int], quoted_this_session: bool) -> list[int]:
    """Amounts in `text` that only come from an earlier session, said before any quote in this session (HD-01)."""
    if quoted_this_session:
        return []
    return sorted(amounts(text) & stale_pool)
