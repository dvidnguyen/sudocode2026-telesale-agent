"""A customer changes size / colour after a variant was quoted: memory keeps one chosen variant (real Postgres)."""

from __future__ import annotations

import json
import time

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from core.agent.tools import load_btc_tools
from core.memory import LongTermMemory, variants
from core.memory.brief import build_brief
from core.memory.consolidate import consolidate

KHOA = {"status": "known", "customer_id": "C012", "provisional": False, "name": "Khoa", "honorific": "anh",
        "phone": "0912345678", "verified": True}
EXTRACTED = {"facts": {}, "blockers": [], "resolved": [], "open_questions": [],
             "summary": "Anh Khoa hỏi áo khoác gió, chọn lại size và màu, hẹn cuối tháng.", "outcome": "hen_goi_lai"}


def extractor() -> GenericFakeChatModel:
    return GenericFakeChatModel(messages=iter([AIMessage(json.dumps(EXTRACTED, ensure_ascii=False))]))


def quote_call(sku: str, *later: tuple[str, str]) -> list:
    """Turn 1 quotes `sku`; each later (customer, agent) pair is one more turn without tools."""
    tools = load_btc_tools().TOOLS
    msgs = [HumanMessage("Áo khoác gió Windbreak size M màu đen giá bao nhiêu em?"),
            AIMessage("", tool_calls=[{"name": "pricing__get_quote", "args": {"sku": sku}, "id": "q1"}]),
            ToolMessage(json.dumps(tools["pricing.get_quote"](sku=sku, on="2026-10-15")), tool_call_id="q1"),
            AIMessage("Dạ áo giá 690.000đ ạ.")]
    for customer, agent in later:
        msgs += [HumanMessage(customer), AIMessage(agent)]
    return msgs


def test_resolve_finds_the_variant_for_a_size_and_colour():
    assert variants.resolve("SKU-JK-WND-M-DEN", "L", "be") == "SKU-JK-WND-L-BE"
    assert variants.resolve("SKU-JK-WND-M-DEN", None, "Be") == "SKU-JK-WND-M-BE"  # missing size kept from the SKU
    assert variants.matches("SKU-JK-WND-M-DEN", "m", "Đen") and not variants.matches("SKU-JK-WND-M-DEN", "L", None)
    assert variants.resolve("SKU-AP-X", "L", "be") is None  # not a variant product
    assert variants.resolve("SKU-JK-WND-M-DEN", "L", "tím") is None  # no such variant in the catalog


async def test_change_after_the_quote_supersedes_the_variant_and_the_brief_shows_the_choice(pool):
    memory = LongTermMemory(pool)
    call = quote_call("SKU-JK-WND-M-DEN", ("Màu đen hơi tối, có be không? Size M sợ chật.", "Dạ có be ạ."),
                      ("Thôi lấy cho anh size L màu be nhé, cuối tháng anh gọi lại.", "Dạ em ghi nhận ạ."))
    notes = {"1": {"facts": {"variant_sku": "SKU-JK-WND-M-DEN", "size": "M", "color": "đen"}},
             "3": {"facts": {"size": "L", "color": "be"}}}
    result = await consolidate(memory, extractor(), session_id="S1", customer=KHOA, channel="hotline",
                               on="2026-10-15", messages=call, turn_notes=notes)
    variant = [(w["op"], w["value"], w.get("previous"), w["source"]) for w in result.writes if w["key"] == "variant_sku"]
    assert variant == [("set", "SKU-JK-WND-M-DEN", None, "S1#turn1"),
                       ("supersede", "SKU-JK-WND-L-BE", "SKU-JK-WND-M-DEN", "S1#turn3")]

    brief = await build_brief(memory, KHOA, "2026-10-30", load_btc_tools().TOOLS, started=time.perf_counter())
    product = brief["products_advised"][0]
    assert product["sku"] == "SKU-JK-WND-L-BE" and product["quoted_sku"] == "SKU-JK-WND-M-DEN"
    assert "size L màu be" in product["name"] and "size L màu be" in brief["suggested_opening"]
    assert brief["call_facts"]["variant_sku"]["value"] == "SKU-JK-WND-L-BE"
    assert brief["profile_facts"]["size"]["value"] == "L" and brief["profile_facts"]["color"]["value"] == "be"


async def test_no_extra_write_when_the_agent_quoted_the_new_choice(pool):
    memory = LongTermMemory(pool)
    tools = load_btc_tools().TOOLS
    call = quote_call("SKU-JK-WND-M-DEN", ("Lấy size L màu be nhé.", "Dạ em báo giá ạ."))
    call += [AIMessage("", tool_calls=[{"name": "pricing__get_quote", "args": {"sku": "SKU-JK-WND-L-BE"}, "id": "q2"}]),
             ToolMessage(json.dumps(tools["pricing.get_quote"](sku="SKU-JK-WND-L-BE", on="2026-10-15")), tool_call_id="q2"),
             AIMessage("Dạ size L màu be giá 690.000đ ạ.")]
    notes = {"2": {"facts": {"size": "L", "color": "be"}}}
    result = await consolidate(memory, extractor(), session_id="S1", customer=KHOA, channel="hotline",
                               on="2026-10-15", messages=call, turn_notes=notes)
    assert not [w for w in result.writes if w["key"] == "variant_sku"]  # the L be quote is already the latest variant
    brief = await build_brief(memory, KHOA, "2026-10-30", load_btc_tools().TOOLS, started=time.perf_counter())
    assert brief["products_advised"][0]["sku"] in ("SKU-JK-WND-L-BE", "SKU-JK-WND-M-DEN")
    assert "quoted_sku" not in brief["products_advised"][0]


async def test_unknown_colour_leaves_the_variant_and_keeps_the_profile_choice(pool):
    memory = LongTermMemory(pool)
    call = quote_call("SKU-JK-WND-M-DEN", ("Có màu tím không em? Anh lấy tím.", "Dạ mẫu này chưa có màu tím ạ."))
    result = await consolidate(memory, extractor(), session_id="S1", customer=KHOA, channel="hotline",
                               on="2026-10-15", messages=call, turn_notes={"2": {"facts": {"color": "tím"}}})
    assert not [w for w in result.writes if w["key"] == "variant_sku"]
    facts = {f["key"]: f["value"] for f in await memory.profile.current("C012", "2026-10-15")}
    assert facts["color"] == "tím"
