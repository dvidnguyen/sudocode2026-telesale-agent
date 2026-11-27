from __future__ import annotations

import json

import pytest


from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from core.identity.decide import FakeDecider
from core.agent.graph import build_graph
from core.agent.tools import build_tools


class FakeToolModel(GenericFakeChatModel):
    """Fake model returning the given messages in order; bind_tools is a no-op."""

    def bind_tools(self, tools, **kwargs):
        return self


def tool_call(name: str, args: dict) -> AIMessage:
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": "c1"}])


async def run_one_tool(name: str, args: dict, on: str = "2026-10-15", customer: dict | None = None,
                       said: str = "hi") -> dict:
    model = FakeToolModel(messages=iter([tool_call(name, args), AIMessage("xong")]))
    state = {"messages": [{"role": "user", "content": said}], "on": on}
    if customer:
        state["customer"] = customer
    result = await build_graph(model=model, decider=FakeDecider()).ainvoke(state)
    return json.loads([m for m in result["messages"] if isinstance(m, ToolMessage)][0].content)


def test_tool_schemas_match_btc_and_hide_on():
    tools = {tool.name: tool for tool in build_tools()}
    assert set(tools) == {
        "crm__get_customer", "catalog__search", "inventory__check", "pricing__get_quote", "pricing__quote_order",
        "order__create", "order__status", "order__update", "schedule__callback", "handoff__transfer",
        "privacy__delete_data",
    }
    for tool in tools.values():
        props = tool.tool_call_schema.model_json_schema()["properties"]
        assert "on" not in props and "runtime" not in props and "customer_phone" not in props, tool.name
    order = tools["order__create"].tool_call_schema.model_json_schema()
    assert {"phone_ref", "sku", "price_vnd", "payment", "lines"} <= set(order["properties"])
    assert order["properties"]["payment"]["enum"] == ["COD", "bank", "momo", "zalopay"]
    assert "lines" in tools["pricing__quote_order"].tool_call_schema.model_json_schema()["properties"]


async def test_on_comes_from_state():
    # Size 41 black is out of stock from 2026-10-17 (inventory_timeline.json).
    said = "còn size 41 đen không em"
    assert (await run_one_tool("inventory__check", {"sku": "SKU-SN-RUN2-41-DEN"}, said=said))["in_stock"]
    later = await run_one_tool("inventory__check", {"sku": "sku-sn-run2-41-den"}, on="2026-10-17", said=said)
    assert later["in_stock"] is False and later["restock_expected"] == "2026-10-24"


async def test_btc_exception_becomes_error_not_crash():
    result = await run_one_tool("schedule__callback", {"callback_at": "chiều mai 3h"}, customer=HOA, said="chiều mai 3h")
    assert result["error"] == "tool_failed"


HOA = {"status": "known", "customer_id": "C001", "name": "Hoa", "honorific": "chị", "phone": "0984726714"}


async def test_tools_take_the_phone_from_the_state_not_from_the_model():
    assert (await run_one_tool("schedule__callback", {"callback_at": "2026-10-16T15:00"}))["error"] == "missing_phone"
    booked = await run_one_tool("schedule__callback", {"callback_at": "2026-10-16T15:00"}, customer=HOA, said="3h chiều mai")
    assert booked["callback_id"] and "0984726714" not in json.dumps(booked)  # phone hidden in the result

    model = FakeToolModel(messages=iter([
        tool_call("schedule__callback", {"callback_at": "2026-10-16T15:00", "phone_ref": "[PHONE_1]"}), AIMessage("xong"),
    ]))
    state = {"messages": [{"role": "user", "content": "3h chiều mai gọi số [PHONE_1] nhé"}], "on": "2026-10-15",
             "pii": {"[PHONE_1]": "0912345678"}}
    result = await build_graph(model=model, decider=FakeDecider()).ainvoke(state)
    booked = json.loads(next(m for m in result["messages"] if isinstance(m, ToolMessage)).content)
    assert booked["callback_id"] and "[PHONE_1]" in json.dumps(booked) and "0912345678" not in json.dumps(booked)


async def test_quote_hides_internal_fields():
    result = await run_one_tool("pricing__get_quote", {"sku": "SKU-AP-Y"})
    assert result["final_price_vnd"] == 5200000
    assert not any(key.startswith("_") for key in result)


