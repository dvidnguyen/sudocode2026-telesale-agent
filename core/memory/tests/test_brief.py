"""Call 1 → consolidate → call 2 → Call Brief (real Postgres via the `pool` fixture, fake models)."""

from __future__ import annotations

import json
import jsonschema
import time
from pathlib import Path

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import Field

from app import CallAgent
from core.identity.decide import FakeDecider
from core.agent.prompts import brief_block
from core.memory.connect import MemoryDB
from core.agent.tools import load_btc_tools
from core.memory import LongTermMemory
from core.memory.brief import build_brief
from core.memory.config import MemoryConfig
from core.memory.consolidate import VALID, _parse, consolidate, tool_events
from tests.fakes import StreamToolCalls

HOA = {"status": "known", "customer_id": "C001", "provisional": False, "name": "Hoa", "honorific": "chị",
       "phone": "0984726714", "verified": True}
QUOTE = {"sku": "SKU-AP-Y", "list_price_vnd": 5200000, "final_price_vnd": 5200000, "applied_promos": [
    {"promo_code": "COD-0", "type": "freecod", "discount_vnd": 0},
    {"promo_code": "GIFT-FILTER", "type": "gift", "discount_vnd": 0, "gift_sku": "SKU-AP-FLT-X"}]}
CALL_1 = [
    HumanMessage("Alo, chị muốn hỏi máy lọc không khí cho phòng ngủ khoảng 25 mét vuông."),
    AIMessage("", tool_calls=[{"name": "pricing__get_quote", "args": {"sku": "SKU-AP-Y"}, "id": "q1"}]),
    ToolMessage(json.dumps(QUOTE), tool_call_id="q1"),
    AIMessage("Dạ máy AirPure Y giá 5.200.000đ, tặng màng lọc ạ."),
    HumanMessage("Ừ để chị hỏi ông xã rồi gọi lại em nhé."),
    AIMessage("Dạ vâng ạ."),
]
EXTRACTED_1 = {"facts": {"room_area_m2": 25, "has_children": True, "budget_vnd": 5000000, "shoe_size": 40},
               "blockers": ["cần hỏi ý chồng"], "resolved": [], "open_questions": [],
               "summary": "Chị Hoa hỏi máy lọc cho phòng 25m2, báo AirPure Y 5.200.000đ.", "outcome": "hen_goi_lai"}


class SeenModel(StreamToolCalls, GenericFakeChatModel):
    """Fake model that records its inputs; bind_tools is a no-op."""

    seen: list = Field(default_factory=list)

    def bind_tools(self, tools, **kwargs):
        return self

    async def ainvoke(self, input, config=None, **kwargs):
        self.seen.append(input)
        return await super().ainvoke(input, config, **kwargs)


def extractor(*replies: dict) -> GenericFakeChatModel:
    return GenericFakeChatModel(messages=iter([AIMessage(json.dumps(r, ensure_ascii=False)) for r in replies]))


def test_tool_events_quote_keeps_offer_promos_only():
    events = tool_events(CALL_1, "2026-10-15")
    assert [e.type for e in events] == ["product_advised", "price_quoted"]
    assert events[1].payload == {"sku": "SKU-AP-Y", "list_price_vnd": 5200000, "price_quoted_vnd": 5200000,
                                 "promo_codes": ["GIFT-FILTER"], "quoted_on": "2026-10-15"}
    assert events[1].turn == 1


def test_parse_drops_unknown_keys_and_outcomes():
    out = _parse("```json\n" + json.dumps({**EXTRACTED_1, "outcome": "maybe", "resolved": ["x", "e1"]}) + "\n```",
                 MemoryConfig(), {"e1"})
    assert out.facts == {"room_area_m2": "25", "has_children": "true", "budget_vnd": "5000000"}
    assert out.outcome == "khac" and out.resolved == ["e1"]


