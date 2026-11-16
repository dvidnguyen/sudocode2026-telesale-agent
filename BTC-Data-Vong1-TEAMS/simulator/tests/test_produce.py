from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from simulator.generation.produce import produce
from simulator.judge import parse_verdicts
from simulator.llm.types import GenerateTextRequest, GenerateTextResult
from simulator.tests.test_conversation_loop import SOURCE_ROOT, FakeLLM, _agent, _customer


class FakeJudge:
    provider, model = "fake", "judge"

    def __init__(self, verdict: str):
        self.verdict, self.calls, self.prompts = verdict, 0, []

    def generate_text(self, request: GenerateTextRequest) -> GenerateTextResult:
        self.calls += 1
        self.prompts.append(request.messages[-1].content)
        ids = [line.split(":")[0].strip("- ") for line in request.messages[-1].content.split("[TIÊU CHÍ]")[1].splitlines()
               if line.startswith("- ")]
        body = [{"criterion_id": i, "verdict": self.verdict, "evidence": "x"} for i in ids]
        return GenerateTextResult(json.dumps(body), "fake", "judge")  # type: ignore[arg-type]


def _pools() -> dict:
    return {"customer": [FakeLLM("openai", _customer)], "agent": [FakeLLM("gemini", _agent)]}


@patch("simulator.generation.produce.gate_failures", lambda *_: {})  # code gates are tested in test_conversation_loop
class ProduceTest(unittest.TestCase):
    def test_passing_journey_is_judged_once_and_not_regenerated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            judge = FakeJudge("PASS")
            result = produce(SOURCE_ROOT, Path(tmp), ["J001"], retries=2, redo=False, pools=_pools(), judge=judge)
            self.assertEqual(len(result["rounds"]), 1)
            self.assertEqual(result["review"]["journeys"], {})
            self.assertEqual(judge.calls, 2)  # J001 has two sessions
            self.assertEqual(len((Path(tmp) / "logs/judge.jsonl").read_text().splitlines()), 2)

    def test_blocking_judge_failure_regenerates_then_goes_to_review(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = produce(SOURCE_ROOT, Path(tmp), ["J001"], retries=2, redo=False, pools=_pools(),
                             judge=FakeJudge("FAIL"))
            self.assertEqual(len(result["rounds"]), 3)  # first run + 2 retries, then stop
            self.assertIn("J001", result["review"]["journeys"])
            self.assertTrue(json.loads((Path(tmp) / "logs/review.json").read_text())["journeys"]["J001"])

    def test_judge_sees_the_shop_documents_the_agent_had(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            judge = FakeJudge("PASS")
            produce(SOURCE_ROOT, Path(tmp), ["J001"], retries=0, redo=False, pools=_pools(), judge=judge)
        # spec-gia-dung.md: AirPure Pro noise 25–55 dB, a fact no tool returns
        self.assertIn("| SKU-AP-PRO | 450 | ≤ 45 m² | 25–55 |", judge.prompts[0])

    def test_session_without_agent_turn_fails_before_the_judge(self) -> None:
        def leaves_at_once(_payload: dict, _prompt: str) -> dict:
            return {"say": "Thôi em, chị bận rồi.", "events": {}, "end_call": True}

        pools = {"customer": [FakeLLM("openai", leaves_at_once)], "agent": [FakeLLM("gemini", _agent)]}
        with tempfile.TemporaryDirectory() as tmp:
            judge = FakeJudge("PASS")
            result = produce(SOURCE_ROOT, Path(tmp), ["J001"], retries=0, redo=False, pools=pools, judge=judge)
        self.assertTrue(any("no agent turn" in r for r in result["review"]["journeys"]["J001"]))
        self.assertEqual(judge.calls, 0)

    def test_json_spoken_as_text_fails_the_structure_check(self) -> None:
        from simulator.generation.produce import structure_failures

        with tempfile.TemporaryDirectory() as tmp:
            produce(SOURCE_ROOT, Path(tmp), ["J001"], retries=0, redo=False, pools=_pools(), judge=FakeJudge("PASS"))
            self.assertEqual(structure_failures(Path(tmp), {"J001"}), {})
            path = next(Path(tmp).glob("S*/S001.json"))
            record = json.loads(path.read_text())
            turn = next(t for t in record["turns"] if t["speaker"] == "A" and t.get("text"))
            turn["text"] = '{"tool_calls":[{"name":"handoff.transfer","args":{}}]}'  # S053
            path.write_text(json.dumps(record, ensure_ascii=False))
            self.assertIn("JSON spoken as text", " ".join(structure_failures(Path(tmp), {"J001"})["J001"]))

    def test_hard_case_cues_name_sessions_of_the_de_hard_cases(self) -> None:
        from simulator.context_loader import read_customer_journey
        from simulator.generation.produce import HARD_CASE_CUES

        journey = {s["session_id"]: s["journey_id"] for s in read_customer_journey(SOURCE_ROOT)}
        self.assertEqual({journey[s] for s in HARD_CASE_CUES}, {"J051", "J052", "J053", "J054", "J055"})

    def test_session_off_its_plan_fails_before_the_judge(self) -> None:
        from simulator.context_loader import read_customer_journey
        from simulator.generation.produce import allowed_outcomes, plan_failures

        with tempfile.TemporaryDirectory() as tmp:
            produce(SOURCE_ROOT, Path(tmp), ["J001"], retries=0, redo=False, pools=_pools(), judge=FakeJudge("PASS"))
            self.assertEqual(plan_failures(SOURCE_ROOT, Path(tmp), {"J001"}), {})
            path = next(Path(tmp).glob("S*/S002.json"))  # planned chot_don
            record = json.loads(path.read_text())
            path.write_text(json.dumps({**record, "outcome": "hen_goi_lai"}, ensure_ascii=False))
            self.assertEqual(plan_failures(SOURCE_ROOT, Path(tmp), {"J001"}),
                             {"J001": ["off_plan S002: hen_goi_lai (planned chot_don)"]})
        plans = {s["session_id"]: s for s in read_customer_journey(SOURCE_ROOT)}
        self.assertIn("tu_choi", allowed_outcomes(SOURCE_ROOT, plans["S006"]))  # chua_mua: leave, callback or not
        self.assertIn("hen_goi_lai", allowed_outcomes(SOURCE_ROOT, plans["S012"]))  # planned buy, out of stock
        self.assertNotIn("timeout", allowed_outcomes(SOURCE_ROOT, plans["S001"]))

    def test_verdicts_parse_from_fenced_or_wrapped_json(self) -> None:
        self.assertEqual(len(parse_verdicts('```json\n[{"criterion_id": "J02", "verdict": "PASS"}]\n```')), 1)
        self.assertEqual(len(parse_verdicts('{"results": [{"criterion_id": "J02", "verdict": "FAIL"}]}')), 1)


if __name__ == "__main__":
    unittest.main()
