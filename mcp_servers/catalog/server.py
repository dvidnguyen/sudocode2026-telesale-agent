"""`mcp-catalog`: the shop's business systems except orders — catalog, stock, pricing, CRM, callbacks, handoff.
Orders are `mcp-order` (`mcp_servers/order`). Wraps BTC's reference `mock_tools.py` without changing its logic.

Tool names follow `schemas/tools.schema.json` with `__` for `.` (MCP tool names avoid dots; the trace
writer maps them back). Parameters are BTC's, including `on` (call date) and `customer_phone`: this server
has no notion of a call, the harness fills those in. Internal `_...` fields never leave the server.
Business failures (out of stock, COD limit, bad input) come back as `{"error": ...}` in the result, not as
MCP errors, so the agent can read them. `reset_state` is an admin tool for eval runs, never bound to the LLM.

State (orders, promo use, callbacks, tickets) is shared with `mcp-order` through Postgres (`core/btc/state.py`) when
`HARNESS_POSTGRES_URI` is set; in-process builds share one BTC module instead (`btc_servers`).

Run: `python -m mcp_servers.catalog.server` (stdio).
"""

from __future__ import annotations

import logging

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from core.btc.state import BtcStore, runner
from core.btc.mock_tools import load_btc_tools, reset_state

logging.basicConfig(level=logging.WARNING)  # stdio: keep stderr quiet
READ = ToolAnnotations(readOnlyHint=True, idempotentHint=True)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False)
ADMIN = ToolAnnotations(title="admin", readOnlyHint=False, destructiveHint=True)


def build_server(btc=None, store: BtcStore | None = None) -> FastMCP:
    """FastMCP app over one BTC mock module (tests pass their own module to share state with a direct call or with an
    in-process `mcp-order`); `store` = the shared Postgres state (`None`: the module alone)."""
    btc = btc or load_btc_tools()
    mcp = FastMCP("mcp-catalog", instructions="Shop business systems: catalog, stock, pricing, CRM, callbacks, handoff.")
    run = runner(btc, store)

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

    @mcp.tool(name="schedule__callback", annotations=WRITE)
    def schedule_callback(customer_phone: str, callback_at: str, note: str | None = None,
                          requested_at: str | None = None) -> dict:
        """Đặt lịch gọi lại (ISO 'YYYY-MM-DDTHH:MM'); rơi vào ngày nghỉ / ngoài giờ thì bị dời (`moved_from`).
        `requested_at`: giờ khách yêu cầu khi harness đã đổi sang khung làm việc; lưu làm `moved_from` để /callbacks
        thấy lịch đã dời."""
        def call() -> dict:
            cb = btc.schedule_callback(customer_phone=customer_phone, callback_at=callback_at, note=note)
            if requested_at and not cb.get("moved_from"):
                cb["moved_from"] = requested_at  # mutated before BtcStore.around saves it
            return cb
        return run(call)

    @mcp.tool(name="handoff__transfer", annotations=WRITE)
    def handoff_transfer(brief: dict) -> dict:
        """Chuyển máy cho người thật kèm handoff brief (`schemas/handoff_brief.schema.json`)."""
        return run(btc.handoff_transfer, brief=brief)

    @mcp.tool(name="reset_state", annotations=ADMIN)
    def reset_state_tool() -> dict:
        """Admin: xoá đơn, lịch, ticket và KM 1 lần/khách đã dùng (đầu mỗi lần chạy eval; cả phía mcp-order)."""
        if store is not None:
            store.reset(btc)
        else:
            reset_state(btc)
        return {"ok": True}

    return mcp


def btc_servers(btc=None, store: BtcStore | None = None) -> dict[str, FastMCP]:
    """`{"catalog", "order"}` on one BTC module: the in-process pair (tests, `in_memory_client`)."""
    from mcp_servers.order.server import build_server as order_server

    btc = btc or load_btc_tools()
    return {"catalog": build_server(btc, store), "order": order_server(btc, store)}


mcp = build_server(store=BtcStore.from_env())

if __name__ == "__main__":
    mcp.run("stdio")
