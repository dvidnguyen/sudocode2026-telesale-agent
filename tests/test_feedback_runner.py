import json
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage

from core.backoffice.improve.feedback.compare import compare
from core.backoffice.improve.feedback.runner import Handoff, join
from eval.runners.run_scenarios import load_scenarios, run_all
from tests.test_run_eval import SAMPLES, agents


class C5:
    def _ref(self, identity):
        return f"{identity.execution_id}-{identity.config}-{identity.scenario}-{identity.call}"

    async def start(self, identity):
        pass

    async def mark_changed(self, identity):
        pass

    async def finish(self, identity, messages, result, interrupted=False):
        pass

    async def status(self, identity):
        return {"status": "completed"}


async def test_parallel_runner_handoff_and_actual_evaluator(tmp_path):
    scenarios = load_scenarios(SAMPLES, {"SAMPLE-01", "SAMPLE-02"})
    trace = tmp_path / "trace.jsonl"
    handoff = tmp_path / "handoff.json"
    rows = await run_all(scenarios, "baseline_no_memory", trace, "same", agents([AIMessage("Dạ vâng ạ.")] * 30),
                         lambda _: None, parallel=2, c5=C5(), feedback_out=handoff)
    assert rows
    data = json.loads(handoff.read_text(encoding="utf-8"))
    assert len(data["calls"]) == sum(len(s["calls"]) for s in scenarios)
    assert all(c["lifecycle"] == "ended" and c["outcome_status"] == "missing" for c in data["calls"])
    result = await join(data, trace, SAMPLES, b"k" * 32)
    assert result["config"] == "baseline_no_memory"
    assert result["official_report"] is False
    assert result["coverage"]["mapping_count"] == len(data["calls"])
    assert all(c["outcome"] is None for c in result["calls"])
    assert result["comparison_eligible"] is True
    import hashlib
    lines = trace.read_text(encoding="utf-8").splitlines()
    trace.write_text("\n".join(lines[1:]) + "\n", encoding="utf-8")
    data["trace_sha256"] = hashlib.sha256(trace.read_bytes()).hexdigest()
    assert (await join(data, trace, SAMPLES, b"k" * 32))["comparison_eligible"] is False
    trace.write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="Trace does not match"):
        await join(data, trace, SAMPLES, b"k" * 32)


async def test_interrupted_scenario_preserved_before_teardown(tmp_path):
    scenario = load_scenarios(SAMPLES, {"SAMPLE-01"})[0]
    scenario["calls"] = {"call_1": {"channel": "hotline"}}
    handoff = tmp_path / "handoff.json"
    await run_all([scenario], "full", tmp_path / "trace.jsonl", "r", agents([]), lambda _: None,
                  c5=C5(), feedback_out=handoff)
    data = json.loads(handoff.read_text(encoding="utf-8"))
    assert data["calls"][0]["lifecycle"] == "interrupted"
    assert data["calls"][0]["outcome_status"] == "missing"


def test_handoff_outcome_lifecycle_and_exclusive_creation(tmp_path):
    path = tmp_path / "handoff.json"
    scenario = {"scenario_id": "S"}
    handoff = Handoff(path, "run", "full", "execution", [scenario])
    identity = SimpleNamespace(scenario="S", call="call_1", session="session")
    item = handoff.start(identity, "ref")
    handoff.finish(item, SimpleNamespace(outcome="chot_don", summary_ok=True, deleted=False))
    assert item["outcome_status"] == "available"
    second = handoff.start(SimpleNamespace(scenario="S", call="call_2", session="session-2"), "ref-2")
    handoff.finish(second, None, interrupted=True, restricted=True)
    assert all(c["outcome"] is None and c["outcome_status"] == "restricted" for c in (item, second))
    third = handoff.start(SimpleNamespace(scenario="S", call="call_3", session="session-3"), "ref-3")
    handoff.finish(third, SimpleNamespace(outcome="chot_don", summary_ok=True, deleted=False))
    assert third["outcome_status"] == "restricted" and third["outcome"] is None
    with pytest.raises(FileExistsError):
        Handoff(path, "run", "full", "other", [scenario])


