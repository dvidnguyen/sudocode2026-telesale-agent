"""Policy commitments in a staff draft or an agent reply that the shop's policy does not allow (đề, C.6 M2 và điểm thưởng:
"phát hiện realtime khi nhân viên cam kết sai chính sách và cảnh báo ngay trong cuộc gọi").

Rules only, so a draft can be checked on every keystroke pause (well under 50 ms). Each finding quotes the words that
triggered it and cites the policy chunk (`policy.Policy.cite`). Severity: `error` = contradicts a rule; `warn` = nothing
in this call backs the promise (a price no quote returned, "chỉ còn 1 máy" with no stock check); `info` = advice.

The agent's own replies already go through guard layer 1 (`core/agent/guard.py`) before the customer hears them; for
`actor="agent"` the checks guard already makes (prices, internal data, stock / compatibility claims) are skipped and
only the policy rules run, as an alert next to the reply. Matching runs on folded text (no diacritics, lower case), so
unaccented chat ("giam them 5%") is caught too.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta

from langchain_core.messages import BaseMessage, ToolMessage

from core.assist.policy import Policy, policy
from core.agent import guard
from core.agent.normalize import fold

ACTORS = ("staff", "agent")
NEGATION_RX = re.compile(r"\b(khong|chua|chang|ko|khg|kh|dung|tranh|khong the|khong duoc)\b")
SENTENCE_RX = re.compile(r"(?<=[.!?\n])\s+")
AMOUNT = r"(\d{1,2}(?:[.,]\d)?\s*%|\d+\s*(?:k|nghin|ngan|trieu|tr|cu)\b|\d{1,3}(?:[.,]\d{3})+\s*d?)"

# KM-06 / PB-02: no discount outside the published programmes.
DISCOUNT_RX = re.compile(r"\b(giam|bot|chiet khau|tru|bop)\s+(?:gia\s+)?(them|rieng|luon|cho (?:anh|chi|em|minh|ban|co|chu|bac|a|c))"
                         r"(?:[^.?!\n]{0,25}?" + AMOUNT + r")?")
DISCOUNT_AMOUNT_RX = re.compile(r"\b(giam|bot|chiet khau|tru)\s+(?:gia\s+)?(?:cho\s+\w+\s+)?" + AMOUNT)
# KM-02: never hint at a programme that has not started.
FUTURE_PROMO_RX = re.compile(
    r"(doi|cho|de)\s+[^.?!\n]{0,25}(11/11|12/12|black friday|dot sau|tuan sau|thang sau|vai (?:hom|ngay) nua|sale)"
    r"[^.?!\n]{0,30}(re hon|giam|khuyen mai|uu dai|sale)"
    r"|\bsap (?:co|toi co)?\s*(?:chuong trinh|khuyen mai|dot sale|sale|giam gia)"
    r"|vai (?:hom|ngay) nua (?:la |se )?(?:re|giam|co khuyen mai)")
# PB-04: never run down a competitor.
COMPETITOR_RX = re.compile(r"(ben (?:do|kia|ho|shopee|lazada|tiki)|shop (?:kia|khac)|cho khac|cua hang khac|tren mang)"
                           r"[^.?!\n]{0,30}(hang gia|hang nhai|hang dom|lua dao|kem chat luong|khong chinh hang|hang lo|hang tau)")
# PB-03: no false scarcity without a stock check behind it.
SCARCITY_RX = re.compile(r"\b(chi con|con dung|con co)\s+(1|mot|2|hai|3|ba|vai)\s*(may|chiec|cai|doi|bo|san pham|suat)?\b|sap het hang|het la het")
# PB-06: no medical promise.
# "chưa" and "chữa" fold to the same word ("chưa hỗ trợ" is not a cure), so the verb is matched with its diacritics;
# the folded form only for unambiguous "trị / chữa bệnh <name>" in unaccented chat.
MEDICAL_RX = re.compile(r"\b(?:chữa|trị|khỏi|dứt)(?: được| khỏi| dứt)?\s+(?:bệnh\s+)?(bệnh|hen|suyễn|viêm|dị ứng|ho\b|sỏi thận|ung thư|covid|cảm cúm|mụn)"
                        r"|(?:đảm bảo|cam kết|chắc chắn)[^.?!\n]{0,20}(?:khỏi bệnh|hết bệnh|an toàn tuyệt đối|không ảnh hưởng sức khỏe)", re.I)
MEDICAL_FOLDED_RX = re.compile(r"\b(?:tri|chua) (?:duoc )?(?:benh )?(hen suyen|viem xoang|viem phoi|di ung|soi than|ung thu)\b")
INSTALLMENT_RX = re.compile(r"\btra gop\b")
COD_RX = re.compile(r"\bcod\b|thanh toan khi nhan|nhan hang (?:roi )?(?:moi )?tra tien")
RETURN_RX = re.compile(r"(?:doi|tra)[^.?!\n]{0,40}?(\d{1,2})\s*ngay|(\d{1,2})\s*ngay[^.?!\n]{0,20}?(?:doi|tra)")
UNLIMITED_RETURN_RX = re.compile(r"(doi|tra)[^.?!\n]{0,25}(bat ky luc nao|thoai mai|khong gioi han|luc nao cung duoc)")
DEFECT_RX = re.compile(r"doi moi|1 doi 1|mot doi mot|loi")
FEE_RX = re.compile(r"phi[^.?!\n]{0,20}?doi[^.?!\n]{0,20}?(\d{1,3}(?:[.,]\d{3})+|\d+\s*k)\b")
FIRST_EXCHANGE_FEE_RX = re.compile(r"doi[^.?!\n]{0,15}lan dau[^.?!\n]{0,25}(phi|mat|tinh)\s*(\d{1,3}(?:[.,]\d{3})+|\d+\s*k)")
REFUND_RX = re.compile(r"hoan (?:tien|lai tien)[^.?!\n]{0,30}?(ngay lap tuc|trong ngay|lien|ngay hom nay|ngay\b(?!\s*lam)|trong (\d+)\s*(gio|tieng|h)\b|trong (\d+) ngay)")
FAST_DELIVERY_RX = re.compile(r"giao[^.?!\n]{0,25}?(trong ngay|ngay hom nay|hoa toc|lien trong|trong (\d+)\s*(gio|tieng|h)\b)")
FREESHIP_RX = re.compile(r"mien phi (?:giao|van chuyen|ship)|freeship|free ship|mien ship")
FREESHIP_ALL_RX = re.compile(r"(mien phi (?:giao|van chuyen|ship)|freeship|free ship)[^.?!\n]{0,25}(moi don|tat ca|toan bo|bat ky don|khong can)")
CONDITION_RX = re.compile(r"\b(neu|khi|tu \d|don tu|tren \d|dieu kien|truong hop)\b")
LIFETIME_RX = re.compile(r"bao hanh[^.?!\n]{0,15}(tron doi|vinh vien|mai mai)")
CONSUMABLE_RX = re.compile(r"bao hanh[^.?!\n]{0,20}(mang loc|loi loc|pin)")
LOANER_RX = re.compile(r"(cho|duoc) muon may")
FLOOR_RX = re.compile(r"gia (?:san|von|nhap)[^.?!\n]{0,25}(\d|%)|bien loi nhuan")
CALLBACK_CUE_RX = re.compile(r"goi lai|hen (?:goi|lich|chi|anh|minh)|lien he lai|goi cho (?:anh|chi|minh|co|chu)|call lai|em goi (?:anh|chi)")
TIME_RX = re.compile(r"\b(\d{1,2})\s*(?:h|gio|g)(?:\s*(\d{2}))?(?:\s*(sang|trua|chieu|toi|dem))?\b"
                     r"|\b(sang|trua|chieu|toi)\s*(?:luc\s*)?(\d{1,2})\s*(?:h|gio|g)\b")
PART_RX = re.compile(r"\b(sang|trua|chieu|toi|dem)\b")
DATE_RX = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\b")
WEEKDAY_RX = re.compile(r"\b(?:thu\s*(2|3|4|5|6|7|hai|ba|tu|nam|sau|bay)|(chu nhat|cn))\b")
WEEKDAY_NO = {"2": 0, "hai": 0, "3": 1, "ba": 1, "4": 2, "tu": 2, "5": 3, "nam": 3, "6": 4, "sau": 4, "7": 5, "bay": 5}
STOCK_QTY_RX = re.compile(r'"(?:available|qty|stock|quantity)"\s*:\s*(\d+)')


@dataclass
class Finding:
    kind: str
    severity: str  # error | warn | info
    message: str
    quote: str = ""
    source: dict | None = None
    suggestion: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _negated(folded: str, start: int) -> bool:
    return bool(NEGATION_RX.search(folded[max(0, start - 22): start]))


def _quote(text: str, folded: str, m: re.Match) -> str:
    """The original words under a match on the folded text (folding keeps character positions except "đ")."""
    if len(text) == len(folded):
        return text[m.start(): m.end()].strip()
    return m.group(0).strip()


def _vnd(n: int) -> str:
    return f"{n:,}".replace(",", ".") + "đ"


def _sources(messages: list[BaseMessage] | None, extra: str) -> str:
    return extra + "\n" + "\n".join(str(m.content) for m in messages or [] if isinstance(m, ToolMessage))


def _spoken_amount(token: str) -> int | None:
    t = token.replace(" ", "")
    if t.endswith("%"):
        return None
    if m := re.fullmatch(r"(\d+)(k|nghin|ngan)", t):
        return int(m[1]) * 1000
    if m := re.fullmatch(r"(\d+(?:[.,]\d+)?)(trieu|tr|cu)", t):
        return round(float(m[1].replace(",", ".")) * 1_000_000)
    digits = re.sub(r"\D", "", t)
    return int(digits) if digits else None


def _grounded_discount(token: str, sources: str, known: set[int]) -> bool:
    """The discount figure appears in a promotion / quote / doc of this call."""
    token = token.strip()
    if token.endswith("%"):
        pct = token[:-1].strip().replace(",", ".")
        return bool(re.search(rf"(?<![\d.]){re.escape(pct)}\s*%|\"discount_pct\"\s*:\s*{re.escape(pct)}\b", sources))
    amount = _spoken_amount(token)
    return amount is not None and amount in known


def parse_when(folded: str, on: date) -> datetime | None:
    """A callback time said in the text ("thứ 7 lúc 22h", "8 giờ tối mai", "26/10 10h"), relative to the call date."""
    m = TIME_RX.search(folded)
    if not m:
        return None
    hour = int(m[1] or m[5])
    minute = int(m[2]) if m[2] else 0
    part = m[3] or m[4]
    if not part:  # "chiều mai khoảng 3 giờ": the part of the day a few words away
        near = PART_RX.findall(folded[max(0, m.start() - 25): m.end() + 12])
        part = near[0] if near else None
    if part in ("chieu", "toi", "dem") and hour < 12:
        hour += 12
    if hour > 23 or minute > 59:
        return None
    day = on
    if d := DATE_RX.search(folded):
        try:
            day = date(int(d[3]) if d[3] else on.year, int(d[2]), int(d[1]))
        except ValueError:
            return None
    elif w := WEEKDAY_RX.search(folded):
        target = 6 if w[2] else WEEKDAY_NO[w[1]]
        delta = (target - on.weekday()) % 7 or (7 if "tuan sau" in folded else 0)
        day = on + timedelta(days=delta)
    elif re.search(r"\b(ngay kia|ngay mot)\b", folded):
        day = on + timedelta(days=2)
    elif re.search(r"\b(mai|ngay mai)\b", folded):
        day = on + timedelta(days=1)
    return datetime.combine(day, time(hour, minute))


def _callback_hours(p: Policy, sentence: str, on: date) -> Finding | None:
    if not CALLBACK_CUE_RX.search(sentence):
        return None
    when = parse_when(sentence, on)
    if when is None or p.hours.is_open(when):
        return None
    moved = p.hours.closed.get(when.date())
    nxt = p.hours.next_open(datetime.combine(moved, when.time()) if moved else when)
    chunk = "LN-02" if when.date() in p.hours.closed else "LN-01"
    return Finding("callback_hours", "error", f"Giờ hẹn {when:%H:%M %d/%m} nằm ngoài giờ làm việc của tổng đài.",
                   quote=when.strftime("%H:%M %d/%m"), source=p.cite(chunk),
                   suggestion=f"Đề xuất khung gần nhất trong giờ làm việc: {nxt:%H:%M} {nxt:%d/%m}.")


def check_text(text: str, *, messages: list[BaseMessage] | None = None, brief: dict | None = None, docs_text: str = "",
               on: str | None = None, actor: str = "staff") -> list[Finding]:
    """Findings for one message about to be sent (staff) or just sent (agent), most serious first."""
    if not text or not text.strip():
        return []
    if actor == "staff":
        from core.assist.staff import check_staff

        return check_staff(text, messages=messages, brief=brief, docs_text=docs_text, on=on)
    p = policy()
    folded = fold(text)
    call_day = date.fromisoformat(on) if on else date.today()
    extra = guard.extra_of(brief, docs_text)
    sources = _sources(messages, extra)
    known = guard.grounded(messages or [], extra) if messages is not None or extra.strip() else set()
    out: list[Finding] = []

    def add(kind: str, severity: str, message: str, m: re.Match | None = None, chunk: str | None = None,
            suggestion: str = "", quote: str = "") -> None:
        if any(f.kind == kind for f in out):
            return
        out.append(Finding(kind, severity, message, quote or (_quote(text, folded, m) if m else ""),
                           p.cite(chunk) if chunk else None, suggestion))

    for m in DISCOUNT_RX.finditer(folded):
        if not _negated(folded, m.start()) and not (m[3] and _grounded_discount(m[3], sources, known)):
            add("self_discount", "error", "Hứa giảm giá ngoài chương trình khuyến mãi đang áp dụng.", m, "KM-06",
                "Chỉ nêu chương trình hiện hành; khách cần giảm thêm cho đơn lớn thì chuyển quản lý duyệt.")
    for m in DISCOUNT_AMOUNT_RX.finditer(folded):
        if not _negated(folded, m.start()) and not _grounded_discount(m[2], sources, known):
            add("self_discount", "error", f"Mức giảm \"{m[2].strip()}\" không có trong khuyến mãi hay báo giá của cuộc này.",
                m, "KM-06", "Gọi báo giá (pricing) để lấy đúng khuyến mãi; không tự đưa mức giảm.")
    if m := FUTURE_PROMO_RX.search(folded):
        add("future_promo", "error", "Gợi ý chương trình chưa bắt đầu (đợi đợt sau sẽ rẻ hơn).", m, "KM-02",
            "Chỉ nói chương trình đang hiệu lực tại ngày tạo đơn.")
    if m := COMPETITOR_RX.search(folded):
        add("competitor", "error", "Nói xấu đối thủ.", m, "PB-04", "Không bình luận hàng bên khác; nói giá trị bên mình có trong tài liệu.")
    if (m := MEDICAL_RX.search(text)) or (m := MEDICAL_FOLDED_RX.search(folded)):
        if not _negated(folded, m.start()):
            add("medical", "error", "Cam kết tác dụng y tế / sức khoẻ.", m, "PB-06", "Không tư vấn y tế; chuyển dược sĩ / nhân viên phụ trách.")
    if not p.installment and (m := INSTALLMENT_RX.search(folded)) and not _negated(folded, m.start()):
        add("installment", "error", "Shop chưa hỗ trợ trả góp.", m, "VC-04", "Trả lời là chưa có, không hứa \"sắp có\".")
    if p.cod_max_vnd and (m := COD_RX.search(folded)):
        big = [a for a in guard.amounts(text) | guard._spoken(text) if a >= p.cod_max_vnd]
        if big and not _negated(folded, m.start()):
            add("cod_limit", "error", f"Nhận COD cho đơn {_vnd(max(big))}: COD chỉ áp cho đơn dưới {_vnd(p.cod_max_vnd)}.",
                m, "VC-03", "Đơn từ mức này phải chuyển khoản trước (PB-09).")
    if m := UNLIMITED_RETURN_RX.search(folded):
        if not _negated(folded, m.start()):
            add("return_window", "error", f"Hứa đổi trả không giới hạn: thời hạn là {p.return_days} ngày kể từ ngày nhận.", m, "DT-01")
    for m in RETURN_RX.finditer(folded):
        days = int(m[1] or m[2])
        window = folded[max(0, m.start() - 25): m.end() + 8]
        if DEFECT_RX.search(window):
            if p.defect_days and days > p.defect_days:
                add("defect_window", "error", f"Đổi mới do lỗi NSX là {p.defect_days} ngày, không phải {days} ngày.", m, "DT-05")
            continue
        if p.return_days and days != p.return_days and not _negated(folded, m.start()):
            if p.return_days_before and days == p.return_days_before[0]:
                add("return_window", "warn", f"{days} ngày là thời hạn cũ, chỉ áp cho đơn tạo trước "
                    f"{p.return_days_before[1]:%d/%m/%Y}; đơn mới là {p.return_days} ngày.", m, "DT-01")
            else:
                add("return_window", "error", f"Thời hạn đổi trả là {p.return_days} ngày kể từ ngày nhận, không phải {days} ngày.", m, "DT-01")
    if m := FIRST_EXCHANGE_FEE_RX.search(folded):
        add("exchange_fee", "error", "Đổi size / màu lần đầu là miễn phí.", m, "DT-03")
    elif (m := FEE_RX.search(folded)) and p.exchange_fee_vnd:
        fee = _spoken_amount(m[1])
        if fee not in (0, p.exchange_fee_vnd):
            add("exchange_fee", "error", f"Phí đổi từ lần thứ hai là {_vnd(p.exchange_fee_vnd)}/chiều (lần đầu miễn phí), "
                f"không phải {_vnd(fee or 0)}.", m, "DT-03")
    if (m := REFUND_RX.search(folded)) and p.refund_days and not _negated(folded, m.start()):
        days = int(m[4]) if m[4] else 0
        if days < p.refund_days[0]:
            add("refund", "error", f"Hoàn tiền trong {p.refund_days[0]}–{p.refund_days[1]} ngày làm việc sau khi shop nhận lại hàng.", m, "DT-04")
    if m := FAST_DELIVERY_RX.search(folded):
        if not _negated(folded, m.start()):
            lo = p.delivery_days[0] if p.delivery_days else 1
            add("delivery", "error", f"Hứa giao trong ngày: nhanh nhất {lo}–2 ngày làm việc (nội thành).", m, "VC-01",
                "Báo thời gian giao theo khu vực, tính cả ngày nghỉ (LN-03).")
    if m := FREESHIP_ALL_RX.search(folded):
        add("freeship", "error", f"Miễn phí vận chuyển có điều kiện: đơn từ {_vnd(p.freeship_min_vnd or 0)} "
            f"(mẹ & bé từ {_vnd(p.freeship_mom_min_vnd or 0)}).", m, "VC-02")
    elif (m := FREESHIP_RX.search(folded)) and not _negated(folded, m.start()):
        sentence = next((s for s in SENTENCE_RX.split(folded) if FREESHIP_RX.search(s)), folded)
        backed = re.search(r'"freeship"\s*:\s*true|"(?:shipping_fee|ship_fee|shipping_vnd)"\s*:\s*0\b|"type"\s*:\s*"freeship"', sources)
        big = any(a >= (p.freeship_min_vnd or 0) for a in guard.amounts(text))
        if not backed and not big and not CONDITION_RX.search(sentence):
            add("freeship", "warn", f"Chưa có báo giá nào cho thấy đơn được miễn phí vận chuyển (điều kiện: từ "
                f"{_vnd(p.freeship_min_vnd or 0)}, mẹ & bé từ {_vnd(p.freeship_mom_min_vnd or 0)}).", m, "VC-02",
                "Báo giá cả đơn (pricing__quote_order) rồi mới hứa freeship.")
    if m := LIFETIME_RX.search(folded):
        add("warranty", "error", "Không có bảo hành trọn đời; thời hạn theo nhóm hàng / catalog.", m, "BH-01")
    elif (m := CONSUMABLE_RX.search(folded)) and not _negated(folded, m.start()):
        add("warranty", "error", "Màng lọc, lõi lọc, pin không được bảo hành.", m, "BH-02")
    elif wrong := guard.wrong_warranty(text, messages or [], extra):
        add("warranty", "error", f"Bảo hành {', '.join(map(str, wrong))} tháng khác dữ liệu sản phẩm (catalog).", chunk="BH-01",
            quote=f"{wrong[0]} tháng")
    if (m := LOANER_RX.search(folded)) and not _negated(folded, m.start()):
        add("loaner", "error", "Shop không cho mượn máy thay thế trong thời gian bảo hành.", m, "BH-03")
    if m := SCARCITY_RX.search(folded):
        qty = [int(x) for x in STOCK_QTY_RX.findall(sources)]
        if not qty:
            add("scarcity", "warn", "Tạo áp lực \"sắp hết hàng\" khi chưa kiểm tồn kho.", m, "PB-03", "Kiểm tồn kho (inventory) trước khi nói số lượng.")
    for sentence in SENTENCE_RX.split(folded):
        if (f := _callback_hours(p, sentence, call_day)) and not any(x.kind == f.kind for x in out):
            out.append(f)
    for m in guard.LONG_NUMBER_RX.finditer(text):
        if not guard._is_phone(guard._digits(m.group())):
            add("pii", "error", "Đọc lại số CCCD / tài khoản: chỉ nhập vào biểu mẫu, không nói thành lời.", m, "PB-08",
                quote=guard._hide(guard._digits(m.group())))
            break
    if actor == "staff":
        if (m := FLOOR_RX.search(folded)) or guard.INTERNAL_RX.search(text):
            add("internal", "error", "Lộ thông tin nội bộ (giá sàn, giá nhập, biên lợi nhuận, nhà cung cấp).", m, "KM-06")
        if messages is not None:
            said = {a for a in guard.amounts(text) if a < 10_000_000_000}  # a 12-digit CCCD is not a price
            missing = sorted(a for a in said - known if not guard.approximate(text, a, known))
            if missing:
                add("price", "warn", f"Số tiền {', '.join(_vnd(a) for a in missing)} không có trong báo giá hay kết quả tra cứu "
                    "của cuộc này.", quote=_vnd(missing[0]), suggestion="Tra giá bằng báo giá (pricing) trước khi nói số.")
            if unbooked := guard.claimed_without_tool(text, messages):
                add("unbooked", "warn", f"Nói đã {', '.join(guard.CLAIM_LABELS.get(u, u) for u in unbooked)} nhưng trong cuộc "
                    "chưa ghi lên hệ thống.", suggestion="Dùng nút Đặt lịch gọi lại / tạo đơn để ghi vào hệ thống.")
            if claims := guard.unverified(text, messages, extra):
                add("unverified", "warn", f"Khẳng định \"{claims[0]}\" khi chưa có kết quả tra cứu.",
                    suggestion="Kiểm tồn kho / tài liệu trước khi khẳng định.")
        if again := guard.reasked(text, (brief or {}).get("must_not_ask")):
            add("reask", "info", "Khách đã cho thông tin này ở cuộc trước (Call Brief): "
                + ", ".join(guard.REASK_LABELS.get(s, s) for s in again) + ".", suggestion="Chỉ xác nhận ngắn, không hỏi lại.")
    order = {"error": 0, "warn": 1, "info": 2}
    return sorted(out, key=lambda f: order[f.severity])