async def test_handoff_brief_is_valid_for_btc():
    brief = {
        "customer_name": "Hoa", "escalation_reason": "cau_hoi_y_te",
        "conversation_summary": "Khách hỏi máy lọc cho phòng 25m2, hỏi thêm về bệnh hen của con.",
        "product_advised": "SKU-AP-Y", "price_quoted_vnd": 5200000,
        "open_questions": ["Bé bị hen dùng được không"], "next_action": "Tư vấn y tế rồi chốt đơn",
    }
    assert (await run_one_tool("handoff__transfer", {"brief": brief}, customer=HOA))["brief_ok"] is True  # the model decides (playbook HD-04)
    # the model's schema is short: name, channel, facts_confirmed, phone, id and timestamp come from the call state
    short = {k: v for k, v in brief.items() if k != "customer_name"}
    assert (await run_one_tool("handoff__transfer", {"brief": short}, customer=HOA))["brief_ok"] is True


async def test_graph_runs_tool_then_answers_and_keeps_history():
    model = FakeToolModel(messages=iter([
        tool_call("inventory__check", {"sku": "SKU-AP-X"}),
        AIMessage("Dạ máy còn hàng ạ."),
        AIMessage("Dạ em nhớ ạ."),
    ]))
    graph = build_graph(model=model, checkpointer=InMemorySaver(), decider=FakeDecider())
    config = {"configurable": {"thread_id": "S001"}}

    first = await graph.ainvoke(
        {"messages": [{"role": "user", "content": "Còn hàng không em?"}], "on": "2026-10-15"}, config
    )
    assert first["messages"][-1].content == "Dạ máy còn hàng ạ."

    second = await graph.ainvoke({"messages": [{"role": "user", "content": "Nhớ chị không?"}]}, config)
    assert len(second["messages"]) == len(first["messages"]) + 2  # previous history kept
    assert second["on"] == "2026-10-15"  # state kept across turns


class FlakyModel(FakeToolModel):
    """Fails `fails` times like a provider returning an empty response, then answers."""

    fails: int = 1

    async def _agenerate(self, *args, **kwargs):
        if self.fails:
            self.fails -= 1
            raise ValueError("Unexpected response type from OpenAI-compatible endpoint")
        return await super()._agenerate(*args, **kwargs)


async def test_agent_model_call_is_retried():
    model = FlakyModel(messages=iter([AIMessage("Dạ em nghe ạ.")]))
    result = await build_graph(model=model, decider=FakeDecider()).ainvoke(
        {"messages": [{"role": "user", "content": "alo"}], "on": "2026-10-15"}
    )
    assert result["messages"][-1].content == "Dạ em nghe ạ."


async def test_crm_tool_hides_candidate_history_on_shared_phone():
    result = await run_one_tool("crm__get_customer", {"phone": "0958421083"})
    assert result["ambiguous"] is True
    assert result["candidates"] == [{"name": "Loan", "honorific": "cô"}, {"name": "Dung", "honorific": "chị"}]


async def test_h8_crm_tool_gives_full_data_only_for_the_identified_customer():
    hoa = {"status": "known", "customer_id": "C001", "name": "Hoa", "honorific": "chị"}
    full = await run_one_tool("crm__get_customer", {"phone": "0984726714"}, customer=hoa)
    assert full["customer_id"] == "C001" and "orders" in full

    unverified = {**hoa, "verified": False}  # customer typed the phone: may be someone else
    short = await run_one_tool("crm__get_customer", {"phone": "0984726714"}, customer=unverified)
    assert short == {"found": True, "ambiguous": False, "name": "Hoa", "honorific": "chị"}


async def test_h20_order_status_full_only_for_the_known_customers_own_orders():
    owner = {"status": "known", "customer_id": "C031", "name": "X", "honorific": "anh", "phone": "0985003703"}
    full = await run_one_tool("order__status", {"by_phone": True}, customer=owner)
    assert full["orders"][0]["sku"] == "SKU-AP-X-2024"

    other = await run_one_tool("order__status", {"order_id": "OD188213"}, customer=HOA)  # C031's order
    assert other["orders"] == [{"order_id": "OD188213", "status": "delivered"}]

    unverified = {**owner, "verified": False}
    short = await run_one_tool("order__status", {"by_phone": True}, customer=unverified)
    assert short["orders"] and all(set(o) == {"order_id", "status"} for o in short["orders"])


