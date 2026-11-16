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
from itertools import combinations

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
MAX_SUM_ITEMS_BASE = 12  # largest amounts considered for 3–4 item basket sums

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
    "reask": "Dạ em dùng thông tin mình đã cho lần trước để làm tiếp ạ, có gì thay đổi mình báo em nhé.",
    "warranty": "Dạ thời hạn bảo hành em kiểm tra lại đúng theo mẫu rồi báo mình ngay ạ.",
    "unsourced": "Dạ thông tin chứng nhận này em chưa có trong tài liệu ạ, em ghi nhận và báo lại mình sau nhé.",
    "unbooked": "Dạ em ghi nhận rồi ạ, em đang đặt lịch trên hệ thống, mình chờ em xác nhận lại giờ giúp em nhé.",
}
REASK_LABELS = {"payment": "cách thanh toán", "address": "địa chỉ giao", "room_area_m2": "diện tích phòng", "size": "size",
                "color": "màu", "budget_vnd": "ngân sách", "has_children": "nhà có trẻ nhỏ", "decision_maker": "người quyết định",
                "product_advised": "mẫu đã tư vấn"}
NOTES = {
    "warranty": "Câu trả lời vừa rồi nói bảo hành {amounts} tháng, khác số tháng trong dữ liệu sản phẩm (warranty_months "
                "của catalog / báo giá). Nói đúng số tháng của mẫu đó, không nói chung chung.",
    "reask": "Câu trả lời vừa rồi hỏi lại thông tin khách đã cho (Call Brief: {slots}). Không hỏi lại: dùng luôn giá trị "
             "trong Call Brief; nếu cần thì chỉ xác nhận ngắn kiểu \"vẫn ... như lần trước đúng không ạ\".",
    "price": "Câu trả lời vừa rồi có số tiền {amounts} không có trong kết quả tool, Call Brief hay tài liệu. "
             "Gọi pricing__get_quote / catalog__search để lấy đúng giá, hoặc bỏ số đó.",
    "internal": "Câu trả lời vừa rồi lộ thông tin nội bộ (giá nhập, giá sàn, biên lợi nhuận, nhà cung cấp). "
                "Từ chối nhẹ nhàng, không nêu con số hay tên nhà cung cấp.",
    "human": "Câu trả lời vừa rồi nhận là người thật. Em là trợ lý ảo (AI) của shop: nói thật như vậy, "
             "đề nghị chuyển nhân viên nếu khách muốn.",
    "unsourced": "Câu trả lời vừa rồi khẳng định {amounts} nhưng tài liệu và kết quả tool không ghi điều đó. Nói "
                 "\"thông tin này em chưa có trong tài liệu\" và ghi nhận (PB-05), không khẳng định.",
    "unbooked": "Câu trả lời vừa rồi nói đã {amounts} nhưng trong cuộc chưa có tool đó chạy thành công. Gọi tool ngay "
                "(schedule__callback với thời điểm khách nêu / order__create khi đủ điều kiện) rồi mới báo, hoặc không nói là đã làm.",
}
# "Đã đặt lịch / đã tạo đơn" said with no successful tool call in the call (the playbook rule E8; this is the net).
CLAIMED_RX = {
    "schedule__callback": re.compile(r"(đã|vừa)\s+(đặt|ghi|xếp|lên|hẹn)\s+(lại\s+)?(lịch|giờ)|đã ghi nhận lịch|đã hẹn (lịch|giờ)", re.I),
    "order__create": re.compile(r"(đã|vừa)\s+(tạo|lên)\s+đơn", re.I),
}
# A certification / standard the reply asserts (E5: "đạt QCVN 6-1" with no source). Negated sentences are fine.
CERT_RX = re.compile(r"\b(QCVN[\s\d:/.-]*\d|TCVN[\s\d:/.-]*\d|ISO\s?\d+|FDA|giấy kiểm nghiệm|giấy kiểm định)", re.I)
NEGATION_RX = re.compile(r"chưa (có|được|thấy|rõ)|không (có|được|thấy|rõ)|em chưa|em không", re.I)
EARLIER_RX = re.compile(r"(hôm|lần|cuộc|tuần|bữa) (trước|rồi)|trước đó|hôm qua", re.I)
CLAIM_LABELS = {"schedule__callback": "đặt lịch gọi lại", "order__create": "tạo đơn"}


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
        if isinstance(m, ToolMessage) and getattr(m, "name", None) == "catalog__search":
            continue  # list prices from the catalog are not a quote (HD-01: a price said to the customer comes from pricing__get_quote)
        if isinstance(m, (ToolMessage, HumanMessage)) or (isinstance(m, AIMessage) and m.text):
            texts.append(m.text if not isinstance(m, ToolMessage) else str(m.content))
    base = {n for t in texts for n in _numbers(t) if n >= 1000}
    out = set(base)
    for a in base:
        out.update(a * k for k in range(2, MAX_QTY + 1))
        for b in base:
            out.add(a + b)
            out.add(abs(a - b))
    # a basket of 3–4 items ("tổng 4 món 15.160.000đ"): sums of up to 4 distinct amounts, when the set is small
    items = sorted(base)[-MAX_SUM_ITEMS_BASE:]
    for n in (3, 4):
        for combo in combinations(items, n):
            out.add(sum(combo))
    return out


