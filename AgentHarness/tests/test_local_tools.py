"""Regression checks for replacing MCP transport with LangChain tools."""

import asyncio

import pytest
from langchain_core.tools import StructuredTool

from AgentHarness.apps.bootstrap import create_service
from AgentHarness.llm.fake import FakeLLM
from AgentHarness.memory.mock import MockMemory
from AgentHarness.tools.btc import LocalCommerceTools


@pytest.mark.asyncio
async def test_bootstrap_does_not_launch_servers(monkeypatch, tmp_path):
    async def forbidden(*args, **kwargs):
        raise AssertionError("Local harness must not start an MCP subprocess")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", forbidden)
    async with create_service(llm=FakeLLM(), output_dir=tmp_path) as service:
        assert len(service.tools.tools) == 9
        assert all(
            isinstance(tool, StructuredTool) for tool in service.tools.tools.values()
        )
        quote = await service.tools.call(
            "pricing.get_quote", {"sku": "SKU-AP-X", "on": "2026-10-15"}
        )
        assert quote["final_price_vnd"] == 4890000
        assert not any(key.startswith("_") for key in quote)


@pytest.mark.asyncio
async def test_commerce_state_survives_calls_but_isolated_per_harness():
    first, second = LocalCommerceTools(), LocalCommerceTools()
    order = await first.call(
        "order.create",
        {
            "customer_phone": "0900000000",
            "sku": "SKU-AP-X",
            "qty": 1,
            "address": "Test address",
            "payment": "COD",
            "on": "2026-10-15",
        },
    )
    assert order.get("order_id"), order
    owned = await first.call("order.status", {"customer_phone": "0900000000"})
    isolated = await second.call("order.status", {"customer_phone": "0900000000"})
    assert order["order_id"] in {item["order_id"] for item in owned["orders"]}
    assert not isolated["orders"]
    assert await first.call("not_a_tool", {}) == {"error": "unknown_tool"}
    bad = await first.call("inventory.check", {"sku": 123})
    assert bad == {"error": "bad_args"}


@pytest.mark.asyncio
async def test_memory_instances_and_return_values_are_isolated():
    first, second = MockMemory(), MockMemory()
    write = {"key": "budget_vnd", "value": 5000000, "op": "set"}
    await first.write("customer", "old", [write], [], {"on": "2026-10-15"})
    result = await first.read("customer", "new")
    assert result["facts"]["budget_vnd"]["value"] == 5000000
    result["facts"]["budget_vnd"]["value"] = 0
    assert (await first.read("customer", "new"))["facts"]["budget_vnd"][
        "value"
    ] == 5000000
    assert not (await first.read("customer", "new", cross_session=False))["facts"]
    assert not (await second.read("customer", "new"))["facts"]