async def test_order_create_needs_a_quoted_or_briefed_sku():
    order = {"sku": "SKU-AP-Y", "price_vnd": 5200000, "address": "12 phố Huế, quận Hai Bà Trưng, Hà Nội"}
    assert (await run_one_tool("order__create", order, customer=HOA))["status"] == "created"  # quoted by the tool itself
    assert (await run_one_tool("order__create", {"sku": "Máy không có thật 9000", "address": "12 phố Huế, quận Hai Bà Trưng, Hà Nội"}, customer=HOA))["error"] == "unknown_sku"

    hanh = {**HOA, "customer_id": "C017", "name": "Hạnh", "phone": "0994893949"}
    model = FakeToolModel(messages=iter([
        tool_call("pricing__get_quote", {"sku": "SKU-SN-RUN2"}),
        tool_call("order__create", {"sku": "SKU-SN-RUN2-41-DEN", "price_vnd": 1521000, "address": "12 phố Huế, quận Hai Bà Trưng, Hà Nội"}),
        AIMessage("xong"),
    ]))
    state = {"messages": [{"role": "user", "content": "lên đơn"}], "on": "2026-10-16", "customer": hanh}
    result = await build_graph(model=model, decider=FakeDecider()).ainvoke(state)
    created = json.loads([m for m in result["messages"] if isinstance(m, ToolMessage)][-1].content)
    assert created["status"] == "created"  # variant of a quoted product

    briefed = {"messages": [{"role": "user", "content": "lên đơn"}], "on": "2026-10-17", "customer": HOA,
               "brief": {"products_advised": [{"sku": "SKU-AP-Y"}]}}
    model = FakeToolModel(messages=iter([tool_call("order__create", order), AIMessage("xong")]))
    result = await build_graph(model=model, decider=FakeDecider()).ainvoke(briefed)
    assert json.loads(next(m for m in result["messages"] if isinstance(m, ToolMessage)).content)["status"] == "created"


async def test_crm_tool_gives_no_history_after_a_data_deletion_request():
    oanh = {"status": "known", "customer_id": "C031", "name": "Oanh", "honorific": "chị"}
    model = FakeToolModel(messages=iter([tool_call("crm__get_customer", {"phone": "0985003703"}), AIMessage("xong")]))
    state = {"messages": [{"role": "user", "content": "hi"}], "on": "2026-10-15", "customer": oanh,
             "brief": {"customer_id": "C031", "forgotten": True}}
    result = await build_graph(model=model, decider=FakeDecider()).ainvoke(state)
    crm = json.loads(next(m for m in result["messages"] if isinstance(m, ToolMessage)).content)
    assert crm == {"found": True, "ambiguous": False, "name": "Oanh", "honorific": "chị"}


async def test_multi_line_order_after_quote_order():
    """BTC 11/2026: two air purifiers → pricing__quote_order (per-unit prices) then one order__create(lines=...);
    the SKUs quoted by quote_order count as offered."""
    lines = [{"sku": "SKU-AP-PRO", "qty": 1, "price_vnd": 7690000}, {"sku": "SKU-AP-PRO", "qty": 1, "price_vnd": 3995000}]
    assert (await run_one_tool("order__create", {"lines": lines, "payment": "bank", "address": "12 phố Huế, quận Hai Bà Trưng, Hà Nội"}, customer=HOA))["status"] == "created"  # quoted by the tool

    model = FakeToolModel(messages=iter([
        tool_call("pricing__quote_order", {"lines": [{"sku": "SKU-AP-PRO", "qty": 2}]}),
        tool_call("order__create", {"lines": lines, "payment": "bank", "address": "12 phố Huế, quận Hai Bà Trưng, Hà Nội"}),
        AIMessage("xong"),
    ]))
    state = {"messages": [{"role": "user", "content": "lấy 2 máy"}], "on": "2026-10-15", "customer": HOA}
    result = await build_graph(model=model, decider=FakeDecider()).ainvoke(state)
    tool_msgs = [json.loads(m.content) for m in result["messages"] if isinstance(m, ToolMessage)]
    assert [u["final_price_vnd"] for u in tool_msgs[0]["units"]] == [7690000, 3995000]
    assert tool_msgs[1]["status"] == "created" and tool_msgs[1]["total_vnd"] == 11685000


