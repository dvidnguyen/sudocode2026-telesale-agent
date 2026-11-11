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
