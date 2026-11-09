from __future__ import annotations

import inspect
from types import ModuleType

from simulator.types import ToolCall

# Tên tool + tham số giữ đúng schemas/tools.schema.json để transcript map được sang trace/scenario.
TOOL_SIGNATURES = {
    "crm.get_customer": "phone?, zalo_id?, fb_id?",
    "catalog.search": "query?, category?, sku?, max_price_vnd?, min_room_area_m2?",
    "inventory.check": "sku",
    # Theo docstring BTC mock_tools: basket_skus là các SKU KHÁC trong cùng đơn (xét AIR-2ND-50).
    "pricing.get_quote": "sku, qty?, customer_phone?, address?, basket_skus?(các SKU khác trong cùng đơn, không gồm sku đang báo giá)",
    "order.create": "customer_phone, sku, qty, price_vnd, promo_code?, payment(COD|bank|momo|zalopay), address?",
    "order.status": "order_id?, customer_phone?",
    "order.update": "order_id, action(exchange_size|exchange_product|return|update_address), new_variant_sku?, reason?",
    "schedule.callback": "customer_phone, callback_at(YYYY-MM-DDTHH:MM), note?",
    "handoff.transfer": "brief(HandoffBrief: customer_phone, customer_name, escalation_reason, conversation_summary, "
    "product_advised, price_quoted_vnd, open_questions[], next_action, generated_at)",
}

# Tool name -> what it is for and what it returns (from BTC eval/mock_tools.py), shown to the agent under its signature.
TOOL_DOCS = {
    "crm.get_customer": "Hồ sơ khách theo SĐT / Zalo / Facebook. Trả: found; ambiguous=true + candidates khi nhiều người "
                        "dùng chung số (phải hỏi lại là ai); name, honorific, orders (đơn cũ, trạng thái), sessions (lần gọi trước).",
    "catalog.search": "Tìm sản phẩm theo tên / loại / ngân sách / diện tích phòng. Trả items: sku, name, category, "
                      "list_price_vnd, attributes (thông số), variants (size, màu, price_delta_vnd). Dùng để chọn mẫu và "
                      "đọc thông số. list_price_vnd là giá niêm yết CHƯA tính khuyến mãi, không có tồn kho: muốn nói giá "
                      "một mẫu cho khách thì lấy final_price_vnd của pricing.get_quote mẫu đó.",
    "inventory.check": "Tồn kho một SKU (biến thể size / màu nếu có) đúng ngày gọi. Trả in_stock, qty; hết hàng thì "
                       "restock_expected (ngày dự kiến có hàng, nếu có); ngừng bán thì discontinued + successor_sku (mẫu thay thế).",
    "pricing.get_quote": "Giá khách phải trả cho 1 đơn vị đúng ngày gọi. Trả list_price_vnd (niêm yết), final_price_vnd "
                         "(giá cuối sau khuyến mãi — số để báo khách và đưa vào order.create), applied_promos (khuyến mãi "
                         "đang áp, giảm bao nhiêu, quà tặng), expired_promos (đã hết hạn), ineligible_promos (chưa đủ điều "
                         "kiện + lý do: min_qty, region, requires_owned_sku…), freeship. Giá trong catalog hay ở cuộc trước "
                         "có thể khác giá hôm nay.",
    "order.create": "Tạo đơn cho MỘT SKU. Tự kiểm tồn kho và giá: price_vnd khác final_price_vnd hôm nay thì lỗi "
                    "price_mismatch; COD trên 10.000.000đ thì lỗi cod_limit_exceeded; hết hàng thì out_of_stock. Thành "
                    "công trả order_id, total_vnd, estimated_delivery, needs_confirmation_call.",
    "order.status": "Các đơn của khách (theo order_id hoặc SĐT): sku, qty, price_vnd, status. Không phản ánh thay đổi "
                    "địa chỉ đã gửi qua order.update.",
    "order.update": "Đổi size / đổi sản phẩm / trả hàng / sửa địa chỉ một đơn đã có. Đổi hàng trả price_diff_vnd, "
                    "refund_vnd hoặc extra_payment_vnd, fee_vnd (lần đổi đầu miễn phí), status; địa chỉ mới ghi trong reason.",
    "schedule.callback": "Đặt lịch gọi lại. Trả callback_id, callback_at; moved_from khác null nghĩa là giờ khách chọn "
                         "rơi vào ngày nghỉ / ngoài giờ và đã bị dời (phải báo khách).",
    "handoff.transfer": "Chuyển cho nhân viên thật kèm brief đủ trường. Trả ticket_id; thiếu trường thì brief_invalid + missing.",
}


class AgentToolRunner:
    """Gọi BTC mock_tools với `on` = call_date của session; không bao giờ trả field nội bộ cho A."""

    def __init__(self, tools: ModuleType, call_date: str):
        self._tools = tools
        self._call_date = call_date

    @property
    def tools(self) -> ModuleType:
        """The mock tools module (BTC `eval/mock_tools.py`)."""
        return self._tools

    def call(self, name: str, args: object) -> ToolCall:
        clean_args = dict(args) if isinstance(args, dict) else {}
        func = self._tools.TOOLS.get(name)
        if func is None or name not in TOOL_SIGNATURES:
            return ToolCall(name=name, args=clean_args, result={"error": "unknown_tool"})

        params = inspect.signature(func).parameters
        call_args = {key: value for key, value in clean_args.items() if key in params and key != "on"}
        if "on" in params:
            call_args["on"] = self._call_date

        try:
            result = func(**call_args)
        except (TypeError, ValueError, KeyError) as exc:
            result = {"error": "bad_args", "detail": str(exc)}

        return ToolCall(name=name, args=call_args, result=_strip_internal(result))


def reset_tool_state(tools: ModuleType) -> None:
    """Reset trạng thái theo khách giữa các journey. Không xóa _ORDERS/_CALLBACKS/_TICKETS vì
    mock_tools đánh số ID theo độ dài các list này; xóa đi thì mọi journey đều ra OD600001."""
    tools._ONCE_USED.clear()


def _strip_internal(value: object) -> dict[str, object]:
    # pricing.get_quote trả _internal_price_floor_vnd (giá sàn nội bộ) — tuyệt đối không đưa vào prompt A.
    if not isinstance(value, dict):
        return {"result": value}
    return {key: item for key, item in value.items() if not str(key).startswith("_")}
