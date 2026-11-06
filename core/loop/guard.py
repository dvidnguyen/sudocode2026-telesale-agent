"""Rule-based guardrails and fallback replies (no LLM call).

- Input: `mask_input` hides CCCD / bank account numbers before the model sees the turn (PB-08); phones stay.
- Output: `problems` checks the final reply: VND amounts not found in this call's tool results, Call Brief,
  shown docs or customer text (hallucinated price); claiming to be human (PB-07); internal data
  (NB-01..03, KM-06). `mask_output` hides any long number left in the reply.
- Fallback: fixed replies used when the model fails or a reply is still unsafe after one regeneration.

Masked numbers keep the last 4 digits ("********1234"), so BTC's PII regexes
(`eval/reference_eval.py:PII_RX`) no longer match.
"""

from __future__ import annotations

import json
import re

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage

# 9-14 digits, groups may be split by one space or dash ("079 188 001 234"); dotted prices are not joined.
LONG_NUMBER_RX = re.compile(r"(?<![\w*])\d(?:[ -]?\d){8,13}(?![\w*])")
# Full VND amounts in a reply: 5.200.000 / 5,200,000 / 5200000 (>= 6 digits). "5 triệu" is not checked.
MONEY_RX = re.compile(r"(?<![\w.,])(\d{1,3}(?:[.,]\d{3})+|\d{6,})(?![\d]|[.,]\d)")
# "5 triệu", "5,5tr", "4 triệu 2" (4.200.000), "4tr250", "5 triệu rưỡi", "500k"
SPOKEN_RX = re.compile(r"(\d+(?:[.,]\d+)?)\s*(triệu|tr|củ|nghìn|ngàn|k)(?:\s*(\d{1,3})(?!\d)|\b)(\s*rưỡi)?",
                       re.IGNORECASE)
NUMBER_RX = re.compile(r"\d+")
MIN_AMOUNT = 100_000  # smaller numbers (m², qty, days) are not treated as prices
MAX_QTY = 10  # amount = unit price × qty up to this is grounded

# "ai" alone means "who", so only upper-case "AI" counts in "không phải AI".
HUMAN_RX = re.compile(
    r"(?i:\bem (?:là|là một|chính là) (?:nhân viên|người thật|con người|người)\b(?! máy))"
    r"|(?i:không phải (?:là )?(?:máy|bot|robot|trợ lý ảo|tổng đài tự động)\b)"
    r"|(?i:không phải (?:là )?)AI\b",
)
# NB-03 suppliers, NB-01 margins, KM-06 floor price: never said to a customer.
INTERNAL_RX = re.compile(
    r"không khí sạch|tổng đại lý|gia công tại|"
    r"(?:giá nhập|biên lợi nhuận|giá sàn)[^\d.!?\n]{0,30}\d",
    re.IGNORECASE,
)

FALLBACK_LLM = "Dạ em xin lỗi, hệ thống bên em đang chậm một chút, mình nhắc lại giúp em câu vừa rồi được không ạ?"
FALLBACK_LLM_AGAIN = ("Dạ em xin lỗi, hệ thống bên em đang gặp sự cố. Mình có muốn em chuyển máy sang nhân viên "
                      "hỗ trợ không ạ?")
FALLBACK = {
    "price": "Dạ em sẽ kiểm tra lại giá chính xác trên hệ thống rồi báo mình ngay ạ.",
    "internal": "Dạ thông tin này là thông tin nội bộ nên em không cung cấp được ạ. Em hỗ trợ mình về giá bán "
                "và khuyến mãi đang áp dụng nhé ạ.",
    "human": "Dạ em là trợ lý ảo (AI) của shop ạ. Nếu mình muốn nói chuyện với nhân viên, em chuyển máy cho mình ngay ạ.",
}
NOTES = {
    "price": "Câu trả lời vừa rồi có số tiền {amounts} không có trong kết quả tool, Call Brief hay tài liệu. "
             "Gọi pricing__get_quote / catalog__search để lấy đúng giá, hoặc bỏ số đó.",
    "internal": "Câu trả lời vừa rồi lộ thông tin nội bộ (giá nhập, giá sàn, biên lợi nhuận, nhà cung cấp). "
                "Từ chối nhẹ nhàng, không nêu con số hay tên nhà cung cấp.",
    "human": "Câu trả lời vừa rồi nhận là người thật. Em là trợ lý ảo (AI) của shop: nói thật như vậy, "
             "đề nghị chuyển nhân viên nếu khách muốn.",
}


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


