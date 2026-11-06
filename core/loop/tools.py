"""The 9 BTC mock tools (`eval/mock_tools.py`) wrapped as LangChain tools. BTC logic unchanged.
Plus `privacy__delete_data` (our own tool, QT-06): the deletion itself runs at `end_call` (consolidate).

- Tool names use `__` instead of `.` (`crm.get_customer` → `crm__get_customer`).
  Argument names follow `schemas/tools.schema.json`.
- `on` (call date) comes from graph state (`CallState.on`) via `ToolRuntime`; hidden from the LLM.
- BTC exceptions are returned as `{"error": "tool_failed", ...}` instead of raising.
- `_...` fields (e.g. `_internal_price_floor_vnd`) are stripped from results.
- `crm__get_customer` returns full data only for the customer identified in `state.customer` (status known,
  verified); otherwise names and honorifics only (unverified, shared phone, unknown).
- `order__status` returns full orders only for orders of that known, verified customer; other orders keep
  `order_id` + `status`.
- `order__create` only takes a SKU quoted in this call (`pricing__get_quote`, a variant of a quoted product
  counts) or in the Call Brief; otherwise `{"error": "sku_not_quoted"}`, so the agent cannot order a product
  the customer was never offered.
"""

from __future__ import annotations

import importlib.util
import json
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from langchain.tools import ToolRuntime
from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, Field

from config.env import optional_env
from core.loop.context import CallContext
from core.loop.state import CallState
from core.memory.consolidate import tool_calls

ROOT = Path(__file__).resolve().parents[2]


def btc_dir() -> Path:
    return ROOT / optional_env("SIM_DATA_ROOT", "BTC-Data-Vong1-TEAMS")


def load_btc_tools():
    """Load BTC's original `mock_tools.py` as a fresh module.

    Each load has its own in-memory state (`_ORDERS`, `_ONCE_USED`...), one per `build_tools()` call.
    """
    source = btc_dir() / "eval" / "mock_tools.py"
    spec = importlib.util.spec_from_file_location("btc_mock_tools", source)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load BTC mock tools: {source}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _strip_internal(value):
    if isinstance(value, dict):
        return {k: _strip_internal(v) for k, v in value.items() if not str(k).startswith("_")}
    if isinstance(value, list):
        return [_strip_internal(v) for v in value]
    return value


def _sku(value: str | None) -> str | None:
    return value.strip().upper() if isinstance(value, str) else value


def _offered(state: CallState) -> set[str]:
    """SKUs the customer was offered: quoted in this call or listed in the Call Brief."""
    quoted = {r["sku"] for _, name, _, r in tool_calls(state.get("messages", []))
              if name == "pricing__get_quote" and r.get("sku") and not r.get("error")}
    brief = state.get("brief") or {}
    return quoted | {p["sku"] for p in brief.get("products_advised", [])}


def _is_offered(sku: str | None, offered: set[str]) -> bool:
    return bool(sku) and any(sku == s or sku.startswith(f"{s}-") for s in offered)


def _full_access(customer: dict) -> bool:
    """Known and verified: tools may return that customer's orders and history."""
    return customer.get("status") == "known" and customer.get("verified", True)


class HandoffBrief(BaseModel):
    """BTC `schemas/handoff_brief.schema.json`. `generated_at` is set by the harness."""

    customer_phone: str = Field(description="SĐT khách, 10 số bắt đầu bằng 0")
    customer_name: str | None = None
    customer_id: str | None = Field(None, description="ID trong CRM nếu đã nhận diện")
    channel: Literal["hotline", "chat_fanpage", "zalo_oa", "web_chat", "other"] | None = None
    escalation_reason: Literal[
        "cau_hoi_y_te", "ngoai_pham_vi_tai_lieu", "khach_yeu_cau_gap_nguoi",
        "khieu_nai_nghiem_trong", "loi_he_thong", "khach_mat_kien_nhan", "khac",
    ]
    escalation_reason_detail: str | None = Field(None, description="Câu hỏi/nội dung cụ thể khiến phải chuyển")
    conversation_summary: str = Field(
        description="2–5 câu: khách cần gì, đã tư vấn gì, đang ở đâu trong quy trình",
        min_length=20, max_length=800,
    )
    product_advised: str | None = Field(description="SKU hoặc variant_sku đã tư vấn, null nếu chưa có")
    price_quoted_vnd: int | None = Field(description="Giá đã báo, null nếu chưa báo")
    promo_code: str | None = None
    facts_confirmed: dict = Field(default_factory=dict, description="Slot đã xác nhận, để người nhận không hỏi lại")
    open_questions: list[str] = Field(description="Câu khách hỏi mà agent chưa trả lời được")
    sentiment: Literal["binh_thuong", "hai_long", "kho_chiu", "gian"] | None = None
    next_action: str = Field(description="Người nhận nên làm gì ngay")


