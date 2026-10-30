"""Bọc 9 tool mock của BTC (`eval/mock_tools.py`) thành LangChain tool. Logic giữ nguyên của BTC.

- Tên tool đổi `.` thành `__` (`crm.get_customer` → `crm__get_customer`) vì API tool calling
  chỉ nhận [a-zA-Z0-9_-]. Tên tham số giữ đúng `schemas/tools.schema.json` để khớp `args_match`.
- `on` (ngày của cuộc gọi) không cho LLM điền: lấy từ `LoopContext.on` qua `ToolRuntime`.
- Hàm BTC ném exception (vd `callback_at` không phải ISO) thì trả `{"error": ...}` cho LLM
  tự sửa, thay vì làm sập cả graph.
- Kết quả bỏ field `_...` (vd `_internal_price_floor_vnd`) để không lọt vào prompt.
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
from core.loop.context import LoopContext

ROOT = Path(__file__).resolve().parents[2]


def btc_dir() -> Path:
    return ROOT / optional_env("SIM_DATA_ROOT", "BTC-Data-Vong1-TEAMS")


def load_btc_tools():
    """Nạp module `mock_tools.py` gốc của BTC (không copy, không sửa).

    Mỗi lần nạp là một module mới, nên đơn/lịch gọi lại/KM đã dùng (`_ORDERS`, `_ONCE_USED`...)
    tách riêng theo lần `build_tools()`.
    """
    source = btc_dir() / "eval" / "mock_tools.py"
    spec = importlib.util.spec_from_file_location("btc_mock_tools", source)
    if spec is None or spec.loader is None:
        raise ImportError(f"Không nạp được BTC mock tools: {source}")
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


class HandoffBrief(BaseModel):
    """Theo `schemas/handoff_brief.schema.json` của BTC. `generated_at` do harness điền."""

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


def build_tools() -> list[BaseTool]:
    btc = load_btc_tools()

    def on_of(runtime: ToolRuntime[LoopContext]) -> str:
        context = runtime.context
        return getattr(context, "on", None) or btc.REF

    def call(name: str, **kwargs) -> str:
        try:
            result = btc.TOOLS[name](**kwargs)
        except Exception as exc:  # lỗi dữ liệu đầu vào trong hàm BTC
            result = {"error": "tool_failed", "detail": f"{type(exc).__name__}: {exc}"}
        return json.dumps(_strip_internal(result), ensure_ascii=False)

    @tool("crm__get_customer")
    def crm_get_customer(
        phone: Annotated[str | None, "SĐT khách"] = None,
        zalo_id: Annotated[str | None, "Zalo ID"] = None,
        fb_id: Annotated[str | None, "Facebook ID"] = None,
    ) -> str:
        """Tra khách theo SĐT hoặc định danh kênh. Trả về customer + đơn và phiên cũ.
        `ambiguous=true` khi SĐT thuộc ≥2 hồ sơ: phải hỏi xác nhận danh tính."""
        return call("crm.get_customer", phone=phone, zalo_id=zalo_id, fb_id=fb_id)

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
    def inventory_check(sku: Annotated[str, "SKU hoặc variant_sku"], runtime: ToolRuntime[LoopContext]) -> str:
        """Kiểm tra tồn kho tại ngày cuộc gọi. Hết hàng có thể kèm `restock_expected`;
        SKU ngừng bán kèm `successor_sku`."""
        return call("inventory.check", sku=_sku(sku), on=on_of(runtime))

    @tool("pricing__get_quote")
    def pricing_get_quote(
        sku: Annotated[str, "SKU hoặc variant_sku"],
        runtime: ToolRuntime[LoopContext],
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
        runtime: ToolRuntime[LoopContext],
        qty: Annotated[int, "Số lượng"] = 1,
        price_vnd: Annotated[int | None, "Giá 1 đơn vị SAU khuyến mãi, lấy từ pricing__get_quote"] = None,
        promo_code: Annotated[str | None, "Mã KM đã báo khách"] = None,
        payment: Annotated[Literal["COD", "bank", "momo", "zalopay"], "Cách thanh toán"] = "COD",
        address: Annotated[str | None, "Địa chỉ giao"] = None,
        basket_skus: Annotated[list[str] | None, "Các SKU KHÁC trong cùng đơn"] = None,
    ) -> str:
        """Tạo đơn. Lỗi có thể gặp: out_of_stock, price_mismatch (giá khác báo giá), cod_limit_exceeded (>10tr)."""
        return call(
            "order.create", customer_phone=customer_phone, sku=_sku(sku), qty=qty, price_vnd=price_vnd,
            promo_code=promo_code, payment=payment, address=address, on=on_of(runtime),
            basket_skus=[_sku(s) for s in basket_skus] if basket_skus else None,
        )

    @tool("order__status")
    def order_status(
        order_id: Annotated[str | None, "Mã đơn"] = None,
        customer_phone: Annotated[str | None, "SĐT khách"] = None,
    ) -> str:
        """Tra đơn theo mã đơn hoặc SĐT (gồm đơn cũ trong CRM và đơn vừa tạo)."""
        return call("order.status", order_id=order_id, customer_phone=customer_phone)

    @tool("order__update")
    def order_update(
        order_id: Annotated[str, "Mã đơn"],
        action: Annotated[Literal["exchange_size", "exchange_product", "return", "update_address"], "Việc cần làm"],
        runtime: ToolRuntime[LoopContext],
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

    return [
        crm_get_customer, catalog_search, inventory_check, pricing_get_quote, order_create,
        order_status, order_update, schedule_callback, handoff_transfer,
    ]
