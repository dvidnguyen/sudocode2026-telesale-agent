"""M2 runner: the customer simulator drives the agent (scripted model), several seeds, TSR mean ± spread, §4 log."""
from __future__ import annotations

import asyncio
import json

from langchain_core.messages import AIMessage

from eval.runners.run_m2 import run
from simulator.tests.test_m2_customer import NOTHING, Scripted
from tests.test_run_eval import agents

SCENARIO = {
    "scenario_id": "M2-T1", "persona": "khach_do_du_hoi_nguoi_nha", "customer_phone": "0984726714",
    "customer_name": "Hoa", "honorific": "chị",
    "calls": {"call_1": {"channel": "hotline", "customer_goal": "hỏi máy lọc không khí cho phòng 25m2",
                         "customer_turns": ["Alo em, chị hỏi máy lọc cho phòng 25m2.", "Để chị hỏi chồng đã."],
                         "facts_established": {"room_area_m2": 25}, "expected_outcome": "hen_goi_lai",
                         "success_if": {"tool_called": None, "must_say_any": ["ghi nhận"]}}},
}


def test_m2_run_scores_every_seed_and_writes_the_spec_log(tmp_path):
    replies = [AIMessage(content="Dạ em ghi nhận ạ, chị cần thêm gì không ạ?") for _ in range(40)]
    opening = {"say": "Alo em, chị hỏi máy lọc cho phòng 25m2.", "used": [0], "end_call": False}
    leaving = {"say": "Thôi để chị hỏi chồng đã, chào em.", "used": [1], "end_call": True}
    customer = Scripted(opening, leaving, opening, leaving)  # one opening + one goodbye per seed
    report = asyncio.run(run([SCENARIO], [0, 1], tmp_path, agents(replies), customer, Scripted(NOTHING),
                             log=lambda msg: None))
    assert set(report["tsr_by_seed"]) == {0, 1}
    assert report["mean"] is not None and report["spread"] is not None
    for seed in (0, 1):
        lines = [json.loads(x) for x in (tmp_path / f"simulator_log_seed{seed}.jsonl").read_text().splitlines()]
        assert set(lines[0]) == {"scenario_id", "call", "persona_id", "seed", "patience_trace", "outcome", "n_turns",
                                 "ended_by"}
        assert lines[0]["seed"] == seed and lines[0]["ended_by"] == "customer"
        rows = [json.loads(x) for x in (tmp_path / f"trace_seed{seed}.jsonl").read_text().splitlines()]
        assert [r["customer_text"] for r in rows][:2] == ["Alo em, chị hỏi máy lọc cho phòng 25m2.",
                                                          "Thôi để chị hỏi chồng đã, chào em."]
    assert json.loads((tmp_path / "report.json").read_text())["scenarios"] == 1
