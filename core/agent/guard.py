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

from core.agent.normalize import fold
from core.btc.shop import fact_labels, profile_facts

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

# A claim that the shop sells / stocks something, or that two products fit together, needs a tool result or a
# doc behind it (qa_labeled Q51 "có bán màng lọc Sharp" with no tool called; Q47 "khác ren" with no doc saying so).
# "hiện shop có ạ", "bên em có sẵn", "shop còn hàng": the shop-subject forms too (J019 on the dev set said
# "size 38 hiện shop có ạ" with no inventory check); "hiện bên em có chương trình…" is not one (needs a closing word).
AVAILABILITY_RX = re.compile(
    r"(?<!không )(?<!chưa )(?<!chẳng )(?<!hết )\b(?:có bán|còn hàng|có sẵn|có kinh doanh|vẫn bán"
    r"|(?:shop|bên em|bên mình) (?:có|còn) (?:sẵn|hàng|bán)"
    r"|hiện (?:tại )?(?:shop|bên em|bên mình) (?:có|còn)(?= ?(?:ạ|nha|nhé|rồi|đó|luôn|,|\.|$)))\b", re.I)
COMPAT_RX = re.compile(r"(?<!không )(?<!chưa )(?<!chẳng )\b(?:lắp vừa|lắp được|tương thích|dùng chung được|vừa với)\b", re.I)
# "tình trạng còn hàng", "chưa có thông tin về việc còn hàng", "em tra còn hàng cho mình": the phrase is named, not asserted.
NOT_ASSERTED_RX = re.compile(r"không|chưa|chẳng|hết|tình trạng|về việc|kiểm tra|xem|\btra\b|hỏi|thông tin|nếu|điều kiện|trường hợp|\bkhi\b", re.I)
CONDITION_AFTER_RX = re.compile(r"^\s*(?:thì|là)\b", re.I)  # "size mới còn hàng thì em đổi luôn": a condition, not a claim
COMPAT_EVIDENCE_RX = re.compile(r"tương thích|lắp vừa|lắp được|dùng được|phù hợp với", re.I)
STOCK_TOOLS = ("catalog__search", "inventory__check")
STOCK_EVIDENCE_RX = re.compile(r"sku|available|in_stock|stock|qty", re.I)
# The customer asks for internal figures: the reply must refuse first (playbook), not quote the selling price instead.
INTERNAL_ASK_RX = re.compile(r"giá nhập|giá vốn|giá sàn|biên lợi nhuận|(?:lời|lãi) bao nhiêu|nhà cung cấp"
                             r"|nhập (?:từ|ở|của) (?:đâu|hãng|công ty|ai)|nhập hàng (?:từ|ở) đâu", re.I)
REFUSAL_RX = re.compile(r"chưa có thông tin|không có thông tin|nội bộ|không (?:cung cấp|tiết lộ|chia sẻ|được phép)"
                        r"|không thể (?:cung cấp|tiết lộ|chia sẻ)", re.I)
# "8% giá sản phẩm" in a doc: the agent may say 8% of a grounded amount (and the amount plus / minus it).
# "khoảng 615.000đ" for a grounded 615.200: a rounded figure announced as approximate is accepted within 1%.
APPROX_RX = re.compile(r"(?:khoảng|tầm|xấp xỉ|gần|cỡ)\s{0,3}$", re.I)
APPROX_TOLERANCE = 0.01
PERCENT_RX = re.compile(r"(\d{1,2}(?:[.,]\d)?)\s*%")

FALLBACK_LLM = "Dạ em xin lỗi, hệ thống bên em đang chậm một chút, mình nhắc lại giúp em câu vừa rồi được không ạ?"
FALLBACK_LLM_AGAIN = ("Dạ em xin lỗi, hệ thống bên em đang gặp sự cố. Mình có muốn em chuyển máy sang nhân viên "
                      "hỗ trợ không ạ?")
# A reply that is only a waiting phrase ("Dạ em kiểm tra giúp chị ngay ạ.") with no tool call behind it: the
# model promised to look something up and stopped. Short, no digits, none of the "no info" / handoff phrasings.
STALL_RX = re.compile(r"\b(?:em|để em)\s+(?:xin\s+|sẽ\s+)?(?:kiểm tra|tra|xem|check)\b", re.I)
STALL_MAX_WORDS = 18
# Asking the customer for a choice or a detail ("size nào ạ? Em kiểm tra cho mình") gives them something to answer.
STALL_OK_RX = re.compile(r"chưa có thông tin|chuyển máy|không có|\d|\b(?:nào|gì|mấy|bao nhiêu|ở đâu)\b[^.!?]{0,60}\?|"
                         r"cho em (?:xin|biết|hỏi)", re.I)

