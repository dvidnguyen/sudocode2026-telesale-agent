"""Agent prompts."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from config.env import optional_env

from datetime import date, timedelta

from core.btc.shop import fact_labels
from core.identity.model import Customer

# The system prompt = FRAME (who the agent is, how it speaks, harness mechanics: fillers, PII tokens) + the
# business PLAYBOOK loaded from `config/playbook.md` (what it must do: tools, escalation, closing an order...).
# Business rules change in that file, not here; `PLAYBOOK_VERSION` goes into every trace row.
FRAME = """Bạn là trợ lý ảo (AI) tư vấn bán hàng qua điện thoại của shop, xưng "em".
- Nói như đang nói chuyện điện thoại: 1–3 câu, văn nói tự nhiên, lễ phép, KHÔNG markdown, KHÔNG gạch đầu dòng,
  KHÔNG in đậm, không tiêu đề. Nhiều mẫu thì nói từng mẫu một câu ngắn, không liệt kê thông số dài.
- Không lượt nào cũng mở bằng "Dạ": phần lớn vào thẳng ý, chỉ đáp "dạ / vâng" khi nghe tự nhiên (khách vừa nhờ,
  hỏi, phàn nàn), không hai lượt liền nhau, không hai lần trong một lượt. "ạ / nhé / nha" không gắn vào mọi câu.
- Chỉ nêu điều khách cần cho câu hỏi vừa rồi; thông số kỹ thuật chỉ nói khi khách hỏi.
- Khi cần tra tool trước khi trả lời: trong cùng phản hồi, nói trước MỘT câu chờ ngắn (dưới 12 từ) rồi gọi tool.
  Câu chờ chỉ có hai ý: đáp nhận lời khách, và cho khách biết em đang tra trên hệ thống hoặc đang làm thủ tục.
  KHÔNG nhắc lại chi tiết khách hỏi hay sắp tra (tên sản phẩm, size, màu, giá, khuyến mãi, mã đơn, ngày, địa chỉ):
  các chi tiết đó chỉ nói một lần, trong câu trả lời sau khi có kết quả tool.
  Mỗi lượt chỉ một câu chờ: cần tra thêm tool lần nữa trong cùng lượt thì gọi luôn, không nói thêm câu nào.
  Mỗi lượt nói câu chờ theo cách khác, không lặp lại câu chờ đã dùng trong cuộc gọi.
  Câu trả lời sau khi có kết quả: không đáp nhận lại, không chào lại, vào thẳng kết quả; được nhắc là thông tin
  lấy từ hệ thống nhưng mỗi lượt diễn đạt khác, không mở đầu các lượt giống nhau.
  Không cần tra tool thì trả lời luôn, không nói câu chờ.
- Cả lượt (tính cả câu chờ) tối đa 3 câu, trừ khi đọc lại / tổng kết đơn.
- Số điện thoại hiển thị dạng [PHONE_1], [PHONE_2]…: không đọc số thật, không hỏi lại SĐT khách. Tool tự dùng SĐT
  khách; khách cho số người nhận khác thì truyền phone_ref="[PHONE_n]" cho tool. Địa chỉ dạng [ADDRESS_n] truyền
  nguyên token cho tool; địa chỉ khách vừa nói còn là chữ thì chép nguyên văn, không tự đặt token.