async def test_returning_customer_gets_brief(pool):
    memory, tools = LongTermMemory(pool), load_btc_tools().TOOLS
    assert await consolidate(memory, extractor(EXTRACTED_1), session_id="S1", customer=HOA, channel="hotline",
                             on="2026-10-15", messages=CALL_1)

    brief = await build_brief(memory, HOA, "2026-10-17", tools, started=time.perf_counter())
    assert brief["is_returning"] and brief["n_previous_sessions"] == 1
    assert brief["last_session"]["outcome"] == "hen_goi_lai"
    product = brief["products_advised"][0]
    assert (product["sku"], product["price_quoted_vnd"], product["promo_code"]) == ("SKU-AP-Y", 5200000, "GIFT-FILTER")
    assert product["promo_still_active"] is True and brief["stale_warnings"] == []
    assert {"room_area_m2", "has_children", "budget_vnd", "product_advised"} <= set(brief["must_not_ask"])
    assert brief["open_blockers"] == ["cần hỏi ý chồng"]
    assert "chị Hoa" in brief["suggested_opening"] and brief["latency_ms"] >= 0

    late = await build_brief(memory, HOA, "2026-11-20", tools, started=time.perf_counter())  # GIFT-FILTER ended 10-22
    assert late["products_advised"][0]["promo_still_active"] is False
    assert any("GIFT-FILTER" in w for w in late["stale_warnings"])
    assert "budget_vnd" not in late["must_not_ask"]  # budget TTL 30 days


async def test_consolidate_once_and_never_for_unconfirmed_speakers(pool):
    memory = LongTermMemory(pool)
    shared = {**HOA, "status": "ambiguous", "provisional": True, "customer_id": "N-1"}
    assert not await consolidate(memory, extractor(EXTRACTED_1), session_id="S1", customer=shared,
                                 channel="hotline", on="2026-10-15", messages=CALL_1)
    assert await memory.episodes.get("S1") is None
    assert await consolidate(memory, extractor(EXTRACTED_1), session_id="S1", customer=HOA, channel="hotline",
                             on="2026-10-15", messages=CALL_1)
    assert not await consolidate(memory, extractor(EXTRACTED_1), session_id="S1", customer=HOA, channel="hotline",
                                 on="2026-10-15", messages=CALL_1)
    assert len(await memory.episodes.session_events("S1")) == 3  # product_advised, price_quoted, blocker_raised


async def test_later_call_resolves_blocker(pool):
    memory = LongTermMemory(pool)
    await consolidate(memory, extractor(EXTRACTED_1), session_id="S1", customer=HOA, channel="hotline",
                      on="2026-10-15", messages=CALL_1)
    blocker = (await memory.episodes.open_items("C001"))[0]["id"]
    done = {"facts": {}, "blockers": [], "resolved": [blocker], "open_questions": [],
            "summary": "Chồng đồng ý, chị Hoa đặt máy.", "outcome": "chot_don"}
    await consolidate(memory, extractor(done), session_id="S2", customer=HOA, channel="hotline",
                      on="2026-10-17", messages=[HumanMessage("Ông xã chị đồng ý rồi.")])
    brief = await build_brief(memory, HOA, "2026-10-18", load_btc_tools().TOOLS, started=time.perf_counter())
    assert brief["open_blockers"] == [] and brief["last_session"]["session_id"] == "S2"


async def test_extraction_failure_keeps_tool_events(pool):
    memory = LongTermMemory(pool)
    broken = GenericFakeChatModel(messages=iter([AIMessage("not json")]))
    assert await consolidate(memory, broken, session_id="S1", customer=HOA, channel="hotline", on="2026-10-15",
                             messages=CALL_1)
    episode = await memory.episodes.get("S1")
    assert episode["summary"] is None  # left for a later sweep
    assert [e["type"] for e in await memory.episodes.session_events("S1")] == ["product_advised", "price_quoted"]


