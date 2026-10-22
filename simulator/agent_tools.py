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


class AgentToolRunner:
    """Gọi BTC mock_tools với `on` = call_date của session; không bao giờ trả field nội bộ cho A."""

    def __init__(self, tools: ModuleType, call_date: str):
        self._tools = tools
        self._call_date = call_date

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