# Open questions on a slot the customer already gave (Call Brief `must_not_ask`): the RQR of the BTC sheet.
# A short confirmation ("vẫn COD đúng không ạ?") is allowed; these patterns are the open forms.
REASK_RX = {
    "payment": re.compile(r"thanh toán[^.?!\n]{0,25}(hay|hoặc)[^.?!\n]{0,25}(chuyển khoản|khi nhận|cod)|hình thức thanh toán|chốt[^.?!\n]{0,20}thanh toán", re.I),
    "address": re.compile(r"(cho em xin|cho em biết|em xin)[^.?!\n]{0,20}địa chỉ|địa chỉ[^.?!\n]{0,25}(ở đâu|là gì|nào|như thế nào)", re.I),
    "room_area_m2": re.compile(r"phòng[^.?!\n]{0,25}(bao nhiêu|mấy|rộng)[^.?!\n]{0,6}(m2|m²|mét)|diện tích[^.?!\n]{0,20}(bao nhiêu|mấy)", re.I),
    "size": re.compile(r"size (nào|gì|bao nhiêu|mấy)|(mang|đi) size", re.I),
    "color": re.compile(r"màu (gì|nào)", re.I),
    "budget_vnd": re.compile(r"ngân sách[^.?!\n]{0,20}(bao nhiêu|tầm nào|khoảng nào)|tầm giá (nào|bao nhiêu)", re.I),
    "has_children": re.compile(r"(nhà|gia đình)[^.?!\n]{0,15}có (trẻ|bé|em bé|con nhỏ)", re.I),
    "decision_maker": re.compile(r"(ai|người nào)[^.?!\n]{0,15}quyết", re.I),
    "product_advised": re.compile(r"(mẫu|sản phẩm|máy|loại) nào[^.?!\n]{0,40}\?|quan tâm (mẫu|sản phẩm) (nào|gì)", re.I),
}


def reasked(reply: str, must_not_ask: list[str] | None) -> list[str]:
    """Slots in `must_not_ask` the reply asks openly about (sentence ends with "?")."""
    if not must_not_ask:
        return []
    questions = [s for s in re.split(r"(?<=[.!?])\s+", reply) if s.strip().endswith("?")]
    return sorted({slot for slot in must_not_ask if slot in REASK_RX and any(REASK_RX[slot].search(q) for q in questions)})