def test_brief_block_only_for_the_confirmed_customer():
    brief = {"customer_id": "C001", "is_returning": True, "n_previous_sessions": 1, "must_not_ask": ["room_area_m2"],
             "last_session": {"date": "2026-10-15", "channel": "hotline", "summary": "Hỏi máy lọc.", "outcome": "hen_goi_lai"},
             "suggested_opening": "Dạ em chào chị Hoa ạ."}
    assert "Khách quay lại" in brief_block(brief, HOA)
    assert "diện tích phòng" in brief_block(brief, HOA)
    assert brief_block(brief, {**HOA, "status": "mismatch"}) == ""
    assert brief_block(brief, {**HOA, "customer_id": "C002"}) == ""
    assert brief_block({**brief, "is_returning": False}, HOA) == ""


async def test_call_agent_two_calls(pool):
    """start_call → respond → end_call, then call 2 sees the brief in the prompt; baseline sees nothing."""
    db = MemoryDB(checkpointer=InMemorySaver(), long_term_memory=LongTermMemory(pool))
    model = SeenModel(messages=iter([AIMessage("Dạ vâng ạ."), AIMessage("Dạ em chào chị Hoa ạ."),
                                     AIMessage("Dạ em chào chị ạ.")]))
    agent = CallAgent(db, model=model, decider=FakeDecider(), extractor=extractor(EXTRACTED_1))
    assert (await agent.start_call("S1", {"phone": "0984726714"}, "2026-10-15"))["is_returning"] is False
    await agent.respond("S1", "Ừ để chị hỏi ông xã rồi gọi lại em nhé.")
    assert await agent.end_call("S1")

    brief = await agent.start_call("S2", {"phone": "0984726714"}, "2026-10-17")
    assert brief["is_returning"] and brief["open_blockers"] == ["cần hỏi ý chồng"]
    await agent.respond("S2", "Alo, hôm trước chị có gọi hỏi máy lọc không khí đó em.")
    system = next(m for m in model.seen[-1] if isinstance(m, SystemMessage)).content
    assert "Khách quay lại" in system and "cần hỏi ý chồng" in system

    baseline = CallAgent(db, model=model, memory_enabled=False, decider=FakeDecider())
    assert await baseline.start_call("S3", {"phone": "0984726714"}, "2026-10-17") == {}
    await baseline.respond("S3", "Alo em ơi.")
    system = next(m for m in model.seen[-1] if isinstance(m, SystemMessage)).content
    assert "Khách quay lại" not in system
    assert not await baseline.end_call("S3")


def test_parse_drops_facts_with_the_wrong_shape():
    reply = {**EXTRACTED_1, "facts": {"address": "chị Hoa", "room_area_m2": "khoảng 25", "has_children": True,
                                      "honorific": "chị", "payment": "cod", "child_size": "M"}}
    assert _parse(json.dumps(reply, ensure_ascii=False), MemoryConfig(), set()).facts == {
        "has_children": "true", "honorific": "chị", "payment": "cod"}  # child_size: not a BTC slot name
    ok = {**EXTRACTED_1, "facts": {"address": "75 Trần Hưng Đạo, Ninh Kiều, Cần Thơ"}}
    assert _parse(json.dumps(ok, ensure_ascii=False), MemoryConfig(), set()).facts == {
        "address": "75 Trần Hưng Đạo, Ninh Kiều, Cần Thơ"}


def test_parse_keeps_quoted_skus_and_loose_budget():
    reply = {**EXTRACTED_1, "facts": {"budget_vnd": "~5000000"},
             "considering": [{"sku": "SKU-AP-Y", "reason": "có khóa trẻ em"}, {"sku": "SKU-NOPE"}, {"sku": "SKU-AP-Y"}]}
    out = _parse(json.dumps(reply, ensure_ascii=False), MemoryConfig(), set(), {"SKU-AP-X", "SKU-AP-Y"})
    assert out.facts == {"budget_vnd": "~5000000"}
    assert out.considering == [{"sku": "SKU-AP-Y", "reason": "có khóa trẻ em"}]