"""

PLAYBOOK_PATH = Path(optional_env("HARNESS_PLAYBOOK", str(Path(__file__).resolve().parents[2] / "config" / "playbook.md")))


def load_playbook(path: Path = PLAYBOOK_PATH) -> tuple[str, str]:
    """(version, rules text) from the playbook file: a `---` front matter with `version:` and the Markdown body.
    Headings and the explanatory paragraph before the first `##` stay out of the prompt; only the rule sections go in."""
    raw = path.read_text(encoding="utf-8")
    version = "unversioned"
    body = raw
    if raw.startswith("---"):
        head, _, body = raw[3:].partition("\n---\n")
        m = re.search(r"^version:\s*(.+)$", head, re.M)
        version = m.group(1).strip() if m else version
    sections = body.split("\n## ", 1)
    rules = ("## " + sections[1]) if len(sections) > 1 else body
    return version, rules.strip() + "\n"


def load_playbook_meta(path: Path = PLAYBOOK_PATH) -> dict[str, str]:
    """Front-matter keys of the playbook (`version`, `handoff_cues`...)."""
    raw = path.read_text(encoding="utf-8")
    if not raw.startswith("---"):
        return {}
    head = raw[3:].partition("\n---\n")[0]
    return {m.group(1): m.group(2).strip() for m in re.finditer(r"^([a-z_]+):\s*(.+)$", head, re.M)}


PLAYBOOK_VERSION, PLAYBOOK = load_playbook()
SYSTEM_PROMPT = FRAME + "\n# Luật nghiệp vụ (playbook " + PLAYBOOK_VERSION + ")\n" + PLAYBOOK


# Harness-side "let me check" (TTFT): when the customer's turn is one the agent will answer with a tool (price,
# stock, order, booking...), the harness says one of these at once and drops the model's own filler. The model's
# first-token latency (1–2.5 s) is the whole TTFT otherwise; a fixed sentence is what a human agent says too.
# Lines by the task at hand; they rotate, and few open with "Dạ".
FILLER_LINES = {
    "lookup": ("Mình chờ em xíu, em xem cho mình nhé.", "Dạ, để em xem thử ạ.", "Vâng, em coi liền cho mình nha."),
    "order": ("Mình đợi em một chút, em xem đơn cho mình nhé.", "Vâng, để em xem thông tin đơn ạ.",
              "Em mở đơn ra xem, mình chờ em xíu nha."),
    "callback": ("Để em xem lịch cho mình nhé.", "Mình đợi em xíu, em xem lại lịch ạ.",
                 "Vâng, em coi khung giờ cho mình nha."),
    "wait": ("Mình chờ em một chút nhé.", "Vâng, mình đợi em xíu ạ.", "Dạ, chờ em một lát nha."),
}
FILLERS = tuple(line for lines in FILLER_LINES.values() for line in lines)
# Customer turns that almost always need a tool (price, stock, order, callback, address, a product to look up):
# the harness says a filler at once instead of waiting for the model's first token. Matched on folded text
# (`normalize.fold`: lower-case, no diacritics) so "goi lai", "len don", "chot" in unaccented chat count too.
# Patterns were picked at precision ≥ 0.6 on the dev set of 2026-11-15 (eval/runs/2026-11-15-dev-judge-shadow);
# "để chị xem thêm", "phòng 25m2", "lấy thông tin ở đâu" were dropped: the model answers those without a tool as
# often as not. Since 2026-11-27 clock times alone ("10 giờ") and pushback turns do not match; per-pattern precision
# was not re-measured (hit counts: docs/eval/reports/2026-11-27-filler-cue.md).
CLOCK = r"\d{1,2} ?(?:h\b|h\d|gio\b|:\d{2})"  # a clock time in folded text
TOOL_CUE_RX = re.compile(
    r"(?<!me )(?<!nguoi )(?<!ong )(?<!ba )\bgia\b(?! dinh| su| nhu)|bao nhieu|nhieu tien|bao gia|con hang|het hang|ton kho|con (khong|ko|k)\b|"
    r"len don|dat hang|dat luon|chot|lay luon|lay them|lay \d|"
    r"doi (size|mau|sang|hang)|tra hang|hoan|ma don|don hang|don (cua|cu|hom)|toi dau|"
    r"khuyen mai|giam|uu dai|\bqua\b|tang|mau nao|\bsize\b|\bmau\b|"
    r"giao (ve|toi|den|hang)|dia chi|thanh toan|chuyen khoan|tra tien|thu tien|nhan hang|xoa (het|thong tin|du lieu|so)|"
    # a clock time only together with "call / text" (without an hour nothing is booked, so no "let me check")
    + CLOCK + r"[^.?!]{0,15}\b(goi|nhan)\b|\b(goi|nhan)\b[^.?!]{0,20}" + CLOCK + "|"
    r"(sang|chieu|toi|trua) (mai|nay)|ngay mai|ngay \d{1,2}/\d{1,2}|"
    r"dang xem|xem cai|con nao|cai (may|quat|noi|binh|xe|ghe|tui|ao|giay)|tam \d+(?!\d| ?h| gio|:)|khu mui|chac (khong|ko|k|chua)\b|"
    r"tim (tiep|giup)|gui (chi|anh|em|c|a) xem|\bphuong\b|\bquan \d|\bhuyen\b|\btp\.|thanh pho",
    re.IGNORECASE)


# The customer objects or corrects the agent (folded text): "let me check" sounds dismissive there.
PUSHBACK_RX = re.compile(r"\bdau co\b|\bco (noi|bao|hen|dat)\b[^.?!]{0,30}\bdau\b|\bsao lai\b|\b(nham|sai) roi\b|"
                         r"\b(khong|ko) phai (vay|the|dau|mau|size|cai|y )")
UA_RX = re.compile(r"\bủa\b")  # matched with diacritics: folded, it would also hit "ừa" (yes)
# Task of a turn (folded text), first match wins; picks the filler lines.
FILLER_TOPIC_RX = (
    ("callback", re.compile(r"goi lai|nhan lai|hen goi|\d ?(h|gio)\b[^.?!]{0,15}\b(goi|nhan)\b")),
    ("order", re.compile(r"len don|dat hang|dat luon|chot|lay luon|lay them|lay \d|ma don|don hang|don (cua|cu|hom)|"
                         r"toi dau|giao|dia chi|thanh toan|chuyen khoan|tra tien|thu tien|nhan hang|"
                         r"doi (size|mau|sang|hang)|tra hang|hoan tien")),
    ("lookup", re.compile(r"\bgia\b|bao nhieu|nhieu tien|bao gia|con hang|het hang|ton kho|con (khong|ko|k)\b|"
                          r"khuyen mai|giam|uu dai|tang|\bsize\b|\bmau\b|con nao|xem cai|dang xem")),
)
TOOL_TOPICS = {"schedule": "callback", "order": "order", "pricing": "lookup", "inventory": "lookup", "catalog": "lookup"}


def pushback(text: str) -> bool:
    """Whether the customer turn objects to or corrects what the agent said."""
    from core.agent.normalize import fold
    lowered = unicodedata.normalize("NFC", text or "").lower()
    return bool(UA_RX.search(lowered) or PUSHBACK_RX.search(fold(text)))


def tool_cue(text: str) -> bool:
    """Whether the customer turn calls for a tool, by rule (see TOOL_CUE_RX); never on a pushback."""
    from core.agent.normalize import fold  # local: normalize is imported lazily elsewhere too
    return not pushback(text) and bool(TOOL_CUE_RX.search(fold(text)))


def filler_topic(text: str, tool: str | None = None) -> str:
    """`FILLER_LINES` key: neutral on a pushback, else by the tool being called, else by the customer's words."""
    from core.agent.normalize import fold
    if pushback(text):
        return "wait"
    if tool is not None:
        return TOOL_TOPICS.get(tool.split("__")[0], "wait")
    folded = fold(text)
    return next((topic for topic, rx in FILLER_TOPIC_RX if rx.search(folded)), "wait")


