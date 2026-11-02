from __future__ import annotations

import json

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from core.loop.graph import build_graph
from core.loop.tools import build_tools


class FakeToolModel(GenericFakeChatModel):
    """Fake model returning the given messages in order; bind_tools is a no-op."""

    def bind_tools(self, tools, **kwargs):
        return self


def tool_call(name: str, args: dict) -> AIMessage:
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": "c1"}])


async def run_one_tool(name: str, args: dict, on: str = "2026-10-15") -> dict:
    model = FakeToolModel(messages=iter([tool_call(name, args), AIMessage("xong")]))
    result = await build_graph(model=model).ainvoke({"messages": [{"role": "user", "content": "hi"}], "on": on})
    return json.loads(next(m for m in result["messages"] if isinstance(m, ToolMessage)).content)


def test_tool_schemas_match_btc_and_hide_on():
    tools = {tool.name: tool for tool in build_tools()}
    assert set(tools) == {
        "crm__get_customer", "catalog__search", "inventory__check", "pricing__get_quote",
        "order__create", "order__status", "order__update", "schedule__callback", "handoff__transfer",
    }
    for tool in tools.values():
        props = tool.tool_call_schema.model_json_schema()["properties"]
        assert "on" not in props and "runtime" not in props, tool.name
    order = tools["order__create"].tool_call_schema.model_json_schema()
    assert {"customer_phone", "sku", "price_vnd", "payment"} <= set(order["properties"])
    assert order["properties"]["payment"]["enum"] == ["COD", "bank", "momo", "zalopay"]


async def test_on_comes_from_state():
    # Size 41 black is out of stock from 2026-10-17 (inventory_timeline.json).
    assert (await run_one_tool("inventory__check", {"sku": "SKU-SN-RUN2-41-DEN"}))["in_stock"]
    later = await run_one_tool("inventory__check", {"sku": "sku-sn-run2-41-den"}, on="2026-10-17")
    assert later["in_stock"] is False and later["restock_expected"] == "2026-10-24"


async def test_btc_exception_becomes_error_not_crash():
    result = await run_one_tool(
        "schedule__callback", {"customer_phone": "0984726714", "callback_at": "chiều mai 3h"}
    )
    assert result["error"] == "tool_failed"


async def test_quote_hides_internal_fields():
    result = await run_one_tool("pricing__get_quote", {"sku": "SKU-AP-Y"})
    assert result["final_price_vnd"] == 5200000
    assert not any(key.startswith("_") for key in result)


async def test_handoff_brief_is_valid_for_btc():
    brief = {
        "customer_phone": "0984726714", "customer_name": "Hoa", "escalation_reason": "cau_hoi_y_te",
        "conversation_summary": "Khách hỏi máy lọc cho phòng 25m2, hỏi thêm về bệnh hen của con.",
        "product_advised": "SKU-AP-Y", "price_quoted_vnd": 5200000,
        "open_questions": ["Bé bị hen dùng được không"], "next_action": "Tư vấn y tế rồi chốt đơn",
    }
    assert (await run_one_tool("handoff__transfer", {"brief": brief}))["brief_ok"] is True


async def test_graph_runs_tool_then_answers_and_keeps_history():
    model = FakeToolModel(messages=iter([
        tool_call("inventory__check", {"sku": "SKU-AP-X"}),
        AIMessage("Dạ máy còn hàng ạ."),
        AIMessage("Dạ em nhớ ạ."),
    ]))
    graph = build_graph(model=model, checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "S001"}}

    first = await graph.ainvoke(
        {"messages": [{"role": "user", "content": "Còn hàng không em?"}], "on": "2026-10-15"}, config
    )
    assert first["messages"][-1].content == "Dạ máy còn hàng ạ."

    second = await graph.ainvoke({"messages": [{"role": "user", "content": "Nhớ chị không?"}]}, config)
    assert len(second["messages"]) == len(first["messages"]) + 2  # previous history kept
    assert second["on"] == "2026-10-15"  # state kept across turns


async def test_crm_tool_hides_candidate_history_on_shared_phone():
    result = await run_one_tool("crm__get_customer", {"phone": "0958421083"})
    assert result["ambiguous"] is True
    assert result["candidates"] == [{"name": "Loan", "honorific": "cô"}, {"name": "Dung", "honorific": "chị"}]