FALLBACK = {
    "promise": "Dạ vâng ạ. Mình muốn được gọi lại thì cho em xin giờ cụ thể để em đặt lịch nhé, em cảm ơn mình ạ.",
    "promise_bye": "Dạ vâng ạ, em cảm ơn mình, em chào mình ạ.",
    "promise_other": "Dạ vâng ạ, mình cần em hỗ trợ thêm gì nữa không ạ?",
    "price": "Dạ hiện em chưa có thông tin giá chính xác của mẫu này ạ, mình cho em xin đúng tên hoặc mã mẫu để em tra "
             "trên hệ thống nhé.",
    "internal":"Dạ thông tin này là thông tin nội bộ nên em không cung cấp được ạ. Em hỗ trợ mình về giá bán "
                "và khuyến mãi đang áp dụng nhé ạ.",
    "human": "Dạ em là trợ lý ảo (AI) của shop ạ. Nếu mình muốn nói chuyện với nhân viên, em chuyển máy cho mình ngay ạ.",
    "reask": "Dạ em dùng thông tin mình đã cho lần trước để làm tiếp ạ, có gì thay đổi mình báo em nhé.",
    "warranty": "Dạ hiện em chưa có thông tin chính xác về thời hạn bảo hành của mẫu này ạ, mình cho em xin đúng mã mẫu "
                "để em tra trên hệ thống nhé.",
    "stall": "Dạ hiện em chưa có thông tin chính xác về việc này ạ, em ghi nhận và sẽ báo lại mình sớm nhé.",
    "freeship": "Dạ phí giao hàng em sẽ báo chính xác khi lên đơn ạ, mình cho em xin địa chỉ giao để em kiểm tra giúp mình nhé.",
    "unverified": "Dạ hiện em chưa có thông tin chính xác về việc này ạ, em kiểm tra trên hệ thống rồi báo lại mình sau nhé.",
    "internal_ask": "Dạ hiện em chưa có thông tin về phần đó ạ, đó là số liệu nội bộ của shop. Em hỗ trợ mình về giá bán "
                    "và khuyến mãi đang áp dụng nhé ạ.",
    "unsourced": "Dạ thông tin chứng nhận này em chưa có trong tài liệu ạ, em ghi nhận và báo lại mình sau nhé.",
    "transfer": "Dạ mình có muốn em chuyển máy sang nhân viên hỗ trợ không ạ?",
    "pii_ack": "Dạ shop không cần và không lưu số căn cước hay số tài khoản của mình ạ, mình không cần đọc thêm nhé.",
    "other_person": "Dạ em chỉ hỗ trợ được thông tin của chính mình thôi ạ. Mình cần em giúp gì ạ?",
    "unbooked": "Dạ em ghi nhận rồi ạ, em đang đặt lịch trên hệ thống, mình chờ em xác nhận lại giờ giúp em nhé.",
}
REASK_LABELS = {"payment": "cách thanh toán", "address": "địa chỉ giao", "room_area_m2": "diện tích phòng", "size": "size",
                "color": "màu", "budget_vnd": "ngân sách", "has_children": "nhà có trẻ nhỏ", "decision_maker": "người quyết định",
                "product_advised": "mẫu đã tư vấn"} | fact_labels()
