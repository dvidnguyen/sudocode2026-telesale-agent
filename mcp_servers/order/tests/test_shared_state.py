"""mcp-order and mcp-catalog on separate BTC modules (as two processes) sharing state through Postgres (`btc_state`)."""

from __future__ import annotations

import threading

import pytest

from core.btc.state import BtcStore, runner
from core.btc.mock_tools import load_btc_tools
from core.mcp.client import MCPClient
from core.memory.tests.conftest import schema_uri  # noqa: F401
from mcp_servers.catalog.server import build_server as catalog_server
from mcp_servers.order.server import build_server as order_server

PHONE, ON = "0984726714", "2026-10-15"
BRIEF = {"customer_phone": PHONE, "customer_name": "Hoa", "escalation_reason": "khieu_nai", "conversation_summary": "x",
         "product_advised": "SKU-SN-RUN2-42-DEN", "price_quoted_vnd": 1521000, "open_questions": [], "next_action": "gọi lại",
         "generated_at": "2026-10-15T10:00"}


def two_processes(uri: str) -> MCPClient:
    """Catalog and order servers, each with its own BTC module and store: nothing shared but the database."""
    return MCPClient({"catalog": catalog_server(load_btc_tools(), BtcStore(uri)),
                      "order": order_server(load_btc_tools(), BtcStore(uri))})


async def test_orders_promo_use_and_tickets_cross_the_process_boundary(schema_uri):  # noqa: F811
    with two_processes(schema_uri) as client:
        created = await client.call("order", "order__create", {"customer_phone": PHONE, "sku": "SKU-SN-RUN2-42-DEN",
                                                               "on": ON, "price_vnd": 1521000})
        assert created["status"] == "created"
        oid = created["order_id"]
        crm = await client.call("catalog", "crm__get_customer", {"phone": PHONE})
        assert oid in [o["order_id"] for o in crm["orders"]]  # Call Brief sees the new order
        # RUN-10 is once per customer: used by the order, so the catalog's quote no longer applies it
        quote = await client.call("catalog", "pricing__get_quote", {"sku": "SKU-SN-RUN1-41-DEN", "on": ON,
                                                                    "customer_phone": PHONE})
        assert "RUN-10" not in [a["promo_code"] for a in quote["applied_promos"]]
        # exchange tickets (order) and handoff tickets (catalog) share one numbering and one exchange count
        first = await client.call("order", "order__update", {"order_id": oid, "action": "exchange_size", "on": ON,
                                                             "new_variant_sku": "SKU-SN-RUN2-41-DEN"})
        assert first["fee_vnd"] == 0
        handoff = await client.call("catalog", "handoff__transfer", {"brief": BRIEF})
        assert handoff["ticket_id"] == "HT0002"
        second = await client.call("order", "order__update", {"order_id": oid, "action": "exchange_size", "on": ON,
                                                              "new_variant_sku": "SKU-SN-RUN2-42-DEN"})
        assert second["fee_vnd"] == 60000

    with two_processes(schema_uri) as client:  # restart: the order is still there, keys in BTC's order
        again = (await client.call("order", "order__status", {"order_id": oid}))["orders"]
        assert again and list(again[0])[:3] == ["order_id", "customer_phone", "sku"]
        assert (await client.call("catalog", "reset_state"))["ok"] is True
        assert (await client.call("order", "order__status", {"order_id": oid}))["orders"] == []


async def test_concurrent_orders_from_two_processes_get_distinct_ids(schema_uri):  # noqa: F811
    worlds = [(load_btc_tools(), BtcStore(schema_uri)) for _ in range(2)]
    ids: list[str] = []

    def create(btc, store):
        run = runner(btc, store)
        for _ in range(5):
            out = run(btc.order_create, customer_phone=PHONE, sku="SKU-AP-Y", price_vnd=5200000, on=ON, payment="bank")
            ids.append(out["order_id"])

    threads = [threading.Thread(target=create, args=w) for w in worlds]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(ids) == 10 and len(set(ids)) == 10


def test_database_down_is_a_business_error_not_a_stale_answer():
    btc = load_btc_tools()
    run = runner(btc, BtcStore("postgresql://nobody@127.0.0.1:1/x?connect_timeout=1"))
    out = run(btc.order_status, order_id="OD600001")
    assert out["error"] == "state_unavailable"


@pytest.mark.parametrize("phone", [PHONE])
def test_without_a_store_the_module_alone_holds_the_state(phone):
    btc = load_btc_tools()
    run = runner(btc, None)
    created = run(btc.order_create, customer_phone=phone, sku="SKU-AP-Y", price_vnd=5200000, on=ON, payment="bank")
    assert run(btc.order_status, order_id=created["order_id"])["orders"]