def test_compare_requires_matching_complete_executions():
    from copy import deepcopy

    before = {"comparison_eligible": True, "official_report": False, "config": "full",
              "scenario_set_ref": "set", "evaluator_sha256": "version", "execution_ref": "first", "closing_turn": True,
              "run_ref": "r1", "coverage": {},
              "metrics": {"repeat_question_rate": 10, "context_carryover_rate": None,
                          "task_success_rate": 90, "hallucination_rate": 3, "guardrail_violations": 2}}
    after = deepcopy(before)
    after["execution_ref"] = "second"
    after["metrics"]["task_success_rate"] = 80
    result = compare(before, after)
    assert result["metrics"]["task_success_rate"]["delta"] == -10
    assert result["metrics"]["context_carryover_rate"]["delta"] is None
    assert result["metrics"]["hallucination_rate_price_promo"]["delta"] is None
    before["metrics"].update(hallucination_rate_price_promo=100.0,
                             hallucination_rate_price_promo_wrong=1, hallucination_rate_price_promo_total=1)
    after["metrics"].update(hallucination_rate_price_promo=0.0,
                            hallucination_rate_price_promo_wrong=0, hallucination_rate_price_promo_total=2)
    price = compare(before, after)["metrics"]
    assert price["hallucination_rate_price_promo"] == {"before": 100.0, "after": 0.0, "delta": -100.0, "unit": "percentage_points"}
    assert price["hallucination_rate_price_promo_wrong"]["delta"] == -1
    assert price["hallucination_rate_price_promo_total"]["after"] == 2
    for field, value in (("config", "baseline_no_memory"), ("scenario_set_ref", "other"),
                         ("evaluator_sha256", "other"), ("comparison_eligible", False),
                         ("execution_ref", "first"), ("closing_turn", False)):
        invalid = deepcopy(after)
        invalid[field] = value
        with pytest.raises(ValueError):
            compare(before, invalid)


def test_scenario_digest_keeps_call_order():
    from core.backoffice.improve.feedback.runner import scenario_digest
    assert scenario_digest({"calls": {"call_1": {}, "call_2": {}}}) != scenario_digest({"calls": {"call_2": {}, "call_1": {}}})


async def test_interrupted_handoff_failure_privacy_unverified(tmp_path):
    class BrokenC5(C5):
        async def finish(self, identity, messages, result, interrupted=False):
            raise RuntimeError("unavailable")

    scenario = load_scenarios(SAMPLES, {"SAMPLE-01"})[0]
    scenario["calls"] = {"call_1": {"channel": "hotline"}}
    handoff = tmp_path / "handoff.json"
    await run_all([scenario], "full", tmp_path / "trace.jsonl", "r", agents([]), lambda _: None,
                  c5=BrokenC5(), feedback_out=handoff)
    call = json.loads(handoff.read_text(encoding="utf-8"))["calls"][0]
    assert call["outcome_status"] == "privacy_unverified" and call["lifecycle"] == "interrupted"


async def test_fatal_provider_failure_awaits_parallel_cancellation(tmp_path, monkeypatch):
    import asyncio
    import eval.runners.run_scenarios as runner
    from core.agent.nodes import ProviderUnavailable

    started, cleaned = asyncio.Event(), asyncio.Event()

    async def scenario(scn, *args, **kwargs):
        if scn["scenario_id"] == "fatal":
            await started.wait()
            raise ProviderUnavailable("unavailable")
        try:
            started.set()
            await asyncio.Event().wait()
        finally:
            await asyncio.sleep(0)
            cleaned.set()

    monkeypatch.setattr(runner, "run_scenario", scenario)
    with pytest.raises(ProviderUnavailable):
        await run_all([{"scenario_id": "fatal"}, {"scenario_id": "other"}], "full",
                      tmp_path / "trace", "run", None, lambda _: None, parallel=2)
    assert cleaned.is_set()