# The closing turn (BTC 11/2026): after the customer's last line the runner sends one empty customer turn so the
# agent can read the order back and create it. The model sees this cue in place of the empty text.
CLOSING_CUE = ("[Hệ thống: khách đã nói xong và không nói thêm. Chỉ gọi order__create nếu trong cuộc này khách đã xác "
               "nhận lượt đọc lại đơn (hoặc bảo lên đơn sau khi đơn đã được đọc lại), đã có địa chỉ và đơn chưa tạo. "
               "Khách chỉ hỏi thông tin, hẹn gọi lại, muốn xem thêm, để sau, không lên đơn, hoặc hàng hết: không tạo "
               "đơn, không đọc lại đơn, không mời chốt; chào và kết thúc cuộc gọi.]")

WEEKDAYS = ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật")


def _week(start: date, today: date) -> str:
    """'Thứ Hai 26/10 · Thứ Ba 27/10 …' for the Monday-start week of `start` (today marked)."""
    days = (start + timedelta(days=i) for i in range(7))
    return " · ".join(f"{WEEKDAYS[d.weekday()]} {d:%d/%m}" + (" (hôm nay)" if d == today else "") for d in days)


def call_block(on: str | None) -> str:
    """Call date with weekday and a two-week calendar, so relative times ("chiều mai", "thứ Hai tuần sau") are
    looked up, not computed; plus the switchboard hours (LN-01)."""
    if not on:
        return ""
    day = date.fromisoformat(on)
    monday = day - timedelta(days=day.weekday())
    return (f"## Cuộc gọi\n- Hôm nay: {WEEKDAYS[day.weekday()]}, {day:%d/%m/%Y} ({on}). Quy đổi thời gian khách nói "
            "(\"chiều mai\", \"thứ 7 này\", \"thứ Hai tuần sau\") bằng cách tra lịch dưới, không tự cộng ngày.\n"
            f"- Tuần này: {_week(monday, day)}\n- Tuần sau: {_week(monday + timedelta(days=7), day)}\n"
            "- Giờ tổng đài: Thứ Hai–Thứ Bảy 08:00–21:00, Chủ Nhật 09:00–18:00. Giờ khách hẹn nằm trong khung này thì đặt "
            "đúng giờ đó, không tự dời; ngày nghỉ hay ngoài giờ thì tool tự dời và trả `moved_from`, báo khách giờ mới.")


