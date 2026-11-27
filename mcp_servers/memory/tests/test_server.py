"""mcp-memory through the in-memory transport on a throwaway Postgres schema (fixture `schema_uri`)."""

from __future__ import annotations

import json
import time

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from core.btc.mock_tools import load_btc_tools
from core.mcp.client import MCPClient
from core.mcp.proxies import MemoryProxy
from core.memory.brief import build_brief
from core.memory.consolidate import extract_call, extracted_to_dict
from core.memory.tests.conftest import pool, schema_uri  # noqa: F401 (fixtures)
from mcp_servers.memory.server import build_server

HOA = {"status": "known", "customer_id": "C001", "provisional": False, "name": "Hoa", "honorific": "chị",
       "phone": "0984726714", "verified": True}
QUOTE = {"sku": "SKU-AP-Y", "list_price_vnd": 5200000, "final_price_vnd": 5200000, "applied_promos": [
    {"promo_code": "GIFT-FILTER", "type": "gift", "discount_vnd": 0, "gift_sku": "SKU-AP-FLT-X"}]}
CALL_1 = [
    HumanMessage("Alo, chị muốn hỏi máy lọc không khí cho phòng ngủ khoảng 25 mét vuông."),
    AIMessage("", tool_calls=[{"name": "pricing__get_quote", "args": {"sku": "SKU-AP-Y"}, "id": "q1"}]),
    ToolMessage(json.dumps(QUOTE), tool_call_id="q1"),
    AIMessage("Dạ máy AirPure Y giá 5.200.000đ, tặng màng lọc ạ."),
    HumanMessage("Ừ để chị hỏi ông xã rồi gọi lại em nhé, giao về [ADDRESS_1]."),
    AIMessage("Dạ vâng ạ."),
]
EXTRACTED = {"facts": {}, "considering": [{"sku": "SKU-AP-Y", "reason": "hợp phòng 25m²"}],
             "blockers": ["cần hỏi ý chồng"], "resolved": [], "open_questions": [],
             "summary": "Chị Hoa hỏi máy lọc cho phòng 25m2, báo AirPure Y 5.200.000đ.", "outcome": "hen_goi_lai"}
NOTES = {"1": {"facts": {"room_area_m2": "25"}}, "2": {"facts": {"address": "[ADDRESS_1]"}}}
VAULT = {"[PHONE_1]": "0912345678", "[ADDRESS_1]": "12 ngõ 38 Hoàng Cầu, Đống Đa, Hà Nội"}


@pytest.fixture
def client(schema_uri):  # noqa: F811
    with MCPClient({"memory": build_server(uri=schema_uri)}, timeout_s=30) as c:
        yield c


async def write_call(memory: MemoryProxy, **call):
    """What `CallAgent.end_call` does: extract on the harness side (fake extractor), then write on the server."""
    extractor = GenericFakeChatModel(messages=iter([AIMessage(json.dumps(EXTRACTED, ensure_ascii=False))]))
    extracted = await extract_call(memory, extractor, session_id=call["session_id"], customer=call["customer"],
                                   messages=call["messages"])
    return await memory.consolidate(**call, extracted=extracted_to_dict(extracted))


async def test_tool_list_marks_reads_and_writes(client):
    tools = {t["name"]: t["read_only"] for t in await client.list_tools("memory")}
    assert {n for n, ro in tools.items() if ro} == {
        "memory__profile", "memory__profile_history", "memory__episodes", "memory__episode", "memory__events",
        "memory__open_items", "memory__timeline", "memory__forgotten_on", "memory__search", "memory__brief",
            "memory__new_customer"}
    assert {n for n, ro in tools.items() if not ro} == {"memory__consolidate", "memory__forget", "memory__reset"}