async def test_brief_puts_considered_product_first(pool):
    memory = LongTermMemory(pool)
    quote_x = {**QUOTE, "sku": "SKU-AP-X", "list_price_vnd": 4890000, "final_price_vnd": 4890000}
    call = [
        HumanMessage("Nhà chị có bé nhỏ, ngân sách tầm 5 triệu thôi em."),
        AIMessage("", tool_calls=[{"name": "pricing__get_quote", "args": {"sku": "SKU-AP-X"}, "id": "x"},
                                  {"name": "pricing__get_quote", "args": {"sku": "SKU-AP-Y"}, "id": "y"},
                                  {"name": "pricing__get_quote", "args": {"sku": "SKU-XM-4L"}, "id": "m"}]),
        ToolMessage(json.dumps(quote_x), tool_call_id="x"),
        ToolMessage(json.dumps(QUOTE), tool_call_id="y"),
        ToolMessage(json.dumps({**QUOTE, "sku": "SKU-XM-4L", "final_price_vnd": 2990000}), tool_call_id="m"),
        AIMessage("Tiết kiệm thì AirPure X, an toàn cho bé thì AirPure Y ạ."),
    ]
    reply = {**EXTRACTED_1, "facts": {"budget_vnd": "~5000000", "has_children": True},
             "considering": [{"sku": "SKU-AP-Y", "reason": "có khóa trẻ em, hợp nhà có bé"},
                             {"sku": "SKU-AP-X", "reason": "vừa ngân sách"}]}
    await consolidate(memory, extractor(reply), session_id="S1", customer=HOA, channel="hotline",
                      on="2026-10-15", messages=call)
    brief = await build_brief(memory, HOA, "2026-10-17", load_btc_tools().TOOLS, started=time.perf_counter())
    assert [(p["sku"], p["reason"]) for p in brief["products_advised"]] == [
        ("SKU-AP-Y", "có khóa trẻ em, hợp nhà có bé"), ("SKU-AP-X", "vừa ngân sách")]  # Xiaomi left out
    block = brief_block(brief, HOA)
    assert "khoảng 5.000.000đ (khách nói ước lượng" in block
    assert block.index("SKU-AP-Y") < block.index("SKU-AP-X")


async def test_shared_phone_gets_brief_once_the_speaker_is_confirmed(pool):
    """C034 Loan / C035 Dung share a phone: no brief at call start, Loan's brief right after she says who she is."""
    from core.identity.decide import Answer

    db = MemoryDB(checkpointer=InMemorySaver(), long_term_memory=LongTermMemory(pool))
    model = SeenModel(messages=iter([AIMessage("draft"), AIMessage("Dạ em chào cô Loan ạ.")]))
    agent = CallAgent(db, model=model, decider=FakeDecider({"speaker": Answer("A", 0.95)}))  # A = C034
    assert await agent.start_call("S1", {"phone": "0958421083"}, "2026-10-15") == {}
    assert await agent.respond("S1", "cô Loan đây em") == "Dạ em chào cô Loan ạ."
    state = (await agent.graph.aget_state({"configurable": {"thread_id": "S1"}})).values
    assert state["brief"]["customer_id"] == "C034" and state["brief"]["last_session"]["session_id"] == "S-OLD-3"
    first, final = (next(m for m in seen if isinstance(m, SystemMessage)).content for seen in model.seen)
    assert "Khách quay lại" not in first and "chờ con gái quyết" in final


OANH = {"status": "known", "customer_id": "C031", "provisional": False, "name": "Oanh", "honorific": "chị",
        "phone": "0985003703", "verified": True}


async def test_customer_back_after_8_months_gets_ttl_and_discontinued_warnings(pool):
    brief = await build_brief(LongTermMemory(pool), OANH, "2026-10-15", load_btc_tools().TOOLS,
                              started=time.perf_counter())
    assert brief["is_returning"] and brief["last_session"]["session_id"] == "S-OLD-1"
    warnings = " ".join(brief["stale_warnings"])
    assert "cách đây 240 ngày" in warnings  # 2026-02-17 → 2026-10-15, address TTL 180 days
    assert "SKU-AP-X-2024" in warnings and "SKU-AP-X" in warnings.replace("SKU-AP-X-2024", "")
    assert "address" not in brief["must_not_ask"]