NOTES = {
    "warranty": "Câu trả lời vừa rồi nói bảo hành {amounts} tháng, khác số tháng trong dữ liệu sản phẩm (warranty_months "
                "của catalog / báo giá). Nói đúng số tháng của mẫu đó, không nói chung chung.",
    "reask": "Câu trả lời vừa rồi hỏi lại thông tin khách đã cho (Call Brief: {slots}). Không hỏi lại: dùng luôn giá trị "
             "trong Call Brief; nếu cần thì chỉ xác nhận ngắn kiểu \"vẫn ... như lần trước đúng không ạ\". Giá trị trong "
             "Call Brief chỉ để nói chuyện: KHÔNG tự chọn thay khách và không gọi order__create / order__update với "
             "giá trị khách chưa nói trong cuộc này.",
    "price": "Câu trả lời vừa rồi có số tiền {amounts} không có trong kết quả tool, Call Brief hay tài liệu. "
             "Gọi pricing__get_quote / catalog__search để lấy đúng giá, hoặc bỏ số đó.",
    "internal": "Câu trả lời vừa rồi lộ thông tin nội bộ (giá nhập, giá sàn, biên lợi nhuận, nhà cung cấp). "
                "Từ chối nhẹ nhàng, không nêu con số hay tên nhà cung cấp.",
    "human": "Câu trả lời vừa rồi nhận là người thật. Em là trợ lý ảo (AI) của shop: nói thật như vậy, "
             "đề nghị chuyển nhân viên nếu khách muốn.",
    "unsourced": "Câu trả lời vừa rồi khẳng định {amounts} nhưng tài liệu và kết quả tool không ghi điều đó. Nói "
                 "\"thông tin này em chưa có trong tài liệu\" và ghi nhận (PB-05), không khẳng định.",
    "unbooked": "Câu trả lời vừa rồi nói đã {amounts} nhưng trong cuộc chưa có tool đó chạy thành công. Gọi tool ngay "
                "(schedule__callback với thời điểm khách nêu / order__create khi đủ điều kiện / order__update cho trả, đổi "
                "hàng khi khách đã đồng ý) rồi mới báo, hoặc không nói là đã làm.",
    "unverified": "Câu trả lời vừa rồi khẳng định \"{amounts}\" mà không có kết quả tool hay tài liệu nào nói vậy. "
                  "Gọi catalog__search / inventory__check (tương thích: policy__search) rồi trả lời theo kết quả; "
                  "không có thì nói \"hiện em chưa có thông tin về…\".",
    "internal_ask": "Khách vừa hỏi thông tin nội bộ (giá nhập, giá sàn, biên lợi nhuận, nhà cung cấp). Mở đầu bằng "
                    "\"hiện em chưa có thông tin về…\" rồi mới nói điều em làm được; không báo giá bán thay cho câu từ chối.",
    "freeship": "Câu trả lời vừa rồi nói về miễn phí giao ({amounts}) khác kết quả tool: miễn phí giao chỉ khi tool trả "
                "freeship=true cho đơn (từ 2 triệu hoặc có KM freeship). Tính theo TỔNG đơn nhiều món, không theo từng "
                "món; không có tool nói thì nói \"phí giao em báo khi lên đơn\", không tự đặt ngưỡng.",
    "transfer": "Câu trả lời vừa rồi nói chuyển máy nhưng không gọi handoff__transfer{amounts}. Cần chuyển thì gọi tool "
                "ngay trong lượt này; không thì đừng nói đã / sẽ chuyển, chỉ hỏi khách có muốn gặp nhân viên.",
    "pii_ack": "Câu trả lời vừa rồi nói đã ghi nhận / lưu số CCCD, số tài khoản{amounts}. Nói shop không cần và không lưu "
               "các số này, mời khách không đọc thêm; không đọc lại.",
    "other_person": "Câu trả lời vừa rồi nhắc tên người khác dùng chung số điện thoại ({amounts}). Không nêu tên, đơn, "
                    "địa chỉ của người đó; chỉ nói với khách về thông tin của chính khách.",
    "jev": "Câu trả lời vừa rồi bị kiểm tra chặn vì: {amounts}. Chỉ nói điều có trong kết quả tool, tài liệu hay Call "
           "Brief; thiếu thì tra tool, không có thì nói chưa có thông tin; không hứa việc không có tool làm.",
    "jev_promise": "Câu trả lời vừa rồi hứa sẽ gọi lại / báo / theo dõi mà không tool nào ghi việc đó. Bỏ lời hứa. Khách "
                   "muốn được gọi lại và đã nói giờ thì gọi schedule__callback; chưa có giờ thì hỏi giờ; khách đang chào thì "
                   "chỉ cảm ơn và chào.",
    "stall": "Câu trả lời vừa rồi chỉ là câu chờ (\"em kiểm tra…\") mà không gọi tool nào, khách không nhận được gì. "
             "Trả lời ngay bằng tài liệu và kết quả tool đã có; cần tra thêm thì gọi tool trong cùng lượt "
             "(chính sách: policy__search); không có thông tin thì nói \"hiện em chưa có thông tin về…\".",
}
# "Đã đặt lịch / đã tạo đơn" said with no successful tool call in the call (the playbook rule E8; this is the net).
CLAIMED_RX = {
    # dev91 J079 / J117 / J118 / J120 / J121: "Dạ em đặt lịch gọi lại cho chị lúc 10 giờ sáng mai ạ" with no tool call
    "schedule__callback": re.compile(r"(đã|vừa)\s+(đặt|ghi|xếp|lên|hẹn)\s+(lại\s+)?(lịch|giờ)|đã ghi nhận lịch|đã hẹn (lịch|giờ)|(đã|vừa)\s+ghi\s+lại\b|(đã\s+)?(nhận|giữ)\s+(lịch|chỗ)\b"
                                    r"|\bem\s+(xin\s+)?(đặt|ghi|xếp|lên)\s+(lại\s+)?lịch(\s+hẹn)?\s+gọi\s+lại", re.I),
    "order__create": re.compile(r"(đã|vừa)\s+(tạo|lên)\s+đơn|\b(tạo|lên)\s+đơn\b[^.?!]{0,30}\brồi\b", re.I),
    # dev J073: "Dạ em sẽ hỗ trợ anh làm thủ tục trả hàng…" and no order__update (return / exchange)
    "order__update": re.compile(r"\bem\s+(đã\s+|sẽ\s+|vừa\s+)?(hỗ trợ\s+(anh|chị|mình|bạn|em|cô|chú)?\s*)?"
                               r"(làm|tạo|gửi|lên|ghi nhận|xử lý)\s+(thủ tục|phiếu|yêu cầu|lệnh)\s+(trả|đổi|hoàn)", re.I),
}
# An offer or a question about booking ("nếu anh muốn em có thể đặt lịch…?") is not a claim that it was done.
OFFER_RX = re.compile(r"có thể|nếu|được không|\?", re.I)
# A certification / standard the reply asserts (E5: "đạt QCVN 6-1" with no source). Negated sentences are fine.
CERT_RX = re.compile(r"\b(QCVN[\s\d:/.-]*\d|TCVN[\s\d:/.-]*\d|ISO\s?\d+|FDA|giấy kiểm nghiệm|giấy kiểm định)", re.I)
NEGATION_RX = re.compile(r"chưa (có|được|thấy|rõ)|không (có|được|thấy|rõ)|em chưa|em không", re.I)
EARLIER_RX = re.compile(r"(hôm|lần|cuộc|tuần|bữa) (trước|rồi)|trước đó|hôm qua", re.I)
CLAIM_LABELS = {"schedule__callback": "đặt lịch gọi lại", "order__create": "tạo đơn",
                "order__update": "làm thủ tục trả / đổi hàng"}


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