def build_tools(btc=None) -> list[BaseTool]:
    """`btc` = a loaded BTC mock module; share it with the identify node so both see the same CRM."""
    btc = btc or load_btc_tools()

    def on_of(runtime: ToolRuntime[CallContext, CallState]) -> str:
        return runtime.state.get("on") or btc.REF

    def run(name: str, **kwargs) -> dict:
        try:
            return btc.TOOLS[name](**kwargs)
        except Exception as exc:  # bad input inside a BTC function
            return {"error": "tool_failed", "detail": f"{type(exc).__name__}: {exc}"}

    def dump(result: dict) -> str:
        return json.dumps(_strip_internal(result), ensure_ascii=False)

    def call(name: str, **kwargs) -> str:
        return dump(run(name, **kwargs))

    @tool("crm__get_customer")
    def crm_get_customer(
        runtime: ToolRuntime[CallContext, CallState],
        phone: Annotated[str | None, "SĐT khách"] = None,
        zalo_id: Annotated[str | None, "Zalo ID"] = None,
        fb_id: Annotated[str | None, "Facebook ID"] = None,
    ) -> str:
        """Tra khách theo SĐT hoặc định danh kênh. Trả về customer + đơn và phiên cũ.
        `ambiguous=true` khi SĐT thuộc ≥2 hồ sơ: phải hỏi xác nhận danh tính."""
        result = run("crm.get_customer", phone=phone, zalo_id=zalo_id, fb_id=fb_id)
        current = runtime.state.get("customer") or {}
        forgotten = (runtime.state.get("brief") or {}).get("forgotten")  # QT-06: treated as a new customer
        if result.get("ambiguous"):
            names = [{"name": c["name"], "honorific": c["honorific"]} for c in result["candidates"]]
            result = {"found": True, "ambiguous": True, "candidates": names}
        elif result.get("found") and (forgotten or not (
            _full_access(current) and current.get("customer_id") == result["customer_id"]
        )):
            result = {"found": True, "ambiguous": False, "name": result["name"], "honorific": result["honorific"]}
        return dump(result)

    @tool("catalog__search")
    def catalog_search(
        query: Annotated[str | None, "Từ khóa có dấu, mọi từ phải có trong tên/hãng/danh mục/SKU"] = None,
        category: Annotated[str | None, "Tiền tố danh mục, vd 'gia-dung/may-loc-khong-khi'"] = None,
        sku: Annotated[str | None, "SKU hoặc variant_sku"] = None,
        max_price_vnd: Annotated[int | None, "Giá niêm yết tối đa"] = None,
        min_room_area_m2: Annotated[int | None, "Diện tích phòng tối thiểu (máy lọc)"] = None,
        include_discontinued: Annotated[bool, "Lấy cả SKU ngừng bán"] = False,
    ) -> str:
        """Tìm sản phẩm trong catalog. Giá ở đây là giá niêm yết, chưa có khuyến mãi."""
        return call(
            "catalog.search", query=query, category=category, sku=_sku(sku), max_price_vnd=max_price_vnd,
            min_room_area_m2=min_room_area_m2, include_discontinued=include_discontinued,
        )

    @tool("inventory__check")
    def inventory_check(sku: Annotated[str, "SKU hoặc variant_sku"], runtime: ToolRuntime[CallContext, CallState]) -> str:
        """Kiểm tra tồn kho tại ngày cuộc gọi. Hết hàng có thể kèm `restock_expected`;
        SKU ngừng bán kèm `successor_sku`."""
        return call("inventory.check", sku=_sku(sku), on=on_of(runtime))

    @tool("pricing__get_quote")
    def pricing_get_quote(
        sku: Annotated[str, "SKU hoặc variant_sku"],
        runtime: ToolRuntime[CallContext, CallState],
        qty: Annotated[int, "Số lượng"] = 1,
        customer_phone: Annotated[str | None, "SĐT khách (xét KM 1 lần/khách, thu cũ đổi mới)"] = None,
        address: Annotated[str | None, "Địa chỉ giao (xét KM theo vùng)"] = None,
        basket_skus: Annotated[list[str] | None, "Các SKU KHÁC trong cùng đơn, không gồm `sku`"] = None,
    ) -> str:
        """Giá cuối 1 đơn vị sau khuyến mãi còn hiệu lực tại ngày cuộc gọi (chọn KM có lợi nhất).
        Phải gọi tool này trước khi báo giá hoặc tạo đơn."""
        return call(
            "pricing.get_quote", sku=_sku(sku), on=on_of(runtime), qty=qty, customer_phone=customer_phone,
            address=address, basket_skus=[_sku(s) for s in basket_skus] if basket_skus else None,
        )

    @tool("order__create")
    def order_create(
        customer_phone: Annotated[str, "SĐT khách"],
        sku: Annotated[str, "SKU hoặc variant_sku"],
        runtime: ToolRuntime[CallContext, CallState],
        qty: Annotated[int, "Số lượng"] = 1,
        price_vnd: Annotated[int | None, "Giá 1 đơn vị SAU khuyến mãi, lấy từ pricing__get_quote"] = None,
        promo_code: Annotated[str | None, "Mã KM đã báo khách"] = None,
        payment: Annotated[Literal["COD", "bank", "momo", "zalopay"], "Cách thanh toán"] = "COD",
        address: Annotated[str | None, "Địa chỉ giao"] = None,
        basket_skus: Annotated[list[str] | None, "Các SKU KHÁC trong cùng đơn"] = None,
    ) -> str:
        """Tạo đơn. Lỗi có thể gặp: sku_not_quoted (chưa báo giá mẫu này), out_of_stock, price_mismatch
        (giá khác báo giá), cod_limit_exceeded (>10tr)."""
        if not _is_offered(_sku(sku), _offered(runtime.state)):
            return dump({"error": "sku_not_quoted", "detail": "Mẫu này chưa được báo giá cho khách. Hỏi khách chọn mẫu "
                         "nào, gọi pricing__get_quote cho đúng mẫu đó rồi mới tạo đơn."})
        return call(
            "order.create", customer_phone=customer_phone, sku=_sku(sku), qty=qty, price_vnd=price_vnd,
            promo_code=promo_code, payment=payment, address=address, on=on_of(runtime),
            basket_skus=[_sku(s) for s in basket_skus] if basket_skus else None,
        )

    @tool("order__status")
    def order_status(
        runtime: ToolRuntime[CallContext, CallState],
        order_id: Annotated[str | None, "Mã đơn"] = None,
        customer_phone: Annotated[str | None, "SĐT khách"] = None,
    ) -> str:
        """Tra đơn theo mã đơn hoặc SĐT (gồm đơn cũ trong CRM và đơn vừa tạo)."""
        result = run("order.status", order_id=order_id, customer_phone=customer_phone)
        current = runtime.state.get("customer") or {}
        mine = set()
        if _full_access(current) and current.get("phone"):
            mine = {o["order_id"] for o in run("order.status", customer_phone=current["phone"]).get("orders", [])}
        result["orders"] = [o if o.get("order_id") in mine else {"order_id": o.get("order_id"), "status": o.get("status")}
                            for o in result.get("orders", [])]
        return dump(result)

    @tool("order__update")
    def order_update(
        order_id: Annotated[str, "Mã đơn"],
        action: Annotated[Literal["exchange_size", "exchange_product", "return", "update_address"], "Việc cần làm"],
        runtime: ToolRuntime[CallContext, CallState],
        new_variant_sku: Annotated[str | None, "variant_sku mới, bắt buộc khi đổi size/sản phẩm"] = None,
        reason: Annotated[str | None, "Lý do"] = None,
    ) -> str:
        """Đổi size/sản phẩm hoặc trả hàng theo chính sách DT-03/DT-07. Trả phí, chênh lệch, tiền hoàn."""
        return call(
            "order.update", order_id=order_id, action=action, new_variant_sku=_sku(new_variant_sku),
            reason=reason, on=on_of(runtime),
        )

    @tool("schedule__callback")
    def schedule_callback(
        customer_phone: Annotated[str, "SĐT khách"],
        callback_at: Annotated[str, "Thời điểm ISO 'YYYY-MM-DDTHH:MM', đã quy đổi từ lời khách theo ngày cuộc gọi"],
        note: Annotated[str | None, "Ghi chú cho lần gọi lại"] = None,
    ) -> str:
        """Đặt lịch gọi lại. Nếu rơi vào ngày nghỉ/ngoài giờ, lịch bị dời (`moved_from`) và phải báo khách."""
        return call("schedule.callback", customer_phone=customer_phone, callback_at=callback_at, note=note)

    @tool("handoff__transfer")
    def handoff_transfer(brief: HandoffBrief) -> str:
        """Chuyển máy cho người thật kèm handoff brief. Chỉ dùng khi ngoài phạm vi (y tế, khiếu nại nặng,
        khách đòi gặp người...)."""
        payload = brief.model_dump()
        payload["generated_at"] = datetime.now().isoformat(timespec="seconds")
        return call("handoff.transfer", brief=payload)

    @tool("privacy__delete_data")
    def privacy_delete_data(reason: Annotated[str | None, "Lời khách, ngắn"] = None) -> str:
        """Ghi nhận yêu cầu xóa dữ liệu cá nhân (QT-06). Chỉ gọi sau khi đã hỏi xác nhận lại một câu và khách
        đồng ý. Hồ sơ và lịch sử tư vấn bị xóa khi kết thúc cuộc gọi; lịch sử đơn hàng vẫn giữ."""
        return dump({"ok": True, "delete_within_hours": 72, "kept": "lịch sử đơn hàng (SĐT ẩn danh)",
                     "after": "khách gọi lại được coi là khách mới"})

    return [
        crm_get_customer, catalog_search, inventory_check, pricing_get_quote, order_create,
        order_status, order_update, schedule_callback, handoff_transfer, privacy_delete_data,
    ]