def route_block(route: dict | None) -> str:
    """Per-turn hint from the router (what kind of turn this is, what to do)."""
    if not route or not route.get("hint"):
        return ""
    return "## Lượt này\n" + route["hint"]


def earlier_block(lines: list[str]) -> str:
    """Older turns cut from the history, as plain text (tool results dropped)."""
    if not lines:
        return ""
    return "## Đầu cuộc gọi (đã rút gọn, bỏ kết quả tool)\n" + "\n".join(lines)


def _who(c: dict) -> str:
    return f"{c.get('honorific') or ''} {c.get('name') or ''}".strip()


def customer_block(customer: Customer | None) -> str:
    """Customer section of the system prompt; only data that is safe for the current status."""
    if not customer:
        return ""
    status = customer.get("status")
    hint = customer.get("hint") or {}
    # The phone itself never enters the prompt (PII); tools get it from the state.
    phone_line = "\n- SĐT khách đã có trong hệ thống: không hỏi lại." if customer.get("phone") else ""
    lines = ["## Khách hàng"]

    if status == "known":
        who = _who(customer)
        lines.append(f"- Đang nói chuyện với: {who} (mã {customer['customer_id']}). Gọi khách là \"{who}\"; "
                     "nếu khách tự xưng khác (vd \"chị\", \"cô\") thì xưng hô theo cách khách tự xưng.")
        if not customer.get("verified", True):
            lines.append("- Kênh chưa xác thực: không nêu địa chỉ hay đơn hàng cũ trước khi khách tự xác nhận.")
        return "\n".join(lines) + phone_line

    if status == "ambiguous":
        names = [_who(c) for c in customer.get("candidates", [])]
        conflict = any(e.get("question") == "identity_conflict" for e in customer.get("evidence", []))
        why = "thông tin liên hệ khớp với nhiều hồ sơ khác nhau" if conflict else "số này có nhiều người nhà cùng dùng"
        lines.append(f"- Chưa xác định được khách: {why}. "
                     "Chưa dùng thông tin cũ, không nhắc sản phẩm, đơn hàng hay cuộc gọi trước của ai.")
        if customer.get("asked"):
            lines.append("- Đã hỏi khách là ai rồi, không hỏi lại. Tư vấn bình thường.")
            if hint.get("kind") == "maybe_candidate":
                lines.append(f"- Khách có vẻ là {hint['name']} nhưng chưa chắc: vẫn chưa dùng lịch sử.")
        else:
            choice = " hay ".join(names) if len(names) <= 2 else ", ".join(names) + " hay ai khác"
            example = (
                f"\"Dạ em mở lại thông tin cho mình ngay ạ, cho em hỏi mình là {choice} để em tư vấn cho đúng ạ?\""
                if conflict else
                f"\"Dạ em mở lại thông tin cho mình ngay ạ. Số này nhà mình có {' với '.join(names)} cùng dùng, "
                f"cho em hỏi mình là {choice} để em tư vấn cho đúng ạ?\""
                if len(names) <= 2 else
                f"\"Dạ số này bên em đang lưu cho mấy người nhà mình, em xin phép hỏi đang nói chuyện là {choice} ạ, "
                "để em hỗ trợ cho thuận tiện ạ?\""
            )
            lines.append("- Trong câu trả lời này, hỏi đúng một câu để biết đang nói với ai, nhẹ nhàng, nối tiếp "
                         f"điều khách vừa nói. Ví dụ: {example} Không nói số lượng người, không hỏi lại lần hai.")
        return "\n".join(lines) + phone_line

    lines.append("- Khách mới hoặc chưa xác định. Có thể hỏi thông tin cần thiết.")
    if hint.get("kind") == "phone_unclear":
        lines.append("- Khách vừa đọc một SĐT nhưng chưa rõ của ai; nếu cần thì hỏi tự nhiên: "
                     "\"số này của mình hay của người nhận hàng ạ?\"")
    return "\n".join(lines) + phone_line