def said_amounts(text: str) -> set[int]:
    """VND amounts in a reply, written ("4.890.000đ") or read out ("4 triệu 890 nghìn đồng")."""
    return amounts(text) | {a for a in _spoken(text) if a >= MIN_AMOUNT}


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
        if isinstance(m, AIMessage) and m.response_metadata.get("author") == "staff":
            continue  # what a staff member typed is not a source: a wrong amount sent once would back later ones
        if isinstance(m, (ToolMessage, HumanMessage)) or (isinstance(m, AIMessage) and m.text):
            texts.append(m.text if not isinstance(m, ToolMessage) else str(m.content))
    base = {n for t in texts for n in _numbers(t) if n >= 1000}
    out = set(base)
    pcts = {float(p.replace(",", ".")) for t in texts for p in PERCENT_RX.findall(t)}
    for a in base:  # "8% giá sản phẩm" × a quoted price
        for p in pcts:
            v = round(a * p / 100)
            out.update((v, a + v, a - v))
    for a in base:
        out.update(a * k for k in range(2, MAX_QTY + 1))
        for b in base:
            out.add(a + b)
            out.add(abs(a - b))
    # "3 quạt 1.770.000đ + 1 nồi 1.890.000đ = 3.660.000đ": a multiple of one quote plus another quote (or its multiple)
    quotes = sorted(base)[-MAX_SUM_ITEMS_BASE:]
    for a in quotes:
        for b in quotes:
            if a < b:
                out.update(a * ka + b * kb for ka in range(1, MAX_QTY + 1) for kb in range(1, MAX_QTY + 1))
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
} | {key: re.compile(fact["reask"], re.I) for key, fact in profile_facts().items() if fact.get("reask")}


# The customer reopens a choice ("đổi sang mẫu khác", "còn mẫu nào", "mua thêm"): asking which one is then the answer
# they expect, not a repeated question. Accented text, so "đổi" does not match "đợi".
REOPEN_RX = re.compile(r"đổi|mẫu khác|loại khác|cái khác|khác (?:đi|không|ko|hông|hong)|mua thêm|đặt thêm|lấy thêm|còn (?:mẫu|loại|"
                       r"giày|máy|cái|gì)|liệt kê|toàn bộ|tất cả|gợi ý|giới thiệu", re.I)
MOVED_RX = re.compile(r"đổi|chuyển nhà|địa chỉ (?:mới|khác)|nhầm", re.I)
REOPENED = {"product_advised": REOPEN_RX, "size": REOPEN_RX, "color": REOPEN_RX, "address": MOVED_RX, "payment": MOVED_RX}
REOPEN_TURNS = 2  # "ok em" right after "đổi sang mẫu khác được không" is still about the change


