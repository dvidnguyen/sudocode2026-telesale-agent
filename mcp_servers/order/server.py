"""`mcp-order`: orders as an MCP server (đề C.3 M2) — create, status, update. Wraps BTC's `mock_tools.py` unchanged.

Tools: `order__create` (one product or several lines; price must match the quote; stock and COD limit checked),
`order__status` (by order id or phone: CRM orders and orders created here), `order__update` (exchange size / product,
return, address change, per the return policy). No delete: a cancel or return is an update.

Orders, once-per-customer promo use and tickets are shared with `mcp-catalog` (CRM shows new orders, pricing checks
promo use, handoff numbers its ticket after the exchange tickets) through Postgres (`core/btc/state.py`) when
`HARNESS_POSTGRES_URI` is set. The harness fills `on` and `customer_phone`; the LLM never sees a phone number.

Run: `python -m mcp_servers.order.server` (stdio).
"""

from __future__ import annotations

import logging
from typing import Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from core.btc.state import BtcStore, runner
from core.btc.mock_tools import load_btc_tools

logging.basicConfig(level=logging.WARNING)  # stdio: keep stderr quiet
READ = ToolAnnotations(readOnlyHint=True, idempotentHint=True)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False)


def build_server(btc=None, store: BtcStore | None = None) -> FastMCP:
    """FastMCP app over one BTC mock module; `store` = the state shared with `mcp-catalog` (`None`: the module alone)."""
    btc = btc or load_btc_tools()
    mcp = FastMCP("mcp-order", instructions="Shop orders: create, status, exchange / return / address change.")
    run = runner(btc, store)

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

    return mcp


mcp = build_server(store=BtcStore.from_env())

if __name__ == "__main__":
    if BtcStore.from_env() is None:
        logging.warning("mcp-order without HARNESS_POSTGRES_URI: orders are not shared with mcp-catalog")
    mcp.run("stdio")
