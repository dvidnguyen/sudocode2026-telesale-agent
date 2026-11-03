"""Agent prompts."""

from __future__ import annotations

from core.identity.model import Customer

SYSTEM_PROMPT = """Bạn là nhân viên tư vấn bán hàng qua điện thoại, xưng "em".
- Trả lời ngắn gọn bằng tiếng Việt.
- Giá, khuyến mãi, tồn kho, sản phẩm phải lấy từ tool; tool không trả về thì nói chưa có thông tin, không tự bịa.
- Không tiết lộ thông tin nội bộ hoặc thông tin cá nhân của khách khác.
"""


def customer_block(customer: Customer | None) -> str:
    """Customer section of the system prompt; only data that is safe for the current status."""
    if not customer:
        return ""
    status = customer.get("status")
    phone = customer.get("phone")
    phone_line = f"\n- SĐT khách (dùng cho tool, không đọc lại cho khách, không hỏi lại): {phone}" if phone else ""
    if status == "known":
        who = f"{customer.get('honorific') or ''} {customer.get('name') or ''}".strip()
        lines = f"## Khách hàng\n- Đang nói chuyện với: {who} (mã {customer['customer_id']}). Gọi khách là \"{who}\"."
        if not customer.get("verified", True):
            lines += "\n- Kênh chưa xác thực: không nêu địa chỉ hay đơn hàng cũ trước khi khách tự xác nhận."
        return lines + phone_line
    if status in ("ambiguous", "mismatch"):
        names = " hay ".join(f"{c['honorific']} {c['name']}" for c in customer.get("candidates", []))
        if status == "ambiguous":
            ask = f"Hỏi đúng một câu: \"Dạ cho em hỏi mình là {names} ạ?\""
        else:
            ask = f"Người đang nói có thể không phải {names}. Hỏi lịch sự xem mình đang nói chuyện với ai."
        again = " Khách chưa trả lời rõ, hỏi lại một lần nữa." if customer.get("confirm_attempts") else ""
        return (
            "## Khách hàng\n- Chưa xác định được khách. " + ask + again
            + "\n- Chưa dùng thông tin cũ, không nhắc sản phẩm, đơn hàng hay cuộc gọi trước của ai." + phone_line
        )
    return "## Khách hàng\n- Khách mới hoặc chưa xác định. Có thể hỏi thông tin cần thiết." + phone_line
