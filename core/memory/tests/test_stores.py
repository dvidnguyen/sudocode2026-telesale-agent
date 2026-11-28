import asyncio

import pytest

from core.memory.episodic.store import EpisodeStore
from core.memory.profile.store import ProfileStore

# `pool` fixture (Postgres, one schema per test) is in conftest.py.


# --- profile ---


async def test_profile_rejects_unknown_key(pool):
    with pytest.raises(ValueError):
        await ProfileStore(pool).set("C001", "favorite_food", "phở", "2026-01-10")


async def test_profile_same_value_is_noop(pool):
    store = ProfileStore(pool)
    a = await store.set("C001", "honorific", "anh", "2026-01-10")
    b = await store.set("C001", "honorific", "anh", "2026-02-10")
    assert a == b
    assert len(await store.history("C001", "honorific")) == 1


async def test_profile_same_value_again_restarts_ttl_and_keeps_provenance(pool):
    store = ProfileStore(pool)
    await store.set("C001", "address", "Q.7", "2026-01-10", session_id="S001", source="turn", turn=3)
    assert (await store.current("C001", "2026-10-15"))[0]["stale"]
    await store.set("C001", "address", "Q.7", "2026-10-15", session_id="S009", source="llm")
    fact = (await store.current("C001", "2026-10-15"))[0]
    assert not fact["stale"]
    assert (fact["observed_at"], fact["source_session_id"], fact["source"], fact["source_turn"]) == \
        ("2026-10-15", "S009", "llm", None)
    await store.set("C001", "address", "Q.7", "2026-03-01", session_id="S002")  # older call replayed: no change
    assert (await store.current("C001", "2026-10-15"))[0]["source_session_id"] == "S009"


async def test_profile_new_value_supersedes_old(pool):
    store = ProfileStore(pool)
    old = await store.set("C001", "address", "Q.7", "2026-01-10", session_id="S001")
    new = await store.set("C001", "address", "Thủ Đức", "2026-09-02", session_id="S005")

    history = await store.history("C001", "address")
    assert [h["value"] for h in history] == ["Q.7", "Thủ Đức"]
    assert history[0]["superseded_by"] == new and history[1]["superseded_by"] is None

    current = await store.current("C001", "2026-09-02")
    assert [(f["key"], f["value"]) for f in current] == [("address", "Thủ Đức")]
    assert old != new


async def test_profile_ttl_marks_stale(pool):
    store = ProfileStore(pool)
    await store.set("C001", "address", "Q.7", "2026-01-01")
    await store.set("C001", "honorific", "anh", "2026-01-01")

    facts = {f["key"]: f for f in await store.current("C001", "2026-09-01")}
    assert facts["address"]["stale"] is True  # 243 days > 180
    assert facts["honorific"]["stale"] is False  # no TTL
    assert facts["address"]["age_days"] == 243


async def test_profile_hides_facts_after_call_date(pool):
    store = ProfileStore(pool)
    await store.set("C001", "address", "Q.7", "2026-05-01")
    assert await store.current("C001", "2026-04-01") == []


async def test_profile_forget(pool):
    store = ProfileStore(pool)
    await store.set("C001", "address", "Q.7", "2026-01-10")
    await store.set("C001", "address", "Thủ Đức", "2026-02-10")
    await store.set("C001", "honorific", "chị", "2026-01-10")
    await store.set("C002", "honorific", "anh", "2026-01-10")

    assert await store.forget("C001", "address") == 2
    assert await store.forget("C001") == 1
    assert len(await store.current("C002", "2026-03-01")) == 1



async def test_profile_concurrent_writes_keep_one_current_value(pool):
    store = ProfileStore(pool)
    values = [f"Địa chỉ {i}" for i in range(10)]
    await asyncio.gather(*[store.set("C001", "address", v, "2026-10-15") for v in values])
    history = await store.history("C001", "address")
    assert len(history) == 10
    assert sum(h["superseded_by"] is None for h in history) == 1

# --- episodic ---


async def test_episode_validates_channel_and_outcome(pool):
    store = EpisodeStore(pool)
    with pytest.raises(ValueError):
        await store.open("S001", "C001", "zalo", "2026-01-10")
    await store.open("S001", "C001", "zalo_oa", "2026-01-10")
    with pytest.raises(ValueError):
        await store.close("S001", "tóm tắt", "done")
    assert await store.close("S001", "tóm tắt", "hen_goi_lai") is True
    assert (await store.recent("C001"))[0]["outcome"] == "hen_goi_lai"


async def test_episode_open_twice_is_noop(pool):
    store = EpisodeStore(pool)
    await store.open("S001", "C001", "hotline", "2026-01-10")
    await store.open("S001", "C001", "hotline", "2026-01-10")
    assert len(await store.recent("C001")) == 1


async def test_event_needs_open_episode_and_known_type(pool):
    store = EpisodeStore(pool)
    with pytest.raises(ValueError):
        await store.add_event("S001", "price_quoted", {}, source="tool")
    await store.open("S001", "C001", "hotline", "2026-01-10")
    with pytest.raises(ValueError):
        await store.add_event("S001", "something_else", {}, source="tool")
    with pytest.raises(ValueError):
        await store.add_event("S001", "price_quoted", {}, source="guess")