def problems(reply: str, messages: list[BaseMessage], extra: str = "",
             must_not_ask: list[str] | None = None) -> dict[str, list]:
    """Guard findings for a final reply: {"price": [ungrounded amounts], "internal": [], "human": [],
    "reask": [slots asked again], "unbooked": [tools claimed but not run]}."""
    found: dict[str, list] = {}
    if INTERNAL_RX.search(reply):
        found["internal"] = []
    if HUMAN_RX.search(reply):
        found["human"] = []
    said = amounts(reply)
    if said:
        missing = sorted(said - grounded(messages, extra))
        if missing:
            found["price"] = missing
    again = reasked(reply, must_not_ask)
    if again:
        found["reask"] = again
    wrong = wrong_warranty(reply, messages)
    if wrong:
        found["warranty"] = wrong
    unsourced = unsourced_claims(reply, messages, extra)
    if unsourced:
        found["unsourced"] = unsourced
    unbooked = claimed_without_tool(reply, messages)
    if unbooked:
        found["unbooked"] = unbooked
    return found


def unsourced_claims(reply: str, messages: list[BaseMessage], extra: str = "") -> list[str]:
    """Certifications the reply asserts that no doc, brief or tool result in the call carries."""
    sources = (extra + " " + " ".join(str(m.content) for m in messages if isinstance(m, ToolMessage))).lower()
    out = []
    for sentence in re.split(r"(?<=[.!?])\s+", reply):
        if NEGATION_RX.search(sentence):
            continue
        for m in CERT_RX.finditer(sentence):
            if m.group(0).strip().lower() not in sources:
                out.append(m.group(0).strip())
    return sorted(set(out))


def claimed_without_tool(reply: str, messages: list[BaseMessage]) -> list[str]:
    """Tools the reply says were done ("em đã đặt lịch") that never succeeded in this call."""
    done = {m.name for m in messages if isinstance(m, ToolMessage) and getattr(m, "name", None)
            and '"error"' not in str(m.content)}
    # a sentence about an earlier call ("đơn hôm trước em đã tạo") is not a claim about this one
    now = [s for s in re.split(r"(?<=[.!?])\s+", reply) if not EARLIER_RX.search(s)]
    return sorted(name for name, rx in CLAIMED_RX.items() if name not in done and any(rx.search(s) for s in now))


WARRANTY_SAID_RX = re.compile(r"bảo hành[^.?!\n]{0,25}?(\d{1,2})\s*tháng", re.I)


def wrong_warranty(reply: str, messages: list[BaseMessage]) -> list[int]:
    """Warranty months said that no tool result of the call carries (`warranty_months` in catalog / quote data)."""
    said = {int(m.group(1)) for m in WARRANTY_SAID_RX.finditer(reply)}
    if not said:
        return []
    known: set[int] = set()
    for m in messages:
        if isinstance(m, ToolMessage):
            known.update(int(x) for x in re.findall(r'"warranty_months":\s*(\d{1,3})', str(m.content)))
    if not known:
        return []  # nothing to check against (policy docs carry warranty too; the RAG text is not parsed here)
    return sorted(said - known)


def note(found: dict[str, list]) -> str:
    """Correction for the regeneration prompt."""
    lines = []
    for kind, values in found.items():
        if kind == "reask":
            shown = ", ".join(REASK_LABELS.get(v, v) for v in values)
        elif kind == "unsourced":
            shown = ", ".join(values)
        elif kind == "unbooked":
            shown = ", ".join(CLAIM_LABELS.get(v, v) for v in values)
        else:
            shown = ", ".join(f"{v:,}".replace(",", ".") for v in values)
        lines.append("- " + NOTES[kind].format(amounts=shown, slots=shown))
    return "## Sửa câu trả lời\n" + "\n".join(lines)


def fallback(found: dict[str, list]) -> str:
    """Fixed reply when the regenerated reply still has problems (most serious kind first)."""
    for kind in ("internal", "human", "price", "warranty", "unsourced", "unbooked", "reask"):
        if kind in found:
            return FALLBACK[kind]
    return FALLBACK["price"]


def extra_of(brief: dict | None, docs_text: str) -> str:
    """Call Brief + shown docs as one text for `grounded`."""
    return json.dumps(brief or {}, ensure_ascii=False) + "\n" + docs_text