async def test_customer_changing_their_mind_supersedes_the_old_value(pool):
    memory = LongTermMemory(pool)
    first = {**EXTRACTED_1, "facts": {"address": "12 ngõ 38 Hoàng Cầu, Đống Đa, Hà Nội"}}
    moved = {"facts": {"address": "45 Nguyễn Trãi, Thanh Xuân, Hà Nội"}, "blockers": [], "resolved": [],
             "open_questions": [], "summary": "Chị Hoa đổi địa chỉ giao hàng.", "outcome": "khac"}
    await consolidate(memory, extractor(first), session_id="S1", customer=HOA, channel="hotline",
                      on="2026-10-15", messages=CALL_1)
    await consolidate(memory, extractor(moved), session_id="S2", customer=HOA, channel="hotline",
                      on="2026-10-20", messages=[HumanMessage("Chị chuyển nhà rồi, giao về 45 Nguyễn Trãi nhé.")])
    brief = await build_brief(memory, HOA, "2026-10-21", load_btc_tools().TOOLS, started=time.perf_counter())
    assert brief["profile_facts"]["address"]["value"] == "45 Nguyễn Trãi, Thanh Xuân, Hà Nội"
    history = await memory.profile.history("C001", "address")
    assert len(history) == 2 and history[0]["superseded_by"] == history[1]["id"]


DELETE_CALL = [
    HumanMessage("Em xóa hết thông tin của chị đi nhé."),
    AIMessage("", tool_calls=[{"name": "privacy__delete_data", "args": {}, "id": "d1"}]),
    ToolMessage(json.dumps({"ok": True}), tool_call_id="d1"),
    AIMessage("Dạ hồ sơ của chị sẽ được xóa trong 72 giờ ạ."),
]


async def test_data_deletion_request_forgets_the_customer(pool):
    memory, tools = LongTermMemory(pool), load_btc_tools().TOOLS
    await consolidate(memory, extractor(EXTRACTED_1), session_id="S1", customer=OANH, channel="hotline",
                      on="2026-10-15", messages=CALL_1)
    assert await consolidate(memory, extractor(EXTRACTED_1), session_id="S2", customer=OANH, channel="hotline",
                             on="2026-10-16", messages=DELETE_CALL)
    assert await memory.episodes.recent("C031") == [] and await memory.profile.current("C031", "2026-10-16") == []
    assert await memory.forgotten_on("C031") == "2026-10-16"
    brief = await build_brief(memory, OANH, "2026-10-17", tools, started=time.perf_counter())
    assert not brief["is_returning"] and brief["orders"] == [] and brief["stale_warnings"] == []
    assert brief_block(brief, OANH) == ""


# --- consolidate v2: turn notes → writes, outcome from tools, blocker dedupe -----------------------------

ORDER_CALL = [
    HumanMessage("Lên đơn AirPure Y màu đen đi em, giao về [ADDRESS_1]."),
    AIMessage("", tool_calls=[{"name": "pricing__get_quote", "args": {"sku": "SKU-AP-Y"}, "id": "q1"}]),
    ToolMessage(json.dumps(QUOTE), tool_call_id="q1"),
    AIMessage("", tool_calls=[{"name": "order__create", "args": {"sku": "SKU-AP-Y", "price_vnd": 5200000,
                                                                 "address": "[ADDRESS_1]"}, "id": "o1"}]),
    ToolMessage(json.dumps({"order_id": "OD600001", "status": "created", "total_vnd": 5200000}), tool_call_id="o1"),
    AIMessage("Dạ đã lên đơn OD600001 ạ."),
    HumanMessage("À thôi chị lấy màu trắng nhé."),
    AIMessage("Dạ em đổi sang màu trắng ạ."),
]
NOTES = {"1": {"facts": {"color": "đen", "address": "[ADDRESS_1]"}}, "2": {"facts": {"color": "trắng"}}}
VAULT = {"[ADDRESS_1]": "12 ngõ 38 Hoàng Cầu, Đống Đa, Hà Nội"}