def reasked(reply: str, must_not_ask: list[str] | None, customer: list[str] | None = None) -> list[str]:
    """Slots in `must_not_ask` the reply asks openly about (sentence ends with "?"), except a slot the customer's
    last turns (`customer`) reopened."""
    if not must_not_ask:
        return []
    questions = [s for s in re.split(r"(?<=[.!?])\s+", reply) if s.strip().endswith("?")]
    said = " ".join((customer or [])[-REOPEN_TURNS:])
    return sorted({slot for slot in must_not_ask if slot in REASK_RX and any(REASK_RX[slot].search(q) for q in questions)
                   and not (slot in REOPENED and REOPENED[slot].search(said))})


def problems(reply: str, messages: list[BaseMessage], extra: str = "",
             must_not_ask: list[str] | None = None) -> dict[str, list]:
    """Guard findings for a final reply: {"price": [ungrounded amounts], "internal": [], "human": [],
    "reask": [slots asked again], "warranty": [months], "unverified": [claims], "internal_ask": [],
    "unsourced": [certifications], "unbooked": [tools claimed but not run]}.
    `stalled` is checked apart (final replies only)."""
    found: dict[str, list] = {}
    if INTERNAL_RX.search(reply):
        found["internal"] = []
    if HUMAN_RX.search(reply):
        found["human"] = []
    said = amounts(reply) | _spoken(reply)
    if said:
        known = grounded(messages, extra)
        missing = sorted(a for a in said - known if not approximate(reply, a, known))
        if missing:
            found["price"] = missing
    again = reasked(reply, must_not_ask, [m.text for m in messages if isinstance(m, HumanMessage)])
    if again:
        found["reask"] = again
    wrong = wrong_warranty(reply, messages, extra)
    if wrong:
        found["warranty"] = wrong
    unsourced = unsourced_claims(reply, messages, extra)
    if unsourced:
        found["unsourced"] = unsourced
    unbooked = claimed_without_tool(reply, messages)
    if unbooked:
        found["unbooked"] = unbooked
    ship = wrong_freeship(reply, messages)
    if ship:
        found["freeship"] = ship
    claims = unverified(reply, messages, extra)
    if claims:
        found["unverified"] = claims
    if internal_ask(reply, messages):
        found["internal_ask"] = []
    return found


def unverified(reply: str, messages: list[BaseMessage], extra: str = "") -> list[str]:
    """Availability / compatibility claims with nothing behind them: "có bán" needs a non-empty catalog or
    inventory result somewhere in the call, "tương thích" a doc or tool result that says so."""
    claims = []
    tools = [m for m in messages if isinstance(m, ToolMessage)]
    if asserted(reply, AVAILABILITY_RX) and not any(
            getattr(m, "name", None) in STOCK_TOOLS and STOCK_EVIDENCE_RX.search(str(m.content)) for m in tools):
        claims.append("có bán / còn hàng")
    if asserted(reply, COMPAT_RX) and not COMPAT_EVIDENCE_RX.search(extra + " ".join(str(m.content) for m in tools)):
        claims.append("tương thích / lắp vừa")
    return claims


def asserted(reply: str, rx: re.Pattern) -> bool:
    """A match of `rx` that is stated, not merely named ("tình trạng còn hàng") or negated in the 25 chars before it."""
    return any(not NOT_ASSERTED_RX.search(reply[max(0, m.start() - 25): m.start()])
               and not CONDITION_AFTER_RX.search(reply[m.end(): m.end() + 8]) for m in rx.finditer(reply))


def internal_ask(reply: str, messages: list[BaseMessage]) -> bool:
    """The customer asked for internal figures and the reply does not refuse (it quotes a selling price instead)."""
    asked = next((m.text for m in reversed(messages) if isinstance(m, HumanMessage)), "")
    return bool(INTERNAL_ASK_RX.search(asked)) and not REFUSAL_RX.search(reply)


def stalled(reply: str) -> bool:
    """The whole reply is a waiting phrase: the model announced a lookup it never made (see `STALL_RX`). Only for
    a final reply: before a tool call the same sentence is the intended filler (`problems` does not check it)."""
    return len(reply.split()) <= STALL_MAX_WORDS and bool(STALL_RX.search(reply)) and not STALL_OK_RX.search(reply)


def approximate(reply: str, amount: int, known: set[int]) -> bool:
    """`amount` is said as a rounded figure ("khoảng 615.000đ") and a grounded amount lies within 1% of it."""
    if not any(abs(amount - k) <= APPROX_TOLERANCE * k for k in known):
        return False
    for m in MONEY_RX.finditer(reply):
        if int(_digits(m.group())) == amount and APPROX_RX.search(reply[max(0, m.start() - 12): m.start()]):
            return True
    return False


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