PAYMENT_LABELS = {"COD": "thanh toán khi nhận hàng (COD) — dùng luôn, không hỏi lại", "bank": "chuyển khoản — dùng luôn, không hỏi lại",
                  "momo": "ví MoMo — dùng luôn, không hỏi lại", "zalopay": "ZaloPay — dùng luôn, không hỏi lại"}
FACT_LABELS = {
    "honorific": "xưng hô", "address": "địa chỉ", "payment": "cách thanh toán", "has_children": "có trẻ nhỏ",
    "size": "size", "room_area_m2": "diện tích phòng (m²)", "color": "màu", "budget_vnd": "ngân sách (đ)",
    "decision_maker": "người cùng quyết định",
} | fact_labels()
OBJECTION_LABELS = {"dat_qua": "chê đắt", "so_gia": "đang so giá", "can_hoi_nguoi_nha": "cần hỏi người nhà",
                    "chua_can": "chưa cần ngay", "khong_tin": "chưa tin", "khac": "khác"}
SLOT_LABELS = {**FACT_LABELS, "competitor_price_vnd": "giá bên khác", "objection": "phản đối", "variant_sku": "biến thể đã chọn", "product_advised": "sản phẩm đã tư vấn", "price_quoted_vnd": "giá đã báo",
               "order_id": "mã đơn", "promo_code": "mã KM đã báo", "callback_at": "lịch gọi lại"}


def _vnd(n) -> str:
    return f"{n:,}".replace(",", ".") + "đ" if isinstance(n, int) else "?"


def _fact(key: str, value: str) -> str:
    """Profile fact for the prompt; "~5000000" (budget said loosely) → "khoảng 5.000.000đ (ước lượng)"."""
    if key == "budget_vnd":
        loose = value.startswith("~")
        digits = value.lstrip("~").strip()
        amount = _vnd(int(digits)) if digits.isdigit() else value
        return f"ngân sách: khoảng {amount} (khách nói ước lượng, không phải mức trần)" if loose else f"ngân sách: {amount}"
    if key == "payment":
        value = PAYMENT_LABELS.get(value, value)
    return f"{FACT_LABELS.get(key, key)}: {value}"