async def test_event_copies_episode_fields_and_strips_internal(pool):
    store = EpisodeStore(pool)
    await store.open("S001", "C001", "hotline", "2026-01-10")
    await store.add_event(
        "S001",
        "price_quoted",
        {"sku": "BED-01", "price_vnd": 5_000_000, "_internal_price_floor_vnd": 4_200_000,
         "items": [{"sku": "X", "_cost": 1}]},
        source="tool",
        turn=3,
    )
    (event,) = await store.session_events("S001")
    assert event["customer_id"] == "C001" and event["channel"] == "hotline"
    assert event["call_date"] == "2026-01-10" and event["turn"] == 3
    assert event["payload"] == {"sku": "BED-01", "price_vnd": 5_000_000, "items": [{"sku": "X"}]}


async def test_open_items_closed_across_calls(pool):
    store = EpisodeStore(pool)
    await store.open("S001", "C001", "hotline", "2026-01-10")
    blocker = await store.add_event("S001", "blocker_raised", {"text": "chờ vợ đồng ý"}, source="llm")
    await store.add_event("S001", "question_open", {"text": "có giao Thủ Đức không"}, source="llm")
    assert len(await store.open_items("C001")) == 2

    await store.open("S002", "C001", "zalo_oa", "2026-01-20")
    await store.add_event("S002", "blocker_resolved", {}, source="llm", ref_event_id=blocker)
    assert [e["type"] for e in await store.open_items("C001")] == ["question_open"]


async def test_closing_event_must_reference_matching_type_and_customer(pool):
    store = EpisodeStore(pool)
    await store.open("S001", "C001", "hotline", "2026-01-10")
    await store.open("S002", "C002", "hotline", "2026-01-10")
    question = await store.add_event("S001", "question_open", {}, source="llm")
    other = await store.add_event("S002", "blocker_raised", {}, source="llm")

    with pytest.raises(ValueError):
        await store.add_event("S001", "blocker_resolved", {}, source="llm")  # no ref
    with pytest.raises(ValueError):
        await store.add_event("S001", "blocker_resolved", {}, source="llm", ref_event_id=question)  # wrong type
    with pytest.raises(ValueError):
        await store.add_event("S001", "blocker_resolved", {}, source="llm", ref_event_id=other)  # other customer


async def test_episode_forget_cascades_events(pool):
    store = EpisodeStore(pool)
    await store.open("S001", "C001", "hotline", "2026-01-10")
    await store.add_event("S001", "product_advised", {"sku": "BED-01"}, source="tool")
    assert await store.forget("C001") == 1
    assert await store.events("C001") == []


async def test_reset_wipes_memory_and_deletion_request(pool):
    from core.memory import LongTermMemory

    memory = LongTermMemory(pool)
    await memory.profile.set("C001", "honorific", "chị", "2026-01-10")
    await memory.episodes.open("S001", "C001", "hotline", "2026-01-10")
    await memory.forget("C002", "2026-01-10")
    await memory.register_new_customer("0911111111", "NEW-1", "2026-01-10")
    await memory.profile.set("NEW-1", "honorific", "anh", "2026-01-10")

    assert await memory.reset(["C001", "C002"]) == {"facts": 1, "calls": 1}
    assert await memory.profile.current("C001", "2026-03-01") == []
    assert await memory.forgotten_on("C002") is None  # CRM seed history loads again
    assert await memory.new_customer_id("0911111111") == "NEW-1"  # untouched without phone

    assert await memory.reset(["NEW-1"], phone="0911111111") == {"facts": 1, "calls": 0}
    assert await memory.new_customer_id("0911111111") is None  # first-time caller again

def test_size_and_color_keep_one_value():
    """A list such as "M, L" (customer moved between sizes) is not one choice, so it is not written (J051)."""
    from core.memory.consolidate import VALID

    assert VALID["size"]("L") and VALID["color"]("be")
    assert not VALID["size"]("M, L") and not VALID["color"]("đen, be") and not VALID["color"]("đen hoặc be")


def test_accessory_quote_is_not_the_advised_product():
    """J047: the customer asked what a replacement core costs; the machine stays the product being considered."""
    from core.memory import variants

    assert variants.is_accessory("SKU-WF-CORE") and variants.is_accessory("SKU-AP-FLT-X")
    assert not variants.is_accessory("SKU-WF-RO10") and not variants.is_accessory("SKU-AP-X")


def test_quote_order_lines_are_quoted_products():
    """J062: a multi-item total (pricing__quote_order) is remembered like single quotes, so the next call knows
    which products were chosen."""
    import json

    from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

    from core.memory.consolidate import quoted, tool_events

    result = {"units": [{"sku": "SKU-MB-PUMP2", "list_price_vnd": 5990000, "final_price_vnd": 5990000, "applied_promos": []},
                        {"sku": "SKU-MB-STER", "list_price_vnd": 1890000, "final_price_vnd": 1890000, "applied_promos": []}],
              "total_vnd": 7880000}
    msgs = [HumanMessage("tính tổng 2 món"),
            AIMessage("", tool_calls=[{"name": "pricing__quote_order", "args": {}, "id": "t1"}]),
            ToolMessage(json.dumps(result), tool_call_id="t1", name="pricing__quote_order")]
    events = tool_events(msgs, "2026-10-15")
    assert [e.payload["sku"] for e in events if e.type == "product_advised"] == ["SKU-MB-PUMP2", "SKU-MB-STER"]
    assert {q["sku"] for q in quoted(msgs)} == {"SKU-MB-PUMP2", "SKU-MB-STER"}