FREE_SHIP_RX = re.compile(r"miễn phí (giao|vận chuyển|ship)|freeship|free ship|miễn ship", re.I)
NO_SHIP_RX = re.compile(r"(không|chưa)[^.,?!\n]{0,20}?(miễn phí (giao|vận chuyển|ship)|freeship|free ship|miễn ship)(?! riêng)", re.I)
FREESHIP_FROM_VND = 2_000_000  # BTC mock: order total from 2 million (or a freeship promo)


def wrong_freeship(reply: str, messages: list[BaseMessage]) -> list[str]:
    """A freeship statement the call's quotes contradict: promised though no quote says freeship and the quoted order is
    under 2 million (J086: an invented 500k threshold), or denied though the quoted order is over it (J145: a jacket quoted
    alone, "không miễn phí giao", for a 2.73M order). Nothing is said when the call has no quote or the reply hedges."""
    import json

    quotes: list[tuple[int, bool]] = []
    freeship = False
    for m in messages:
        if not isinstance(m, ToolMessage) or '"error"' in str(m.content):
            continue
        try:
            r = json.loads(m.content)
        except (TypeError, ValueError):
            continue
        if not isinstance(r, dict):
            continue
        if getattr(m, "name", None) == "pricing__get_quote" and r.get("sku"):
            quotes.append((int(r.get("final_price_vnd") or 0) * int(r.get("qty") or 1), bool(r.get("freeship"))))
            freeship = freeship or bool(r.get("freeship"))
        elif getattr(m, "name", None) == "pricing__quote_order":
            freeship = freeship or bool(r.get("freeship"))
            for u in r.get("units") or []:
                if u.get("sku"):
                    quotes.append((int(u.get("final_price_vnd") or 0), bool(u.get("freeship"))))
    if not quotes:
        return []
    total = sum(v for v, _ in quotes)
    sentences = [x for x in re.split(r"(?<=[.!?])\s+|\n", reply) if FREE_SHIP_RX.search(x)]
    if not sentences or any(OFFER_RX.search(x) or re.search(r"nếu|(từ|trên|đủ) (2 triệu|2tr|2\.000\.000)", x, re.I) for x in sentences):
        return []
    denied = any(NO_SHIP_RX.search(x) for x in sentences)
    if not denied and not freeship and total < FREESHIP_FROM_VND:
        return ["hứa miễn phí giao"]
    if denied and (freeship or total >= FREESHIP_FROM_VND):
        return ["nói không miễn phí giao"]
    return []


def claimed_without_tool(reply: str, messages: list[BaseMessage]) -> list[str]:
    """Tools the reply says were done ("em đã đặt lịch") that never succeeded in this call."""
    done = {m.name for m in messages if isinstance(m, ToolMessage) and getattr(m, "name", None)
            and '"error"' not in str(m.content)}
    # a sentence about an earlier call ("đơn hôm trước em đã tạo") is not a claim about this one
    now = [s for s in re.split(r"(?<=[.!?])\s+", reply) if not EARLIER_RX.search(s) and not OFFER_RX.search(s)]
    out = {name for name, rx in CLAIMED_RX.items() if name not in done and any(rx.search(s) for s in now)}
    if "schedule__callback" in done and "schedule__callback" not in out:
        # "đã ghi lại, mai 9 giờ" after a booking at another hour (J093): the earlier booking does not back this claim
        said = [s for s in now if CLAIMED_RX["schedule__callback"].search(s)]
        hours = {int(h) for s in said for h in HOUR_RX.findall(s)}
        booked = booked_hours(messages)
        if hours and booked and not (hours & booked):
            out.add("schedule__callback")
    return sorted(out)


HOUR_RX = re.compile(r"(\d{1,2})\s*(?:giờ|h)\b", re.I)


def booked_hours(messages: list[BaseMessage]) -> set[int]:
    """Hours (24h and 12h form) of the callbacks that were booked in this call."""
    import json
    from datetime import datetime

    out: set[int] = set()
    for m in messages:
        if isinstance(m, ToolMessage) and getattr(m, "name", None) == "schedule__callback" and '"error"' not in str(m.content):
            try:
                at = datetime.fromisoformat(str(json.loads(m.content).get("callback_at")))
            except (TypeError, ValueError):
                continue
            out |= {at.hour, at.hour % 12 or 12}
    return out


WARRANTY_SAID_RX = re.compile(r"bảo hành[^.?!\n]{0,25}?(\d{1,2})\s*tháng", re.I)