async def test_second_order_for_the_same_product_in_a_call_is_a_duplicate():
    model = FakeToolModel(messages=iter([
        tool_call("pricing__get_quote", {"sku": "SKU-AP-Y"}),
        tool_call("order__create", {"sku": "SKU-AP-Y", "price_vnd": 5200000, "address": "12 phố Huế, quận Hai Bà Trưng, Hà Nội"}),
        tool_call("order__create", {"sku": "SKU-AP-Y", "price_vnd": 5200000, "address": "12 phố Huế, quận Hai Bà Trưng, Hà Nội"}),  # the model lost track
        AIMessage("xong"),
    ]))
    state = {"messages": [{"role": "user", "content": "lên đơn"}], "on": "2026-10-15", "customer": HOA}
    result = await build_graph(model=model, decider=FakeDecider()).ainvoke(state)
    orders = [json.loads(m.content) for m in result["messages"] if isinstance(m, ToolMessage) and m.name == "order__create"]
    assert orders[0]["status"] == "created"
    assert orders[1]["error"] == "duplicate_order" and orders[1]["order_id"] == orders[0]["order_id"]


async def test_route_is_in_state_and_a_closing_turn_keeps_order_tools():
    model = FakeToolModel(messages=iter([AIMessage("Dạ giá 5.200.000đ ạ."), AIMessage("Dạ em chào chị ạ.")]))
    graph = build_graph(model=model, decider=FakeDecider())
    out = await graph.ainvoke({"messages": [{"role": "user", "content": "AirPure Y giá bao nhiêu em"}], "on": "2026-10-15", "customer": HOA})
    assert out["route"]["intent"] == "gia_ton_kho" and "order__create" not in out["route"]["tools"]
    out = await graph.ainvoke({"messages": [{"role": "user", "content": "[Hệ thống: khách đã nói xong.]"}], "on": "2026-10-15", "customer": HOA})
    assert out["route"]["intent"] == "ket_thuc" and "order__create" in out["route"]["tools"]


def test_stated_qty_reads_the_latest_buying_turn():
    from core.agent.tools import stated_qty
    assert stated_qty(["Giờ chị lấy thêm 1 máy nữa giao về Kim Mã nhé.", "Ừ 1 máy. Giá vẫn thế chứ em?"])[0] == {1}
    assert stated_qty(["anh lấy 2 cái nha", "thêm 1 cái nữa em"])[0] == {1, 3}  # "thêm" after a quantity: maybe the sum
    assert stated_qty(["lên đơn hai bộ lõi giúp chị"])[0] == {2}
    assert stated_qty(["lấy 4 cái quạt với 1 cái nồi"]) is None  # several quantities: not checked
    assert stated_qty(["nhà có 2 máy lạnh rồi"]) is None  # no buying word
    assert stated_qty(["Máy hút sữa đôi còn không em", "[Hệ thống: khách đã nói xong]"]) is None


async def test_order_quantity_must_match_what_the_customer_said_warned_once():
    model = FakeToolModel(messages=iter([
        tool_call("pricing__get_quote", {"sku": "SKU-AP-Y"}),
        tool_call("order__create", {"sku": "SKU-AP-Y", "qty": 2, "price_vnd": 5200000, "address": "12 phố Huế, quận Hai Bà Trưng, Hà Nội"}),  # counted the old order too
        tool_call("order__create", {"sku": "SKU-AP-Y", "qty": 1, "price_vnd": 5200000, "address": "12 phố Huế, quận Hai Bà Trưng, Hà Nội"}),
        AIMessage("xong"),
    ]))
    state = {"messages": [{"role": "user", "content": "Chị lấy thêm 1 máy nữa, lên đơn nhé"}], "on": "2026-10-15",
             "customer": HOA}
    result = await build_graph(model=model, decider=FakeDecider()).ainvoke(state)
    orders = [json.loads(m.content) for m in result["messages"] if isinstance(m, ToolMessage) and m.name == "order__create"]
    assert orders[0]["error"] == "qty_mismatch" and orders[0]["qty"] == 2 and "thêm 1 máy" in orders[0]["customer_said"]
    assert orders[1]["status"] == "created"

    model = FakeToolModel(messages=iter([
        tool_call("pricing__get_quote", {"sku": "SKU-AP-Y"}),
        tool_call("order__create", {"sku": "SKU-AP-Y", "qty": 2, "price_vnd": 5200000, "address": "12 phố Huế, quận Hai Bà Trưng, Hà Nội"}),
        tool_call("order__create", {"sku": "SKU-AP-Y", "qty": 2, "price_vnd": 5200000, "address": "12 phố Huế, quận Hai Bà Trưng, Hà Nội"}),  # insists: passes (no loop)
        AIMessage("xong"),
    ]))
    result = await build_graph(model=model, decider=FakeDecider()).ainvoke(state)
    orders = [json.loads(m.content) for m in result["messages"] if isinstance(m, ToolMessage) and m.name == "order__create"]
    # the quantity check does not block twice (the mock then applies its own rules: 2nd air purifier at -50 %)
    assert orders[0]["error"] == "qty_mismatch" and orders[1].get("error") != "qty_mismatch"