async def test_consolidate_then_brief_through_the_proxy(client):
    memory = MemoryProxy(client)
    result = await write_call(memory, session_id="S1", customer=HOA, channel="hotline", on="2026-10-15",
                              messages=CALL_1, turn_notes=NOTES, vault=VAULT)
    assert result.written and result.outcome == "hen_goi_lai"
    assert result.open_questions_status == "valid" and result.open_questions == []
    assert {w["key"] for w in result.writes} >= {"room_area_m2", "address", "product_advised", "price_quoted_vnd", "blocker"}
    assert next(w for w in result.writes if w["key"] == "address")["value"] == VAULT["[ADDRESS_1]"]  # real address reported

    facts = {f["key"]: f["value"] for f in await memory.profile.current("C001", "2026-10-15")}
    assert facts["address"] == VAULT["[ADDRESS_1]"] and facts["room_area_m2"] == "25"  # real address stored
    assert (await memory.episodes.get("S1"))["outcome"] == "hen_goi_lai"
    assert [e["type"] for e in await memory.episodes.session_events("S1")][:2] == ["product_advised", "price_quoted"]

    brief = await build_brief(memory, HOA, "2026-10-17", load_btc_tools().TOOLS, started=time.perf_counter())
    assert brief["is_returning"] and brief["n_previous_sessions"] == 1
    assert brief["products_advised"][0]["sku"] == "SKU-AP-Y" and brief["open_blockers"] == ["cần hỏi ý chồng"]
    assert {"room_area_m2", "address", "product_advised"} <= set(brief["must_not_ask"])

    pre = await memory.brief("C001", "2026-10-17", name="Hoa", honorific="chị")
    assert pre["freshness_checked"] is False and pre["latency_ms"] >= 0
    assert pre["products_advised"][0] == {"sku": "SKU-AP-Y", "reason": "hợp phòng 25m²", "price_quoted_vnd": 5200000,
                                          "promo_code": "GIFT-FILTER", "quoted_on": "2026-10-15"}
    assert pre["open_blockers"] == ["cần hỏi ý chồng"] and pre["must_not_ask"] == brief["must_not_ask"]
    assert pre["suggested_opening"].startswith("Dạ em chào chị Hoa ạ. Hôm 15/10")
    assert set(brief) - set(pre) == {"customer_phone"} and "price_today_vnd" not in pre["products_advised"][0]

    hits = await memory.search("C001", "máy lọc AirPure")
    assert hits and hits[0]["session_id"] == "S1"
    assert not await write_call(memory, session_id="S1", customer=HOA, channel="hotline", on="2026-10-15",
                                messages=CALL_1)  # already written
    assert (await memory.reset(["C001"]))["calls"] == 1  # test console reset through the proxy
    assert await memory.profile.current("C001", "2026-10-15") == [] and await memory.episodes.get("S1") is None


async def test_forget_removes_everything_and_marks_the_date(client):
    memory = MemoryProxy(client)
    await write_call(memory, session_id="S1", customer=HOA, channel="hotline", on="2026-10-15", messages=CALL_1)
    await memory.forget("C001", "2026-10-16")
    assert await memory.episodes.recent("C001") == [] and await memory.profile.current("C001", "2026-10-16") == []
    assert await memory.forgotten_on("C001") == "2026-10-16"


async def test_forget_one_key_keeps_the_rest(client):
    """The Customers page deletes one fact (QT-06) without marking the whole customer deleted."""
    memory = MemoryProxy(client)
    await write_call(memory, session_id="S1", customer=HOA, channel="hotline", on="2026-10-15", messages=CALL_1,
                     turn_notes=NOTES, vault=VAULT)
    assert await memory.forget("C001", "2026-10-16", "address") >= 1
    keys = {f["key"] for f in await memory.profile.current("C001", "2026-10-16")}
    assert "address" not in keys and "room_area_m2" in keys
    assert await memory.episodes.get("S1") is not None and await memory.forgotten_on("C001") is None


async def test_server_writes_without_a_model_and_keeps_the_episode_open(client):
    """No `extracted` (an old queued call): events and turn-note facts are written, no LLM runs on the server,
    the episode stays open for `core.memory.sweep`."""
    memory = MemoryProxy(client)
    result = await memory.consolidate(session_id="S9", customer=HOA, channel="hotline", on="2026-10-15",
                                      messages=CALL_1, turn_notes=NOTES, vault=VAULT)
    assert result.written and not result.summary_ok and result.usage is None
    assert (await memory.episodes.get("S9"))["summary"] is None
    facts = {f["key"]: f["value"] for f in await memory.profile.current("C001", "2026-10-15")}
    assert facts["room_area_m2"] == "25"