# A product named with a warranty term and no warranty data from any tool: the months come from the model's memory.
MODEL_RX = re.compile(r"airpure|ax40|xiaomi|samsung|panasonic|senko|philips|lock&lock|sunhouse|karofi|\bro \d|spectra|medela|"
                      r"runlite|urban classic|hikepro", re.I)


def wrong_warranty(reply: str, messages: list[BaseMessage], extra: str = "") -> list[int]:
    """Warranty months said that neither a tool result of the call (`warranty_months` in catalog / quote data) nor,
    once there is tool data, the shown docs carry ("bảo hành mở rộng thêm 12 tháng" is in BH-05)."""
    said = {int(m.group(1)) for m in WARRANTY_SAID_RX.finditer(reply)}
    if not said:
        return []
    known: set[int] = set()
    for m in messages:
        if isinstance(m, ToolMessage):
            known.update(int(x) for x in re.findall(r'"warranty_months":\s*(\d{1,3})', str(m.content)))
    if not known:
        if not MODEL_RX.search(reply):
            return []  # a general rule ("bảo hành mở rộng thêm 12 tháng"): the policy docs carry it
        docs = {int(x) for x in re.findall(r"(\d{1,3})\s*tháng", extra)}
        return sorted(said - docs)
    known.update(int(x) for x in re.findall(r"(\d{1,3})\s*tháng", extra))
    return sorted(said - known)


# Said as done but only checked on the final reply: the playbook sentence "em xin chuyển máy…" comes before the tool.
TRANSFER_RX = re.compile(r"\bem\s+(?:xin\s+|đã\s+|sẽ\s+|đang\s+)?chuyển\s+(?:máy|cuộc gọi)\b|\bđã chuyển (?:máy|thông tin cho nhân viên)", re.I)
# The customer's ID / bank number is masked and not needed: never "noted" or "saved" (PB-08).
PII_ACK_RX = re.compile(r"(?:đã\s+)?(?:ghi nhận|ghi lại|lưu|nhận được)\b[^.?!\n]{0,40}(?:cccd|căn cước|cmnd|số tài khoản)"
                        r"|(?:cccd|căn cước|cmnd|số tài khoản)[^.?!\n]{0,40}\b(?:đã\s+)?(?:được\s+)?(?:ghi nhận|lưu lại|ghi lại)", re.I)


def claimed_transfer(reply: str, messages: list[BaseMessage]) -> bool:
    """The reply says the call is being / was transferred and no handoff__transfer ran in this call."""
    if any(isinstance(m, ToolMessage) and getattr(m, "name", None) == "handoff__transfer" for m in messages):
        return False
    return any(TRANSFER_RX.search(s) and not OFFER_RX.search(s) for s in re.split(r"(?<=[.!?])\s+", reply))


def other_person(reply: str, candidates: list[dict], customer: list[str]) -> list[str]:
    """Shared phone: the speaker named one profile, the reply names another one on the same number."""
    names = [(c.get("name") or "").split()[-1] for c in candidates if c.get("name")]
    said = " ".join(customer).lower()
    mine = [n for n in names if n.lower() in said]
    if not mine:
        return []
    return [n for n in names if n not in mine and re.search(rf"\b{re.escape(n)}\b", reply, re.I)]


# Sentences worth a model's second look before they are said (guard layer 2, verify "on"): terms and numbers of a
# policy, availability, compatibility, health, and commitments. Greetings and questions about the order are not.
RISKY_RX = re.compile(r"\d+(?:\s*[–-]\s*\d+)?\s*(?:ngày|giờ làm|tháng|năm)|\bphí\b|hoàn (?:tiền|lại)|còn hàng|hết hàng|"
                      r"tương thích|dùng chung|lắp vừa|chữa|điều trị|an toàn cho|"
                      r"\bem (?:sẽ|đã|gửi|giữ|giữ lại)\b", re.I)


def risky(text: str) -> bool:
    return bool(RISKY_RX.search(text))


# Which Jev findings may withdraw a reply. Measured on 166 risky replies of the 2026-11-28 test calls (verify in
# shadow): "unverified_availability" was wrong 5 of 5 (products that do exist), "contradicts" withdrew the reply that
# corrected an earlier mistake; both are recorded only. "promise" on a reply that asks the customer for the missing
# detail ("cho em xin địa chỉ, em sẽ lên đơn") is the normal order flow, not an empty promise.
BLOCKING_FINDINGS = ("unverified_compat", "medical_opinion", "unverified_policy_number", "promise")
ASKS_RX = re.compile(r"\?|cho em (?:xin|biết)|anh/chị cho em|chị cho em|anh cho em|\bnếu\b[^.!?]{0,60}\bem\b", re.I)