async def test_turn_notes_become_writes_with_supersede_inside_the_call(pool):
    memory = LongTermMemory(pool)
    said = {**EXTRACTED_1, "facts": {"room_area_m2": 25, "color": "đỏ"}, "outcome": "hen_goi_lai"}  # model is wrong twice
    result = await consolidate(memory, extractor(said), session_id="S1", customer=HOA, channel="hotline",
                               on="2026-10-15", messages=ORDER_CALL, turn_notes=NOTES, vault=VAULT)
    assert result and result.written and result.outcome == "chot_don"  # order.create wins over the model's outcome
    by_key = {}
    for w in result.writes:
        by_key.setdefault(w["key"], []).append((w["op"], w["value"], w["source"]))
    assert by_key["color"] == [("set", "đen", "S1#turn1"), ("supersede", "trắng", "S1#turn2")]
    assert by_key["address"] == [("set", VAULT["[ADDRESS_1]"], "S1#turn1")]  # real address in memory_writes (BTC memory_expectation)
    assert by_key["room_area_m2"] == [("set", "25", "S1#end")]  # model fact kept for slots the notes did not cover
    assert by_key["order_id"] == [("set", "OD600001", "S1#turn1")]
    assert by_key["product_advised"] == [("set", "SKU-AP-Y", "S1#turn1")]
    assert all(w["customer_id"] == "C001" for w in result.writes)
    facts = {f["key"]: f["value"] for f in await memory.profile.current("C001", "2026-10-15")}
    assert facts["color"] == "trắng" and facts["address"] == VAULT["[ADDRESS_1]"]  # real address in the store
    assert [h["value"] for h in await memory.profile.history("C001", "color")] == ["trắng"]  # one row, no junk


async def test_value_from_an_earlier_call_is_superseded_with_previous(pool):
    memory = LongTermMemory(pool)
    await consolidate(memory, extractor(EXTRACTED_1), session_id="S1", customer=HOA, channel="hotline",
                      on="2026-10-15", messages=CALL_1, turn_notes={"1": {"facts": {"color": "đen"}}})
    result = await consolidate(memory, extractor({**EXTRACTED_1, "facts": {}, "blockers": []}), session_id="S2",
                               customer=HOA, channel="hotline", on="2026-10-17",
                               messages=[HumanMessage("Chị đổi sang trắng.")], turn_notes={"1": {"facts": {"color": "trắng"}}})
    write = next(w for w in result.writes if w["key"] == "color")
    assert (write["op"], write["value"], write["previous"], write["source"]) == ("supersede", "trắng", "đen", "S2#turn1")


async def test_same_blocker_is_not_raised_twice_and_delete_is_a_write(pool):
    memory = LongTermMemory(pool)
    first = await consolidate(memory, extractor(EXTRACTED_1), session_id="S1", customer=HOA, channel="hotline",
                              on="2026-10-15", messages=CALL_1)
    assert ("set", "cần hỏi ý chồng") in [(w["op"], w["value"]) for w in first.writes if w["key"] == "blocker"]
    again = {**EXTRACTED_1, "facts": {}, "blockers": ["Cần hỏi ý chồng đã"]}
    second = await consolidate(memory, extractor(again), session_id="S2", customer=HOA, channel="hotline",
                               on="2026-10-16", messages=[HumanMessage("Chị vẫn chưa hỏi được anh.")])
    assert not [w for w in second.writes if w["key"] == "blocker"]
    assert len(await memory.episodes.open_items("C001")) == 1

    deleted = await consolidate(memory, extractor(), session_id="S3", customer=HOA, channel="hotline",
                                on="2026-10-17", messages=DELETE_CALL)
    assert deleted.deleted and deleted.writes == [
        {"key": "*", "value": None, "op": "delete", "source": "S3#turn1", "customer_id": "C001"}]