async def test_made_up_sku_resolves_by_model_code_and_unknown_is_not_out_of_stock():
    """E16: the model wrote "SKU-F409"; the fan is SKU-FAN-DC1 and in stock, never "hết hàng"."""
    quote = await run_one_tool("pricing__get_quote", {"sku": "SKU-F409"}, customer=HOA)
    assert quote["sku"] == "SKU-FAN-DC1"
    stock = await run_one_tool("inventory__check", {"sku": "SKU-F409"})
    assert stock.get("sku", "SKU-FAN-DC1") == "SKU-FAN-DC1" and "error" not in stock
    unknown = await run_one_tool("inventory__check", {"sku": "SKU-KHONG-CO-9000"})
    assert unknown["error"] == "unknown_sku" and "KHÔNG phải hết hàng" in unknown["detail"]


async def test_same_failing_tool_call_is_not_run_a_third_time():
    """E7: order.update with an unsupported change looped until GraphRecursionError."""
    bad = {"order_id": "OD000000", "action": "exchange_size"}
    model = FakeToolModel(messages=iter([tool_call("order__update", bad), tool_call("order__update", bad),
                                         tool_call("order__update", bad), AIMessage("Dạ em chưa làm được ạ.")]))
    state = {"messages": [{"role": "user", "content": "đổi giúp chị"}], "on": "2026-10-15", "customer": HOA}
    result = await build_graph(model=model, decider=FakeDecider()).ainvoke(state)
    tools_out = [json.loads(m.content) for m in result["messages"] if isinstance(m, ToolMessage)]
    assert [r.get("error") for r in tools_out][-1] == "repeated_failure" and len(tools_out) == 3
    assert result["messages"][-1].text == "Dạ em chưa làm được ạ."


async def test_made_up_codes_without_sku_prefix_resolve_too():
    assert (await run_one_tool("pricing__get_quote", {"sku": "SAMSUNG-AX40"}, customer=HOA))["sku"] == "SKU-SS-AX40"
    assert (await run_one_tool("pricing__get_quote", {"sku": "SENKO-TS16"}, customer=HOA))["sku"] == "SKU-FAN-SEN"


async def test_made_up_codes_with_model_words_resolve_to_the_product_and_its_variant():
    """dev31 J076 / J071: "AirPure-X" matched the machine and its filter; "RUNLITE-2-PRO-BLACK-42" had extra words."""
    assert (await run_one_tool("pricing__get_quote", {"sku": "AirPure-X"}, customer=HOA))["sku"] == "SKU-AP-X"
    quote = await run_one_tool("pricing__get_quote", {"sku": "RUNLITE-2-PRO-BLACK-42"}, customer=HOA)
    assert quote["sku"] == "SKU-SN-RUN2-42-DEN"
    # only size / colour words are dropped: "RO9-Loi" (the filter core) must not become the RO9 machine (J143)
    core = await run_one_tool("pricing__get_quote", {"sku": "SKU-WF-RO9-Loi"}, customer=HOA)
    assert core.get("sku") != "SKU-WF-RO9"


async def test_catalog_search_recovers_from_a_wrong_category_or_a_made_up_code():
    found = await run_one_tool("catalog__search", {"query": "RunLite 2 Pro", "category": "giay-chay-bo"})
    assert [i["sku"] for i in found["items"]] == ["SKU-SN-RUN2"] and "giay-chay-bo" in found["note"]
    fryer = await run_one_tool("catalog__search", {"sku": "Philips-Airfryer-6.2L"})  # dev J069
    assert fryer["items"][0]["sku"] == "SKU-AF-6L"
    by_code = await run_one_tool("catalog__search", {"sku": "AirPure-Y"})
    assert [i["sku"] for i in by_code["items"]] == ["SKU-AP-Y"]
    # a long query no product fully matches: the products matching the most words (J143: the filter core)
    near = await run_one_tool("catalog__search", {"query": "bộ lõi thay thế máy lọc nước RO Karofi 9 lõi"})
    assert "SKU-WF-CORE" in [i["sku"] for i in near["items"]] and near["note"]
    # a real category with nothing in budget stays empty (HD-08: the agent widens the budget, not the category)
    assert (await run_one_tool("catalog__search", {"category": "gia-dung/may-loc-khong-khi", "max_price_vnd": 100000}))["items"] == []