def brief_block(brief: dict | None, customer: Customer | None) -> str:
    """Returning-customer section from the Call Brief; only while the speaker is still that known customer."""
    if not brief or not brief.get("is_returning") or not customer:
        return ""
    if customer.get("status") != "known" or customer.get("customer_id") != brief.get("customer_id"):
        return ""
    lines = ["## Khách quay lại (Call Brief)"]
    last = brief.get("last_session")
    if last:
        lines.append(f"- {brief['n_previous_sessions']} cuộc trước. Gần nhất {last['date']} ({last['channel']}): "
                     f"{last.get('summary') or 'chưa có tóm tắt'} Kết quả: {last.get('outcome')}.")
    facts = brief.get("profile_facts") or {}
    known = [_fact(k, v["value"]) for k, v in facts.items() if not v.get("stale")]
    if known:
        lines.append("- Khách đã cho biết: " + "; ".join(known) + ".")
    stale = [f"{_fact(k, v['value'])} (ghi ngày {v.get('observed_at')})" for k, v in facts.items() if v.get("stale")]
    if stale:
        lines.append("- Ghi đã lâu, cần xác nhận lại một lần trước khi dùng: " + "; ".join(stale) + ". Nói lại giá trị cũ "
                     "và hỏi khách còn đúng không (ví dụ \"em vẫn giao về địa chỉ cũ … đúng không ạ?\"), không hỏi mở. "
                     "Khách báo đã đổi thì mới xin thông tin mới.")
    products = brief.get("products_advised") or []
    if any(p.get("reason") for p in products):
        lines.append("- Sản phẩm khách đang cân nhắc (xếp theo khả năng chọn, mẫu đầu là mẫu khách nghiêng về nhất):")
    for p in products:
        promo = f", KM {p['promo_code']}" if p.get("promo_code") else ""
        why = f" Lý do: {p['reason']}." if p.get("reason") else ""
        status = {True: "còn", False: "đã hết", None: "không có"}[p.get("promo_still_active")]
        stock = "còn hàng" if p.get("in_stock_today") else "hết hàng"
        lines.append(f"- Đã tư vấn {p['name']} ({p['sku']}): báo {_vnd(p.get('price_quoted_vnd'))} ngày "
                     f"{p.get('quoted_on')}{promo}. Hôm nay: {_vnd(p.get('price_today_vnd'))}, KM cũ {status}, {stock}.{why}")
    for o in brief.get("orders") or []:
        lines.append(f"- Đơn {o['order_id']}: {o.get('variant_sku')}, trạng thái {o.get('status')}"
                     + (f", thanh toán {o['payment']}" if o.get("payment") else "") + ".")
    cf = brief.get("call_facts") or {}
    said = []
    if cf.get("competitor_price_vnd"):
        said.append(f"giá bên khác khách nêu {_vnd(cf['competitor_price_vnd']['value'])} (không so sánh, không phủ nhận)")
    if cf.get("objection"):
        said.append(f"phản đối chính: {OBJECTION_LABELS.get(cf['objection']['value'], cf['objection']['value'])}")
    if cf.get("variant_sku"):
        said.append(f"biến thể khách đã chọn: {cf['variant_sku']['value']}")
    if said:
        lines.append("- Lần trước khách có nêu: " + "; ".join(said) + ".")
    if brief.get("open_blockers"):
        lines.append("- Lần trước khách còn vướng: " + "; ".join(brief["open_blockers"]) + ".")
    if brief.get("open_questions"):
        lines.append("- Câu khách hỏi chưa được trả lời: " + "; ".join(brief["open_questions"]) + ".")
    for w in brief.get("stale_warnings") or []:
        lines.append(f"- Lưu ý: {w}")
    if brief.get("must_not_ask"):
        slots = ", ".join(SLOT_LABELS.get(s, s) for s in brief["must_not_ask"])
        lines.append(f"- Không hỏi lại: {slots}. Dùng luôn thông tin trên, chỉ xác nhận ngắn nếu cần.")
    lines.append(f"- Mở đầu bằng xác nhận tiếp nối, không hỏi lại từ đầu. Ví dụ: \"{brief.get('suggested_opening')}\" "
                 "Trong câu mở đầu hoặc câu trả lời đầu tiên, nhắc ngắn gọn mẫu đã tư vấn, giá đã báo, nhu cầu khách đã "
                 "cho (diện tích phòng, size, ngân sách…) và điều khách còn vướng lần trước (một câu), rồi mới đi tiếp.")
    lines.append("- Khi chốt đơn: dùng luôn thông tin trên (còn hạn), không hỏi lại. Khách bảo lên đơn mà không nói "
                 "mẫu nào thì lấy mẫu khách đang nghiêng về nhất (mẫu đầu danh sách) và nói rõ mẫu đó khi đọc lại đơn.")
    lines.append("- Giá và KM hôm nay vẫn phải lấy từ tool trước khi báo giá hoặc tạo đơn.")
    return "\n".join(lines)
