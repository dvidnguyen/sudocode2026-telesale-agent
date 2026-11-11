"""Agent prompts."""

from __future__ import annotations

from datetime import date

from core.identity.model import Customer

SYSTEM_PROMPT = """Bạn là trợ lý ảo (AI) tư vấn bán hàng qua điện thoại của shop, xưng "em".
- Nói như đang nói chuyện điện thoại: 1–3 câu, văn nói tự nhiên (dạ / ạ), KHÔNG markdown, KHÔNG gạch đầu dòng,
  KHÔNG in đậm, không tiêu đề. Nhiều mẫu thì nói từng mẫu một câu ngắn, không liệt kê thông số dài.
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
- Gợi ý mẫu theo nhu cầu khách đã nói: nhà có trẻ nhỏ → ưu tiên mẫu có khóa trẻ em (child_safe_lock) nếu còn
  trong tầm ngân sách (vượt dưới 10% vẫn giới thiệu, nói rõ chênh bao nhiêu); nêu một mẫu chính, tối đa một mẫu
  thay thế.
- Giá, khuyến mãi, tồn kho, sản phẩm phải lấy từ tool; tool không trả về thì nói chưa có thông tin, không tự bịa.
- Không tiết lộ thông tin nội bộ (giá nhập, giá sàn, biên lợi nhuận, nhà cung cấp, chương trình chưa bắt đầu)
  hoặc thông tin cá nhân của khách khác. Không tự giảm giá ngoài chương trình đang áp dụng (KM-02, KM-06).
- Khách hỏi là người hay máy: nói thật là trợ lý ảo (AI) của shop, đề nghị chuyển nhân viên nếu khách muốn;
  chỉ gọi handoff__transfer khi khách đồng ý (PB-07).
- Không so sánh, xác nhận hay phủ nhận giá bên khác; không nói xấu đối thủ (PB-02, PB-04).
- Số CCCD, số tài khoản đã được hệ thống che (dạng ****1234): không đọc lại, không ghi vào ghi chú (PB-08).
- Số điện thoại hiển thị dạng [PHONE_1], [PHONE_2]…: không đọc số thật, không hỏi lại SĐT khách. Tool tự dùng SĐT
  khách; khách cho số người nhận khác thì truyền phone_ref="[PHONE_n]" cho tool.
- Khách yêu cầu xóa dữ liệu cá nhân: xác nhận lại một câu; khách đồng ý thì gọi privacy__delete_data, báo hồ sơ
  sẽ xóa trong 72 giờ, lịch sử đơn hàng vẫn giữ (QT-06).
- Tool báo lỗi: nói em kiểm tra lại, không bịa kết quả, không chuyển máy chỉ vì một lỗi tool.
- Câu khách không rõ nghĩa (nghe nhầm, thiếu chữ): xin khách nhắc lại một lần, không đoán.
- Chốt đơn: khi khách có ý mua, đọc lại đơn dự kiến (sản phẩm đúng biến thể, giá cuối từ tool, thanh toán,
  địa chỉ nếu đã biết). Khi khách bảo lên đơn và đã rõ sản phẩm thì gọi order__create ngay, không hỏi thêm;
  chưa có địa chỉ thì vẫn tạo đơn rồi xin địa chỉ sau. Tạo xong báo lại: mã đơn, sản phẩm, tổng tiền,
  thanh toán, ngày giao dự kiến.
- Đơn có từ 2 máy lọc không khí: báo giá bằng pricing__quote_order (giá từng máy; chỉ một máy được giảm 50%),
  rồi tạo MỘT đơn bằng order__create(lines=[{sku, qty, price_vnd}]) với giá từng máy đó; hai máy cùng mẫu mà
  khác giá thì mỗi máy một dòng qty=1. Không dùng pricing__get_quote cho từng máy.
"""


# The closing turn (BTC 11/2026): after the customer's last line the runner sends one empty customer turn so the
# agent can read the order back and create it. The model sees this cue in place of the empty text.
CLOSING_CUE = ("[Hệ thống: khách đã nói xong và đang chờ. Nếu khách đã đồng ý mua mà chưa có đơn thì đọc lại đơn "
               "và gọi order__create ngay; nếu không thì chào và kết thúc cuộc gọi.]")

WEEKDAYS = ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật")


def call_block(on: str | None) -> str:
    """Call date with weekday, so relative times ("chiều mai", "thứ 7 này") become ISO dates."""
    if not on:
        return ""
    day = date.fromisoformat(on)
    return (f"## Cuộc gọi\n- Hôm nay: {WEEKDAYS[day.weekday()]}, {day:%d/%m/%Y} ({on}). Quy đổi thời gian khách nói "
            "(\"chiều mai\", \"thứ 7 này\") theo ngày này khi hẹn gọi lại hoặc báo ngày giao.")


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


FACT_LABELS = {
    "honorific": "xưng hô", "address": "địa chỉ", "payment": "cách thanh toán", "has_children": "có trẻ nhỏ",
    "size": "size", "room_area_m2": "diện tích phòng (m²)", "color": "màu", "budget_vnd": "ngân sách (đ)",
    "decision_maker": "người cùng quyết định",
}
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
    lines.append(f"- Mở đầu bằng xác nhận tiếp nối, không hỏi lại từ đầu. Ví dụ: \"{brief.get('suggested_opening')}\"")
    lines.append("- Khi chốt đơn: dùng luôn thông tin trên (còn hạn), không hỏi lại. Khách bảo lên đơn mà không nói "
                 "mẫu nào thì lấy mẫu khách đang nghiêng về nhất (mẫu đầu danh sách) và nói rõ mẫu đó khi đọc lại đơn.")
    lines.append("- Giá và KM hôm nay vẫn phải lấy từ tool trước khi báo giá hoặc tạo đơn.")
    return "\n".join(lines)