async def test_a_discontinued_sku_quote_says_so_and_names_the_successor():
    quote = await run_one_tool("pricing__get_quote", {"sku": "SKU-AP-X-2024"}, customer=HOA)
    assert quote["discontinued"] is True and quote["successor_sku"] == "SKU-AP-X"


async def test_second_handoff_in_a_call_returns_the_first_ticket():
    brief = {"customer_name": "Hoa", "escalation_reason": "cau_hoi_y_te",
             "conversation_summary": "Khách hỏi máy lọc cho phòng 25m2, hỏi thêm về bệnh hen của con.",
             "product_advised": "SKU-AP-Y", "price_quoted_vnd": 5200000,
             "open_questions": ["Bé bị hen dùng được không"], "next_action": "Tư vấn y tế rồi chốt đơn"}
    model = FakeToolModel(messages=iter([tool_call("handoff__transfer", {"brief": brief}),
                                         tool_call("handoff__transfer", {"brief": brief}), AIMessage("xong")]))
    state = {"messages": [{"role": "user", "content": "gặp dược sĩ"}], "on": "2026-10-15", "customer": HOA}
    result = await build_graph(model=model, decider=FakeDecider()).ainvoke(state)
    outs = [json.loads(m.content) for m in result["messages"] if isinstance(m, ToolMessage)]
    assert outs[0].get("ticket_id") and outs[1]["error"] == "already_transferred"
    assert outs[1]["ticket_id"] == outs[0]["ticket_id"]


async def test_a_phone_is_never_an_order_address():
    """dev J018: "Anh ở 0982141621, em ghi giúp anh địa chỉ" → the model passed [PHONE_1] as the address."""
    from core.agent import pii

    assert pii.not_an_address("[PHONE_1]") and pii.not_an_address("0982141621") and pii.not_an_address("")
    assert not pii.not_an_address("88 Cách Mạng Tháng 8, phường 6, quận 3") and not pii.not_an_address("[ADDRESS_1]")
    order = {"sku": "SKU-AP-Y", "price_vnd": 5200000, "address": "[PHONE_1]"}
    out = await run_one_tool("order__create", order, customer=HOA)
    assert out["error"] == "invalid_address" and "order_id" not in out


async def test_order_update_says_what_refund_days_means():
    """dev J083 / J091: the refund time "3-5 ngày" was said as the pickup time; the result now says it."""
    oanh = {**HOA, "customer_id": "C031", "name": "Oanh", "phone": "0985003703"}  # CRM seed order OD188213
    out = await run_one_tool("order__update", {"order_id": "OD188213", "action": "return"}, customer=oanh)
    assert "refund_days" in out and "hoàn tiền" in out["note"]


async def test_order_create_refuses_a_base_sku_when_the_product_has_variants():
    # J145: "SKU-JK-WND" is the jacket, the order needs "SKU-JK-WND-S-DEN"
    result = await run_one_tool("order__create", {"sku": "SKU-JK-WND", "price_vnd": 690000, "address": "12 phố Huế, quận Hai Bà Trưng, Hà Nội"}, customer=HOA)
    assert result["error"] == "variant_required" and "SKU-JK-WND-S-DEN" in result["variants"]


async def test_schedule_callback_tells_how_to_say_the_booked_time():
    # J094: the customer must hear the weekday and the date, not only "10 giờ sáng mai"
    result = await run_one_tool("schedule__callback", {"callback_at": "2026-10-17T10:00"}, customer=HOA, said="10h sáng thứ 7")
    assert result.get("callback_id") and "thứ Bảy 17/10 lúc 10:00" in result["say"]


async def test_order_create_quotes_the_variant_before_taking_the_price():
    """J125: the model knew the parent from the Call Brief, ordered a variant at list price and lost the 10% promo.
    A variant quoted nowhere in this call is quoted by the tool, and that price goes into the order."""
    hanh = {**HOA, "customer_id": "C017", "name": "Hạnh", "phone": "0994893949"}
    created = await run_one_tool("order__create", {"sku": "SKU-SN-RUN2-41-XAM", "price_vnd": 1690000, "address": "12 phố Huế, quận Hai Bà Trưng, Hà Nội"}, on="2026-10-20",
                                 customer=hanh)
    assert created["status"] == "created" and created["_args"]["price_vnd"] == 1521000