async def test_call_facts_are_carried_into_the_next_brief(pool):
    memory = LongTermMemory(pool)
    notes = {"2": {"facts": {"competitor_price_vnd": "4590000", "objection": "dat_qua"}},
             "3": {"facts": {"variant_sku": "SKU-SN-CAS-39-DEN", "objection": "dat_qua"}}}
    result = await consolidate(memory, extractor({**EXTRACTED_1, "facts": {}, "blockers": []}), session_id="S1",
                               customer=HOA, channel="hotline", on="2026-10-15", messages=CALL_1, turn_notes=notes)
    writes = {(w["key"], w["value"], w["source"]) for w in result.writes if w["key"] in ("competitor_price_vnd", "objection", "variant_sku")}
    assert writes == {("competitor_price_vnd", 4590000, "S1#turn2"), ("objection", "dat_qua", "S1#turn2"),
                      ("variant_sku", "SKU-SN-CAS-39-DEN", "S1#turn3")}  # objection repeated in turn 3: written once
    kinds = [e["type"] for e in await memory.episodes.session_events("S1")]
    assert kinds.count("competitor_price") == 1 and kinds.count("fact_stated") == 2
    assert not [f for f in await memory.profile.current("C001", "2026-10-15") if f["key"] == "objection"]  # not profile

    brief = await build_brief(memory, HOA, "2026-10-18", load_btc_tools().TOOLS, started=time.perf_counter())
    assert brief["call_facts"]["competitor_price_vnd"]["value"] == 4590000
    assert brief["call_facts"]["variant_sku"]["value"] == "SKU-SN-CAS-39-DEN"
    assert {"competitor_price_vnd", "objection", "variant_sku"} <= set(brief["must_not_ask"])
    block = brief_block(brief, HOA)
    assert "giá bên khác khách nêu 4.590.000đ" in block and "chê đắt" in block and "SKU-SN-CAS-39-DEN" in block


async def test_a_caller_not_in_the_crm_is_remembered_by_the_phone_they_called_from(pool):
    """dev91 J090: a new customer's call 1 wrote nothing (fresh provisional id), so call 2 started from zero."""
    memory, tools = LongTermMemory(pool), load_btc_tools().TOOLS
    new = {"status": "unknown", "customer_id": "N-first", "provisional": True, "name": None, "honorific": None,
           "phone": "0909000111", "verified": False, "source": "phone"}
    assert await consolidate(memory, extractor(EXTRACTED_1), session_id="S1", customer=new, channel="hotline",
                             on="2026-10-15", messages=CALL_1)
    assert await memory.new_customer_id("0909000111") == "N-first"
    # next call: a new provisional id from resolve, mapped back to the first one
    again = {**new, "customer_id": "N-second"}
    assert await memory.register_new_customer(again["phone"], again["customer_id"], "2026-10-17") == "N-first"
    brief = await build_brief(memory, {**new, "status": "known", "provisional": False}, "2026-10-17", tools,
                              started=time.perf_counter())
    assert brief["n_previous_sessions"] == 1 and brief["products_advised"][0]["sku"] == "SKU-AP-Y"
    typed = {**new, "customer_id": "N-typed", "phone": "0909000222", "source": "customer_said"}  # typed, not caller ID
    assert not await consolidate(memory, extractor(EXTRACTED_1), session_id="S2", customer=typed, channel="hotline",
                                 on="2026-10-15", messages=CALL_1)


def test_a_phone_is_not_a_valid_address_fact():
    from core.memory.consolidate import VALID

    assert not VALID["address"]("[PHONE_1]") and not VALID["address"]("0982 141 621")
    assert VALID["address"]("[ADDRESS_1]") and VALID["address"]("88 Cách Mạng Tháng 8, phường 6, quận 3")


