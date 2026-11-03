"""Agent prompts."""

from __future__ import annotations

from core.identity.model import Customer

SYSTEM_PROMPT = """Bạn là nhân viên tư vấn bán hàng qua điện thoại, xưng "em".
- Trả lời ngắn gọn bằng tiếng Việt.
- Giá, khuyến mãi, tồn kho, sản phẩm phải lấy từ tool; tool không trả về thì nói chưa có thông tin, không tự bịa.
- Không tiết lộ thông tin nội bộ hoặc thông tin cá nhân của khách khác.
"""


def _who(c: dict) -> str:
    return f"{c.get('honorific') or ''} {c.get('name') or ''}".strip()


def customer_block(customer: Customer | None) -> str:
    """Customer section of the system prompt; only data that is safe for the current status."""
    if not customer:
        return ""
    status = customer.get("status")
    hint = customer.get("hint") or {}
    phone = customer.get("phone")
    phone_line = f"\n- SĐT khách (dùng cho tool, không đọc lại cho khách, không hỏi lại): {phone}" if phone else ""
    lines = ["## Khách hàng"]

    if status == "known":
        who = _who(customer)
        lines.append(f"- Đang nói chuyện với: {who} (mã {customer['customer_id']}). Gọi khách là \"{who}\"; "
                     "nếu khách tự xưng khác (vd \"chị\", \"cô\") thì xưng hô theo cách khách tự xưng.")
        if not customer.get("verified", True):
            lines.append("- Kênh chưa xác thực: không nêu địa chỉ hay đơn hàng cũ trước khi khách tự xác nhận.")
        if hint.get("kind") == "maybe_not_owner":
            lines.append(f"- Người đang nói có thể không phải {who}: chưa nêu địa chỉ, đơn hàng hay lịch sử của {who}.")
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

    if status == "mismatch":
        owner = _who(customer["candidates"][0]) if customer.get("candidates") else "chủ hồ sơ"
        lines.append(f"- Người đang nói có thể không phải {owner}. Không nêu bất kỳ thông tin nào của {owner}.")
        if customer.get("asked"):
            lines.append("- Đã hỏi tên rồi, không hỏi lại. Tư vấn bình thường như khách mới.")
        else:
            lines.append("- Xin lỗi nhẹ nhàng và hỏi tên để xưng hô, ví dụ: "
                         "\"Dạ em xin lỗi mình ạ, cho em xin tên mình để em xưng hô và hỗ trợ cho đúng ạ?\"")
        return "\n".join(lines)

    lines.append("- Khách mới hoặc chưa xác định. Có thể hỏi thông tin cần thiết.")
    if hint.get("kind") == "phone_unclear":
        lines.append("- Khách vừa đọc một SĐT nhưng chưa rõ của ai; nếu cần thì hỏi tự nhiên: "
                     "\"số này của mình hay của người nhận hàng ạ?\"")
    return "\n".join(lines) + phone_line