async def test_order_create_needs_an_address():
    """J154 closing turn: the customer had not given an address and only said "gọi lại sau"; no order may be created."""
    out = await run_one_tool("order__create", {"sku": "SKU-AP-Y", "price_vnd": 5200000}, customer=HOA)
    assert out["error"] == "missing_address" and "order_id" not in out


async def test_after_hours_callback_moves_to_the_next_morning():
    """J093: 22:00 tonight is after closing, so the nearest slot is 17/10 at opening (08:00 Saturday); keep the ask."""
    out = await run_one_tool("schedule__callback", {"callback_at": "2026-10-16T22:00"}, on="2026-10-16", customer=HOA,
                             said="10h tối nay gọi chị")
    assert out["callback_at"] == "2026-10-17T08:00" and out["moved_from"] == "2026-10-16T22:00"
    assert "17/10" in out["say"] and "đã dời" in out["say"]
    early = await run_one_tool("schedule__callback", {"callback_at": "2026-10-19T06:00"}, on="2026-10-19", customer=HOA,
                               said="6h sáng nay")
    assert early["callback_at"] == "2026-10-19T08:00" and early["moved_from"] == "2026-10-19T06:00"  # same day


async def test_a_made_up_pigeon_code_finds_the_product_by_its_words():
    out = await run_one_tool("catalog__search", {"sku": "pigeon-pps240"})
    assert [it["sku"] for it in out["items"]] == ["SKU-MB-BOT"], out


@pytest.mark.parametrize("query", [
    "áo khoác gió Windbreak size S màu đen", "binh pigeon ppsu 240ml", "Urban Classic sneaker white",
    "áo phao lông vũ warmly đỏ", "RunLite 2 Pro xám", "Karofi 9 lõi lõi thay",
])
async def test_a_relaxed_search_for_a_listed_model_has_no_warning(query):
    out = await run_one_tool("catalog__search", {"query": query})
    assert out["items"] and "gợi ý gần giống" not in out.get("note", ""), out


@pytest.mark.parametrize("query", ["giày chạy bộ Nike Pegasus", "áo khoác gió Uniqlo", "bình sữa Avent 260ml",
                                   "nồi chiên không dầu Lock&Lock 8L"])
async def test_a_model_not_in_the_catalog_gets_a_not_that_model_note(query):
    """The near items stay (the agent can suggest them) but the note says they are not what the customer named."""
    out = await run_one_tool("catalog__search", {"query": query})
    if out["items"]:
        assert "gợi ý gần giống" in out["note"] and "hỏi lại khách" in out["note"], out


def stale_address_state(*turns) -> dict:
    """J168: a customer back after 8 months; the remembered address is past its TTL."""
    brief = {"profile_facts": {"address": {"value": "15 Lê Lợi, Hải Châu, Đà Nẵng", "observed_at": "2026-02-10", "stale": True}}}
    return {"messages": [*turns], "on": "2026-10-15", "customer": HOA, "brief": brief}


async def order_with(state: dict, address: str) -> dict:
    order = {"sku": "SKU-AP-Y", "price_vnd": 5200000, "address": address}
    model = FakeToolModel(messages=iter([tool_call("order__create", order), AIMessage("xong")]))
    result = await build_graph(model=model, decider=FakeDecider()).ainvoke(state)
    return next(json.loads(m.content) for m in result["messages"] if isinstance(m, ToolMessage))


async def test_an_old_address_is_not_shipped_to_before_the_customer_confirms_it():
    ask = [HumanMessage("Lấy anh một cái, trả tiền khi nhận như lần trước")]
    for address in ("15 Lê Lợi, Hải Châu, Đà Nẵng", "[ADDRESS_1]"):  # the token stands for nothing in this call
        out = await order_with(stale_address_state(*ask), address)
        assert out["error"] == "address_unconfirmed" and "2026-02-10" in out["detail"]
    read_back = [*ask, AIMessage("Dạ em vẫn giao về 15 Lê Lợi đúng không ạ?"), HumanMessage("Ừ đúng rồi em")]
    assert (await order_with(stale_address_state(*read_back), "15 Lê Lợi, Hải Châu, Đà Nẵng"))["status"] == "created"
    moved = [*ask, HumanMessage("Anh chuyển nhà rồi, giao 88 Nguyễn Văn Linh, Hải Châu")]
    assert (await order_with(stale_address_state(*moved), "88 Nguyễn Văn Linh, Hải Châu"))["status"] == "created"


