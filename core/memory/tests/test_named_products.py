"""E11: a product the customer named but nobody quoted is still remembered and stays the call's product."""
from __future__ import annotations

import json

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from core.agent.observe import focus_sku_of
from core.memory.brief import _focus
from core.memory.variants import is_accessory, named_products


def test_named_products_reads_names_codes_and_skips_accessories():
    assert named_products("Em ơi, cái AirPure Mini này lọc bụi mịn đc ko") == ["SKU-AP-MINI"]
    assert named_products("hôm trước chị hỏi cái AirPure Pro đó") == ["SKU-AP-PRO"]  # not its filter
    assert "SKU-AP-FLT-P" in named_products("chi phí màng lọc AirPure Pro")
    assert named_products("con F-409 còn hông") == ["SKU-FAN-DC1"]
    assert named_products("giày RunLite 2 Pro size 41") == ["SKU-SN-RUN2"]
    assert named_products("chị hỏi máy lọc không khí đó") == []
    assert is_accessory("SKU-AP-FLT-X") and not is_accessory("SKU-AP-MINI")


def test_brief_keeps_a_named_product_that_was_never_quoted():
    advised = [{"type": "product_advised", "source": "rule", "session_id": "s1",
                "payload": {"sku": "SKU-AP-MINI", "reason": "khách hỏi đúng tên mẫu, chưa báo giá", "rank": 1}}]
    focus = _focus([], advised)
    assert [q["sku"] for q, _ in focus] == ["SKU-AP-MINI"] and focus[0][0]["price_quoted_vnd"] is None


def test_call_product_is_the_brief_product_not_the_filter_quoted_today():
    quote = {"sku": "SKU-AP-FLT-X", "final_price_vnd": 690000, "list_price_vnd": 690000}
    messages = [HumanMessage("Em ơi, hôm trước chị hỏi cái máy lọc đó. Màng lọc thay hết bn tiền em?"),
                AIMessage("", tool_calls=[{"id": "1", "name": "pricing__get_quote", "args": {"sku": "SKU-AP-FLT-X"}}]),
                ToolMessage(json.dumps(quote), tool_call_id="1", name="pricing__get_quote")]
    brief = {"products_advised": [{"sku": "SKU-AP-MINI"}]}
    assert focus_sku_of(messages, brief) == "SKU-AP-MINI"
    assert focus_sku_of(messages, None) == "SKU-AP-FLT-X"  # nothing else known: the quoted one


def test_variant_match_accepts_int_sizes_from_the_catalog():
    """E17: shoe sizes are ints in products.json; consolidate crashed on them and the call was never remembered."""
    from core.memory import variants

    assert variants.matches("SKU-SN-RUN2-38-DEN", 38, "Đen")
    assert variants.matches("SKU-SN-RUN2-38-DEN", "38", None)
    assert not variants.matches("SKU-SN-RUN2-38-DEN", 39, None)


async def test_named_product_without_quote_reaches_the_next_brief(pool):
    """E11 end to end on Postgres: advised from the docs, never quoted → call 2's brief still has the product."""
    import time

    from langchain_core.language_models.fake_chat_models import GenericFakeChatModel

    from core.agent.tools import load_btc_tools
    from core.memory import LongTermMemory
    from core.memory.brief import build_brief
    from core.memory.consolidate import consolidate

    lan = {"status": "known", "customer_id": "C003", "provisional": False, "name": "Lan", "honorific": "chị",
           "phone": "0901000003", "verified": True}
    extracted = {"facts": {}, "blockers": [], "resolved": [], "open_questions": [], "considering": [],
                 "summary": "Chị Lan hỏi AirPure Mini, hẹn gọi lại.", "outcome": "hen_goi_lai"}
    memory = LongTermMemory(pool)
    call = [HumanMessage("Em ơi, cái AirPure Mini này lọc bụi mịn đc ko, phòng 10m2 có ổn ko?"),
            AIMessage("Dạ AirPure Mini lọc bụi mịn PM2.5, hợp phòng dưới 12m² ạ.")]
    result = await consolidate(memory, GenericFakeChatModel(messages=iter([AIMessage(json.dumps(extracted))])),
                               session_id="S1", customer=lan, channel="hotline", on="2026-10-15", messages=call)
    assert ("product_advised", "SKU-AP-MINI") in {(w["key"], w["value"]) for w in result.writes}
    brief = await build_brief(memory, lan, "2026-10-17", load_btc_tools().TOOLS, started=time.perf_counter())
    assert [p["sku"] for p in brief["products_advised"]] == ["SKU-AP-MINI"]
    assert brief["products_advised"][0]["price_quoted_vnd"] is None
