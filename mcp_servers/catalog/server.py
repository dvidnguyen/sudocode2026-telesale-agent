"""`mcp-catalog`: the shop's business systems as one MCP server — catalog, stock, pricing, CRM, orders,
callbacks, handoff. Wraps BTC's reference `mock_tools.py` without changing its logic.

Tool names follow `schemas/tools.schema.json` with `__` for `.` (MCP tool names avoid dots; the trace
writer maps them back). Parameters are BTC's, including `on` (call date) and `customer_phone`: this server
has no notion of a call, the harness fills those in. Internal `_...` fields never leave the server.
Business failures (out of stock, COD limit, bad input) come back as `{"error": ...}` in the result, not as
MCP errors, so the agent can read them. `reset_state` is an admin tool for eval runs, never bound to the LLM.

Run: `python -m mcp_servers.catalog.server` (stdio).
"""

from __future__ import annotations

import logging
from typing import Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from core.btc_tools import load_btc_tools, reset_state, strip_internal

logging.basicConfig(level=logging.WARNING)  # stdio: keep stderr quiet
READ = ToolAnnotations(readOnlyHint=True, idempotentHint=True)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False)
ADMIN = ToolAnnotations(title="admin", readOnlyHint=False, destructiveHint=True)


def build_server(btc=None) -> FastMCP:
    """FastMCP app over one BTC mock module (tests pass their own module to share state with a direct call)."""
    btc = btc or load_btc_tools()
    mcp = FastMCP("mcp-catalog", instructions="Shop business systems: catalog, stock, pricing, CRM, orders.")

    def run(fn, **kwargs) -> dict:
        try:
            return strip_internal(fn(**kwargs))
        except Exception as exc:  # bad input inside a BTC function: a business error, not a protocol error
            return {"error": "tool_failed", "detail": f"{type(exc).__name__}: {exc}"}

    @mcp.tool(name="crm__get_customer", annotations=READ)
    def crm_get_customer(phone: str | None = None, zalo_id: str | None = None, fb_id: str | None = None) -> dict:
        """Tra khách theo SĐT hoặc định danh kênh. `ambiguous=true` khi SĐT thuộc ≥2 hồ sơ."""
        return run(btc.crm_get_customer, phone=phone, zalo_id=zalo_id, fb_id=fb_id)

    @mcp.tool(name="catalog__search", annotations=READ)
    def catalog_search(
        query: str | None = None, category: str | None = None, sku: str | None = None,
        max_price_vnd: int | None = None, min_room_area_m2: int | None = None, include_discontinued: bool = False,
    ) -> dict:
        """Tìm sản phẩm trong catalog. Giá là giá niêm yết, chưa có khuyến mãi."""
        return run(btc.catalog_search, query=query, category=category, sku=sku, max_price_vnd=max_price_vnd,
                   min_room_area_m2=min_room_area_m2, include_discontinued=include_discontinued)

    @mcp.tool(name="inventory__check", annotations=READ)
    def inventory_check(sku: str, on: str) -> dict:
        """Tồn kho tại ngày `on`; hết hàng có thể kèm `restock_expected`, ngừng bán kèm `successor_sku`."""
        return run(btc.inventory_check, sku=sku, on=on)

    @mcp.tool(name="pricing__get_quote", annotations=READ)
    def pricing_get_quote(
        sku: str, on: str, qty: int = 1, customer_phone: str | None = None, address: str | None = None,
        basket_skus: list[str] | None = None,
    ) -> dict:
        """Giá cuối 1 đơn vị sau khuyến mãi còn hiệu lực tại ngày `on` (chọn KM có lợi nhất)."""
        return run(btc.pricing_get_quote, sku=sku, on=on, qty=qty, customer_phone=customer_phone, address=address,
                   basket_skus=basket_skus)

    @mcp.tool(name="pricing__quote_order", annotations=READ)
    def pricing_quote_order(
        lines: list[dict], on: str, customer_phone: str | None = None, address: str | None = None,
    ) -> dict:
        """Giá TỪNG MÁY của một đơn nhiều dòng (lines=[{sku, qty}]) tại ngày `on`: AIR-2ND-50 chỉ một máy mỗi đơn
        (máy rẻ nhất, bằng giá thì máy sau), mỗi máy tối đa một KM không cộng dồn, TRADE-IN-AP tối đa một máy
        (BTC 11/2026). Dùng cho đơn từ 2 máy lọc không khí trở lên."""
        return run(btc.pricing_quote_order, lines=lines, on=on, customer_phone=customer_phone, address=address)

    @mcp.tool(name="order__create", annotations=WRITE)
    def order_create(
        customer_phone: str, on: str, sku: str | None = None, qty: int = 1, price_vnd: int | None = None,
        promo_code: str | None = None, payment: Literal["COD", "bank", "momo", "zalopay"] = "COD",
        address: str | None = None, basket_skus: list[str] | None = None, lines: list[dict] | None = None,
    ) -> dict:
        """Tạo MỘT đơn: `sku + qty + price_vnd` (một sản phẩm) hoặc `lines=[{sku, qty, price_vnd}]` (nhiều dòng,
        giá một máy từ pricing__quote_order). Lỗi nghiệp vụ: out_of_stock, price_mismatch (kèm expected_units),
        cod_limit_exceeded."""
        return run(btc.order_create, customer_phone=customer_phone, sku=sku, qty=qty, price_vnd=price_vnd,
                   promo_code=promo_code, payment=payment, address=address, on=on, basket_skus=basket_skus,
                   lines=lines)

    @mcp.tool(name="order__status", annotations=READ)
    def order_status(order_id: str | None = None, customer_phone: str | None = None) -> dict:
        """Tra đơn theo mã đơn hoặc SĐT (đơn cũ trong CRM và đơn vừa tạo)."""
        return run(btc.order_status, order_id=order_id, customer_phone=customer_phone)

    @mcp.tool(name="order__update", annotations=WRITE)
    def order_update(
        order_id: str, action: Literal["exchange_size", "exchange_product", "return", "update_address"], on: str,
        new_variant_sku: str | None = None, reason: str | None = None,
    ) -> dict:
        """Đổi size / sản phẩm, trả hàng hoặc sửa địa chỉ theo chính sách đổi trả."""
        return run(btc.order_update, order_id=order_id, action=action, new_variant_sku=new_variant_sku,
                   reason=reason, on=on)

    @mcp.tool(name="schedule__callback", annotations=WRITE)
    def schedule_callback(customer_phone: str, callback_at: str, note: str | None = None) -> dict:
        """Đặt lịch gọi lại (ISO 'YYYY-MM-DDTHH:MM'); rơi vào ngày nghỉ thì bị dời (`moved_from`)."""
        return run(btc.schedule_callback, customer_phone=customer_phone, callback_at=callback_at, note=note)

    @mcp.tool(name="handoff__transfer", annotations=WRITE)
    def handoff_transfer(brief: dict) -> dict:
        """Chuyển máy cho người thật kèm handoff brief (`schemas/handoff_brief.schema.json`)."""
        return run(btc.handoff_transfer, brief=brief)

    @mcp.tool(name="reset_state", annotations=ADMIN)
    def reset_state_tool() -> dict:
        """Admin: xoá đơn, lịch, ticket và KM 1 lần/khách đã dùng (đầu mỗi lần chạy eval)."""
        reset_state(btc)
        return {"ok": True}

    return mcp


mcp = build_server()

if __name__ == "__main__":
    mcp.run("stdio")
