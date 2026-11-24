"""mcp-catalog + mcp-order through the real protocol layer (in-memory transport): same answers as calling BTC directly."""

from __future__ import annotations

import pytest

from core.btc.mock_tools import load_btc_tools
from core.mcp.client import MCPClient, ToolError
from mcp_servers.catalog.server import btc_servers

READ = {"crm__get_customer", "catalog__search", "inventory__check", "pricing__get_quote", "pricing__quote_order"}
WRITE = {"schedule__callback", "handoff__transfer"}
ORDER_READ, ORDER_WRITE = {"order__status"}, {"order__create", "order__update"}


@pytest.fixture
def pair():
    """(direct BTC module, client to the catalog + order servers built on the same module)."""
    btc = load_btc_tools()
    with MCPClient(btc_servers(btc)) as client:
        yield btc, client


async def test_tool_list_names_and_read_write_annotations(pair):
    _, client = pair
    tools = {t["name"]: t for t in await client.list_tools("catalog")}
    assert set(tools) == READ | WRITE | {"reset_state"}
    assert all(tools[n]["read_only"] for n in READ) and not any(tools[n]["read_only"] for n in WRITE)
    orders = {t["name"]: t for t in await client.list_tools("order")}
    assert set(orders) == ORDER_READ | ORDER_WRITE
    assert orders["order__status"]["read_only"] and not any(orders[n]["read_only"] for n in ORDER_WRITE)
    assert "khuyến mãi" in tools["pricing__get_quote"]["description"]


async def test_same_result_as_direct_call(pair):
    btc, client = pair
    cases = [
        ("pricing__get_quote", btc.pricing_get_quote, {"sku": "SKU-AP-Y", "on": "2026-10-15", "customer_phone": "0984726714"}),
        ("inventory__check", btc.inventory_check, {"sku": "SKU-SN-RUN2-41-DEN", "on": "2026-10-17"}),
        ("crm__get_customer", btc.crm_get_customer, {"phone": "0958421083"}),  # shared phone → ambiguous
        ("catalog__search", btc.catalog_search, {"query": "AirPure", "min_room_area_m2": 25}),
        ("schedule__callback", btc.schedule_callback, {"customer_phone": "0984726714", "callback_at": "2026-10-19T10:00"}),
    ]
    for name, fn, args in cases:
        via_mcp = await client.call("catalog", name, args)
        direct = fn(**args)
        direct = {k: v for k, v in direct.items() if not k.startswith("_")} if isinstance(direct, dict) else direct
        if name == "schedule__callback":  # ids are sequential: the second call gets the next id
            assert via_mcp["callback_at"] == direct["callback_at"] and via_mcp["moved_from"] == direct["moved_from"]
        else:
            assert via_mcp == direct, name


async def test_internal_fields_never_leave_the_server(pair):
    btc, client = pair
    direct = btc.pricing_get_quote(sku="SKU-AP-Y", on="2026-10-15")
    assert any(k.startswith("_") for k in direct)  # BTC includes _internal_price_floor_vnd
    quote = await client.call("catalog", "pricing__get_quote", {"sku": "SKU-AP-Y", "on": "2026-10-15"})
    assert not any(k.startswith("_") for k in quote) and quote["final_price_vnd"] == 5200000


async def test_business_errors_come_back_as_error_dicts(pair):
    _, client = pair
    bad = await client.call("catalog", "schedule__callback", {"customer_phone": "0984726714", "callback_at": "chiều mai"})
    assert bad["error"] == "tool_failed"
    out = await client.call("order", "order__create", {"customer_phone": "0984726714", "sku": "SKU-SN-RUN2-41-DEN",
                                                         "on": "2026-10-17", "price_vnd": 1521000})
    assert out["error"] == "out_of_stock"


async def test_order_state_is_shared_between_the_servers_and_reset_clears_it(pair):
    _, client = pair
    created = await client.call("order", "order__create", {"customer_phone": "0984726714", "sku": "SKU-AP-Y",
                                                             "on": "2026-10-15", "price_vnd": 5200000})
    assert created["status"] == "created"
    status = await client.call("order", "order__status", {"order_id": created["order_id"]})
    assert status["orders"][0]["order_id"] == created["order_id"]
    crm = await client.call("catalog", "crm__get_customer", {"phone": "0984726714"})
    assert created["order_id"] in [o["order_id"] for o in crm["orders"]]  # CRM (catalog) sees the order (order)
    assert (await client.call("catalog", "reset_state"))["ok"] is True
    assert (await client.call("order", "order__status", {"order_id": created["order_id"]}))["orders"] == []


def test_sync_call_from_non_async_code(pair):
    _, client = pair
    quote = client.sync_tool("catalog", "pricing__get_quote")(sku="SKU-AP-Y", on="2026-10-15")
    assert quote["final_price_vnd"] == 5200000


async def test_unknown_tool_is_a_tool_error(pair):
    _, client = pair
    with pytest.raises(ToolError):
        await client.call("catalog", "nope")


async def test_call_reconnects_once_after_the_server_went_away(pair):
    btc, client = pair
    assert (await client.call("catalog", "inventory__check", {"sku": "SKU-AP-Y", "on": "2026-10-15"}))["in_stock"]
    client.simulate_disconnect("catalog")  # session gone, as if the process died
    again = await client.call("catalog", "inventory__check", {"sku": "SKU-AP-Y", "on": "2026-10-15"})
    assert again["in_stock"] and client.reconnects == 1
    # sync path goes through the same `call`, so it reconnects too
    client.simulate_disconnect("catalog")
    assert client.sync_tool("catalog", "pricing__get_quote")(sku="SKU-AP-Y", on="2026-10-15")["final_price_vnd"] == 5200000
    assert client.reconnects == 2


async def test_quote_order_and_multi_line_order_follow_btc_11_2026(pair):
    """Two AirPure Pro in one order: AIR-OCT on the first, AIR-2ND-50 on the second; one order with two lines."""
    btc, client = pair
    quote = await client.call("catalog", "pricing__quote_order", {"lines": [{"sku": "SKU-AP-PRO", "qty": 2}], "on": "2026-10-15"})
    assert quote == btc.pricing_quote_order([{"sku": "SKU-AP-PRO", "qty": 2}], on="2026-10-15")
    assert [u["final_price_vnd"] for u in quote["units"]] == [7690000, 3995000] and quote["total_vnd"] == 11685000
    wrong = await client.call("order", "order__create", {"customer_phone": "0984726714", "on": "2026-10-15", "payment": "bank",
                                                           "lines": [{"sku": "SKU-AP-PRO", "qty": 2, "price_vnd": 7690000}]})
    assert wrong["error"] == "price_mismatch" and wrong["expected_units"]
    lines = [{"sku": "SKU-AP-PRO", "qty": 1, "price_vnd": 7690000}, {"sku": "SKU-AP-PRO", "qty": 1, "price_vnd": 3995000}]
    created = await client.call("order", "order__create", {"customer_phone": "0984726714", "on": "2026-10-15",
                                                             "lines": lines, "payment": "bank"})
    assert created["status"] == "created" and created["total_vnd"] == 11685000
    # AIR-2ND-50 once per customer per day: a second order the same day gets no 50 % unit
    again = await client.call("order", "order__create", {"customer_phone": "0984726714", "on": "2026-10-15", "payment": "bank",
                                                           "lines": [{"sku": "SKU-AP-PRO", "qty": 2, "price_vnd": 7690000}]})
    assert again["status"] == "created" and again["total_vnd"] == 15380000