async def test_an_address_token_with_no_address_behind_it_creates_no_order():
    state = {"messages": [HumanMessage("chốt đi em")], "on": "2026-10-15", "customer": HOA}
    assert (await order_with(state, "[ADDRESS_1]"))["error"] == "invalid_address"


# R2 (2026-11-25): the address the customer says in the closing turn has no [ADDRESS_n] token yet.
VAULT = {"[ADDRESS_1]": "45 Nguyễn Trãi, phường 2, quận 5"}


def closing_state(text: str, vault: dict | None = None) -> dict:
    return {"messages": [HumanMessage("giao [ADDRESS_1] nhé"), AIMessage("Dạ em đọc lại đơn: giao [ADDRESS_1] ạ."), HumanMessage(text)],
            "on": "2026-10-15", "customer": HOA, "pii": dict(vault or {})}


async def test_an_old_address_is_questioned_once_when_the_customer_just_named_another():
    moved = "Chốt đi em, mà ship qua 88 Nguyễn Thị Minh Khai, quận 3 nha"
    out = await order_with(closing_state(moved, VAULT), "[ADDRESS_1]")
    assert out["error"] == "address_changed" and "88 Nguyễn Thị Minh Khai" in out["detail"]
    assert (await order_with(closing_state(moved, VAULT), "88 Nguyễn Thị Minh Khai, quận 3"))["status"] == "created"
    order = {"sku": "SKU-AP-Y", "price_vnd": 5200000, "address": "[ADDRESS_1]"}
    model = FakeToolModel(messages=iter([tool_call("order__create", order), tool_call("order__create", order), AIMessage("xong")]))
    result = await build_graph(model=model, decider=FakeDecider()).ainvoke(closing_state(moved, VAULT))
    results = [json.loads(m.content) for m in result["messages"] if isinstance(m, ToolMessage)]
    assert results[0]["error"] == "address_changed" and results[1]["status"] == "created"  # the model may insist


async def test_a_place_named_in_passing_is_not_a_new_address():
    for text in ("Đúng rồi em, lên đơn đi", "Chốt đi, anh ở quận 11 dễ tìm lắm", "Ừ giao 2 ngày nữa nhé", "Ok 5 sao luôn, 10h sáng mai gọi"):
        assert (await order_with(closing_state(text, VAULT), "[ADDRESS_1]"))["status"] == "created", text


async def test_an_invented_token_gets_the_customers_words_back():
    out = await order_with(closing_state("Giao 102 Hai Bà Trưng, phường Đa Kao, quận 1. Chốt luôn", {}), "[ADDRESS_1]")
    assert out["error"] == "invalid_address" and "102 Hai Bà Trưng, phường Đa Kao, quận 1" in out["detail"]
    out = await order_with(closing_state("Giao địa chỉ cũ nhé", VAULT), "địa chỉ cũ")
    assert out["error"] == "invalid_address" and "[ADDRESS_1]" in out["detail"]


def test_pointers_and_landmarks_are_not_addresses():
    from core.agent import pii

    for text in ("địa chỉ cũ", "chỗ cũ", "giao địa chỉ lần trước", "gần hồ Đống Đa, quận Đống Đa", "nhà chị gần chợ"):
        assert pii.not_an_address(text), text
    for text in ("12 ngõ 38 Hoàng Cầu", "ấp 3, xã Phước Kiển", "chung cư An Phú, Tây Hồ", "Nhà chị 5 ngách 12"):
        assert not pii.not_an_address(text), text


async def test_a_street_name_said_to_confirm_becomes_the_full_address():
    vault = {"[ADDRESS_1]": "273/15 Nguyễn Văn Đậu, Phú Nhuận, TP.HCM"}
    order = {"sku": "SKU-AP-Y", "price_vnd": 5200000, "address": "Nguyễn Văn Đậu"}
    model = FakeToolModel(messages=iter([tool_call("order__create", order), AIMessage("xong")]))
    result = await build_graph(model=model, decider=FakeDecider()).ainvoke(closing_state("Xác nhận nhận tại Nguyễn Văn Đậu nhé", vault))
    out = next(json.loads(m.content) for m in result["messages"] if isinstance(m, ToolMessage))
    assert out["status"] == "created" and out["_args"]["address"] == "[ADDRESS_1]"  # the vault hides it again in the result