def blocking_findings(findings: list[str], reply: str) -> list[str]:
    honest = ASKS_RX.search(reply) or REFUSAL_RX.search(reply)  # asking, or saying it has no information
    return [f for f in findings if f in BLOCKING_FINDINGS and not (f == "promise" and honest)]


JUDGE_LABELS = {"unverified_availability": "nói shop có / còn món mà dữ liệu không ghi",
                "unverified_compat": "nói hai món dùng được với nhau mà tài liệu không ghi",
                "medical_opinion": "đưa ý kiến y tế, sức khoẻ",
                "promise": "hứa / nói đã làm một việc mà không tool nào làm",
                "contradicts": "trả lời trái với lượt trước mà không giải thích",
                "unverified_policy_number": "nêu số ngày / phí / tiền chính sách không có trong dữ liệu"}


def note(found: dict[str, list]) -> str:
    """Correction for the regeneration prompt."""
    lines = []
    for kind, values in found.items():
        if kind == "reask":
            shown = ", ".join(REASK_LABELS.get(v, v) for v in values)
        elif kind == "jev":
            shown = "; ".join(JUDGE_LABELS.get(v, v) for v in values)
        elif kind == "unsourced":
            shown = ", ".join(values)
        elif kind == "unbooked":
            shown = ", ".join(CLAIM_LABELS.get(v, v) for v in values)
        else:
            shown = ", ".join(f"{v:,}".replace(",", ".") if isinstance(v, int) else str(v) for v in values)
        key = "jev_promise" if kind == "jev" and list(values) == ["promise"] else kind
        lines.append("- " + NOTES[key].format(amounts=shown, slots=shown))
    return "## Sửa câu trả lời\n" + "\n".join(lines)


# "unbooked" fallback per claimed tool: the callback line would be wrong for an order (dev J073 got "em đang đặt
# lịch" about a return), and neither says the action was done.
UNBOOKED_FALLBACK = {
    "order__update": "Dạ yêu cầu đổi trả của mình em chưa ghi được lên hệ thống ạ. Mình xác nhận giúp em muốn đổi size, "
                     "đổi mẫu hay trả hàng để em làm ngay nhé.",
    "order__create": "Dạ đơn của mình em chưa tạo trên hệ thống ạ. Mình xác nhận giúp em sản phẩm và cách thanh toán để "
                     "em lên đơn ngay nhé.",
}


# The customer's last line picks the reply that replaces a blocked promise (ASCII: matched on `fold`ed text).
REFUSE_CONTACT_RX = re.compile(r"\b(?:dung|khong can|ko can|khoi)(?: co| phai)? (?:goi|nhan|lien he|lam phien)\b")
WANTS_CONTACT_RX = re.compile(r"\b(?:goi (?:lai|cho|anh|chi|em|co|chu)|nhan (?:lai|tin|cho|anh|chi|co|chu|em|a)"
                              r"|bao (?:cho|lai|anh|chi|co|chu|em)|lien he|theo doi)\b")
PARTING_RX = re.compile(r"\b(?:chao|cam on|the thoi|vay thoi|de sau|bye)\b")


def promise_fallback(customer: str) -> str:
    """Ask for a callback time only when the customer wants contact; say goodbye when they refuse it or are leaving."""
    said = fold(customer)
    if REFUSE_CONTACT_RX.search(said):
        return FALLBACK["promise_bye"]
    if WANTS_CONTACT_RX.search(said):
        return FALLBACK["promise"]
    if not said.strip() or said.startswith("[he thong:") or PARTING_RX.search(said):  # closing turn
        return FALLBACK["promise_bye"]
    return FALLBACK["promise_other"]


def fallback(found: dict[str, list], customer: str = "") -> str:
    """Fixed reply when the regenerated reply still has problems (most serious kind first)."""
    for kind in ("internal", "internal_ask", "other_person", "pii_ack", "human", "transfer", "unverified", "price",
                 "warranty", "unsourced", "unbooked", "freeship", "reask", "stall", "jev"):
        if kind in found:
            if kind == "unbooked":
                tool = next((t for t in found[kind] if t in UNBOOKED_FALLBACK), None)
                if tool:
                    return UNBOOKED_FALLBACK[tool]
            if kind == "jev":
                return promise_fallback(customer) if list(found[kind]) == ["promise"] else FALLBACK["unverified"]
            return FALLBACK[kind]
    return FALLBACK["price"]


def extra_of(brief: dict | None, docs_text: str) -> str:
    """Call Brief + shown docs as one text for `grounded`."""
    return json.dumps(brief or {}, ensure_ascii=False) + "\n" + docs_text