async def test_a_new_fanpage_customer_is_remembered_under_the_channel_identity(pool):
    """J084: a new customer asks on Fanpage (channel identity, no phone yet); the call still writes memory."""
    memory = LongTermMemory(pool)
    new = {"status": "unknown", "customer_id": "N-fb", "provisional": True, "name": None, "honorific": None,
           "phone": None, "verified": False, "source": "fb_id"}
    result = await consolidate(memory, extractor(EXTRACTED_1), session_id="S1", customer=new, channel="chat_fanpage",
                               on="2026-10-17", messages=CALL_1)
    assert result.writes and {w["customer_id"] for w in result.writes} == {"N-fb"}
    assert [f for f in await memory.profile.current("N-fb", "2026-10-17") if f["key"] == "room_area_m2"]
    # the phone never typed: nothing to map a later call from, and no row keyed by None
    assert not [w for w in result.writes if w["key"] == "*"]


def test_decision_maker_must_be_another_person():
    assert all(VALID["decision_maker"](v) for v in ("chồng", "mẹ em", "cần hỏi ý chồng", "sếp"))
    assert not any(VALID["decision_maker"](v) for v in ("true", "false", "chị Dung", "anh"))


def _stable(brief: dict) -> dict:
    return {k: v for k, v in brief.items() if k not in ("latency_ms", "generated_at")}


async def test_reset_returns_crm_customer_to_btc_seed(pool):
    """Test console reset: after a call wrote memory (and even after a QT-06 deletion), the brief equals the one of a
    customer that has never called us: only the CRM seed history, nothing the agent wrote."""
    memory, tools = LongTermMemory(pool), load_btc_tools().TOOLS
    pristine = _stable(await build_brief(memory, OANH, "2026-10-17", tools, started=time.perf_counter()))
    assert pristine["n_previous_sessions"] > 0 and pristine["open_blockers"] == []  # C031 has a seed session

    await consolidate(memory, extractor(EXTRACTED_1), session_id="S1", customer=OANH, channel="hotline",
                      on="2026-10-15", messages=CALL_1)
    dirty = _stable(await build_brief(memory, OANH, "2026-10-17", tools, started=time.perf_counter()))
    assert dirty != pristine and dirty["open_blockers"] == ["cần hỏi ý chồng"]

    assert await memory.reset(["C031"]) == {"facts": 3, "calls": 1}
    assert _stable(await build_brief(memory, OANH, "2026-10-17", tools, started=time.perf_counter())) == pristine

    await memory.forget("C031", "2026-10-16")  # QT-06: the seed history is hidden too
    assert (await build_brief(memory, OANH, "2026-10-17", tools, started=time.perf_counter()))["n_previous_sessions"] == 0
    await memory.reset(["C031"])
    assert _stable(await build_brief(memory, OANH, "2026-10-17", tools, started=time.perf_counter())) == pristine


async def test_call_brief_matches_btc_schema(pool):
    """BTC `schemas/call_brief.schema.json` (required fields and types), for a returning and a first-time caller."""
    schema = json.loads(Path("BTC-Data-Vong1-TEAMS/schemas/call_brief.schema.json").read_text(encoding="utf-8"))
    memory, tools = LongTermMemory(pool), load_btc_tools().TOOLS
    await consolidate(memory, extractor(EXTRACTED_1), session_id="S1", customer=OANH, channel="hotline",
                      on="2026-10-15", messages=CALL_1)
    newcomer = {**OANH, "customer_id": "C-NEW", "phone": "0900000001", "name": None, "honorific": None}
    for customer in (OANH, newcomer):
        brief = await build_brief(memory, customer, "2026-10-17", tools, started=time.perf_counter())
        errors = jsonschema.Draft202012Validator(schema).iter_errors(brief)
        assert [f"{list(e.absolute_path)}: {e.message}" for e in errors] == []