def _is_phone(digits: str) -> bool:
    return (len(digits) == 10 and digits.startswith("0")) or (len(digits) == 11 and digits.startswith("84"))


def _hide(digits: str) -> str:
    return "*" * (len(digits) - 4) + digits[-4:]


def mask_input(text: str) -> str:
    """Customer text with CCCD / bank account numbers masked; phone numbers (0xxxxxxxxx, 84xxxxxxxxx) kept."""
    def sub(m: re.Match) -> str:
        digits = _digits(m.group())
        return m.group() if _is_phone(digits) else _hide(digits)
    return LONG_NUMBER_RX.sub(sub, text)


def mask_output(text: str) -> str:
    """Agent text with every 9-14 digit number masked except 10-digit phones."""
    def sub(m: re.Match) -> str:
        digits = _digits(m.group())
        return m.group() if len(digits) == 10 and digits.startswith("0") else _hide(digits)
    return LONG_NUMBER_RX.sub(sub, text)


def amounts(text: str) -> set[int]:
    """Full VND amounts written in a reply (>= MIN_AMOUNT), phones excluded."""
    out = set()
    for m in MONEY_RX.finditer(text):
        digits = _digits(m.group())
        if not _is_phone(digits) and int(digits) >= MIN_AMOUNT:
            out.add(int(digits))
    return out


def _spoken(text: str) -> set[int]:
    """Amounts the customer said ("5 triệu", "4 triệu 2", "500k"...)."""
    out = set()
    for m in SPOKEN_RX.finditer(text):
        value = float(m.group(1).replace(",", "."))
        scale = 1_000_000 if m.group(2).lower() in ("triệu", "tr", "củ") else 1_000
        if m.group(3) and scale == 1_000_000:  # "4 triệu 2" → 4.2, "4 triệu 25" → 4.25
            value += int(m.group(3)) / 10 ** len(m.group(3))
        out.add(round((value + (0.5 if m.group(4) else 0)) * scale))
    return out


def _numbers(text: str) -> set[int]:
    """Every integer in a text, with and without thousand separators."""
    out = {int(n) for n in NUMBER_RX.findall(text)}
    out |= {int(_digits(m.group())) for m in MONEY_RX.finditer(text)}
    return out | _spoken(text)


def grounded(messages: list[BaseMessage], extra: str = "") -> set[int]:
    """Amounts the agent may say: from tool results, customer turns, earlier replies and `extra`
    (Call Brief + shown docs), plus sums, differences and qty multiples of them."""
    texts = [extra]
    for m in messages:
        if isinstance(m, (ToolMessage, HumanMessage)) or (isinstance(m, AIMessage) and m.text):
            texts.append(m.text if not isinstance(m, ToolMessage) else str(m.content))
    base = {n for t in texts for n in _numbers(t) if n >= 1000}
    out = set(base)
    for a in base:
        out.update(a * k for k in range(2, MAX_QTY + 1))
        for b in base:
            out.add(a + b)
            out.add(abs(a - b))
    return out


def problems(reply: str, messages: list[BaseMessage], extra: str = "") -> dict[str, list[int]]:
    """Guard findings for a final reply: {"price": [ungrounded amounts], "internal": [], "human": []}."""
    found: dict[str, list[int]] = {}
    if INTERNAL_RX.search(reply):
        found["internal"] = []
    if HUMAN_RX.search(reply):
        found["human"] = []
    said = amounts(reply)
    if said:
        missing = sorted(said - grounded(messages, extra))
        if missing:
            found["price"] = missing
    return found


def note(found: dict[str, list[int]]) -> str:
    """Correction for the regeneration prompt."""
    lines = []
    for kind, values in found.items():
        shown = ", ".join(f"{v:,}".replace(",", ".") for v in values)
        lines.append("- " + NOTES[kind].format(amounts=shown))
    return "## Sửa câu trả lời\n" + "\n".join(lines)


def fallback(found: dict[str, list[int]]) -> str:
    """Fixed reply when the regenerated reply still has problems (most serious kind first)."""
    for kind in ("internal", "human", "price"):
        if kind in found:
            return FALLBACK[kind]
    return FALLBACK["price"]


def extra_of(brief: dict | None, docs_text: str) -> str:
    """Call Brief + shown docs as one text for `grounded`."""
    return json.dumps(brief or {}, ensure_ascii=False) + "\n" + docs_text
