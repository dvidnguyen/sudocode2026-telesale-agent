"""`seed_history` of a scenario → closed episodes + profile facts the Call Brief reads (real Postgres)."""
from __future__ import annotations

from core.memory import LongTermMemory
from core.memory.brief import read_memory
from eval.runners.run_scenarios import seed_history


async def test_seed_history_is_visible_to_the_brief(pool):
    memory = LongTermMemory(pool)
    sessions = [{"session_id": "S-OLD-1", "date": "2026-02-17", "channel": "hotline", "outcome": "chot_don",
                 "summary": "Mua AirPure X bản 2024 giá 4.290.000đ, phòng 20m²",
                 "products": [{"sku": "SKU-AP-X-2024", "price_vnd": 4290000}],
                 "facts": {"room_area_m2": 20, "address": "12 ngõ 38 Hoàng Cầu", "not_a_key": "x"},
                 "blocker": "hỏi chồng"},
                {"date": "2026-03-01", "channel": "sms", "outcome": "weird"}]  # unknown enums fall back
    log = []
    assert await seed_history(memory, "C031", sessions, log.append) == 2
    assert any("not_a_key" in line for line in log)

    data = await read_memory(memory, "C031", "2026-10-15")
    assert [(e["session_id"], e["channel"], e["outcome"]) for e in data["episodes"]][:2] == [
        ("seed-C031-2", "other", "khac"), ("S-OLD-1", "hotline", "chot_don")]
    assert data["episodes"][1]["summary"].startswith("Mua AirPure X")
    assert {f["key"]: f["value"] for f in data["facts"]} == {"room_area_m2": "20", "address": "12 ngõ 38 Hoàng Cầu"}
    assert [q["sku"] for q, _ in data["focus"]] == ["SKU-AP-X-2024"]
    assert data["blockers"] == ["hỏi chồng"]


async def test_seed_history_btc_facts_list_newest_as_of_wins_and_summary_fallback(pool):
    memory = LongTermMemory(pool)
    sessions = [  # not in time order on purpose
        {"session_id": "S-NEW", "date": "2026-09-17", "channel": "phone", "outcome": "hen_goi_lai",
         "summary": "Khách hỏi máy lọc AP-X, hẹn gọi lại.",
         "facts": [{"field": "interest_sku", "value": "SKU-AP-X", "as_of": "2026-09-17"},
                   {"field": "address", "value": "12 Nguyễn Trãi, Thanh Xuân, Hà Nội", "as_of": "2026-09-17"}]},
        {"session_id": "S-OLD", "date": "2026-02-17", "channel": "hotline", "outcome": "chot_don", "facts": [],
         "summary": "Mua AirPure X giá 4.290.000đ, phòng 20m², địa chỉ giao: 5 Hoàng Cầu, Đống Đa, Hà Nội"}]
    assert await seed_history(memory, "C032", sessions, lambda _m: None) == 2
    data = await read_memory(memory, "C032", "2026-10-15")
    facts = {f["key"]: f["value"] for f in data["facts"]}
    assert facts["address"] == "12 Nguyễn Trãi, Thanh Xuân, Hà Nội"  # newest as_of wins over the summary's address
    assert facts["room_area_m2"] == "20"  # taken from the summary of the session that had no facts
    assert "interest_sku" not in facts


def test_seed_facts_without_as_of_use_the_session_date():
    from eval.runners.run_scenarios import seed_facts
    got = seed_facts({"date": "2026-03-01", "facts": [{"field": "payment", "value": "COD"}]})
    assert got == [{"field": "payment", "value": "COD", "as_of": "2026-03-01"}]
    assert seed_facts({"date": "2026-03-01", "summary": "Hỏi nồi chiên"}) == []
