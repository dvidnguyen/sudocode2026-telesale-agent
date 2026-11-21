import copy
import json
from contextlib import asynccontextmanager

import pytest

from core.backoffice.improve.feedback.collect import collect_feedback
from core.memory.config import OUTCOMES


class Pool:
    def __init__(self, outcomes=()):
        self.outcomes = outcomes

    @asynccontextmanager
    async def connection(self):
        yield self

    async def execute(self, query, params):
        assert query == "SELECT session_id, outcome FROM episodes WHERE session_id = ANY(%s)"
        return self

    async def fetchall(self):
        return [{"session_id": session, "outcome": outcome} for session, outcome in self.outcomes]


def report():
    return {"system": {"repeat_question_rate": {"value": None}, "task_success_rate": {"value": None},
                       "hallucination_rate": {"value": None}, "guardrail_violations": {"total": None}}}


async def collect(mapping, data, outcomes=(), key=b"k" * 32, run="run", customer_repeat_evidence=None):
    return await collect_feedback(Pool(outcomes), mapping, data, run_id=run, id_key=key,
                                  customer_repeat_evidence=customer_repeat_evidence, synthetic_authorized=True)


async def test_feedback_requires_synthetic_authorization():
    with pytest.raises(PermissionError):
        await collect_feedback(Pool(), [], report(), run_id="run", id_key=b"k" * 32)


async def test_outcomes_evidence_and_private_fields():
    pii = "Nguyen Van A 0901234567 123456789012 12 duong ABC"
    mapping = [{"scenario_id": pii + str(i), "call": "call_1", "session_id": pii + "s" + str(i)} for i in range(7)]
    data = report()
    e = {"scenario": mapping[0]["scenario_id"], "call": "call_1", "text": pii, "reasons": [pii], "claimed": pii, "truth": pii, "token": pii}
    data["system"]["repeat_question_rate"]["examples"] = [dict(e, turn=1, slot="room_area_m2", type="open"), dict(e, turn=2, slot=pii, type="confirm")]
    data["system"]["task_success_rate"]["failures"] = [e]
    data["system"]["hallucination_rate"]["examples"] = [dict(e, turn=3, field="price_vnd"), dict(e, turn=4, field=pii)]
    data["system"]["guardrail_violations"]["examples"] = [dict(e, type="pii")]
    result = await collect(mapping, data, [(mapping[i]["session_id"], outcome) for i, outcome in enumerate(OUTCOMES)] + [(mapping[5]["session_id"], None)], run=pii)
    assert [c["outcome"] for c in result["calls"]] == [*OUTCOMES, None, None]
    assert result["coverage"] == {"mapping_count": 7, "outcomes_available": 5, "outcomes_missing": 2, "report_examples_may_be_truncated": True}
    evidence = result["calls"][0]["evidence"]
    assert evidence == [{"kind": "repeat_question", "turn": 1, "slot": "room_area_m2", "question_type": "open"}, {"kind": "repeat_question", "turn": 2, "slot": "other", "question_type": "confirm"}, {"kind": "task_failure"}, {"kind": "hallucination", "turn": 3, "field": "price"}, {"kind": "hallucination", "turn": 4, "field": "other"}, {"kind": "guardrail_violation", "violation_type": "pii"}]
    serialized = json.dumps(result, ensure_ascii=False)
    for secret in ("Nguyen Van A", "0901234567", "123456789012", "12 duong ABC"):
        assert secret not in serialized
    assert "customer_repeat" not in serialized


async def test_hmac_domain_stability_and_aggregate():
    mapping = [{"scenario_id": "same", "call": "call_1", "session_id": "same"}]
    a = await collect(mapping, report(), run="same")
    b = await collect(mapping, report(), run="same")
    c = await collect(mapping, report(), key=b"z" * 32, run="same")
    assert a == b and a["run_ref"] != c["run_ref"]
    assert len({a["run_ref"], a["calls"][0]["scenario_ref"], a["calls"][0]["session_ref"]}) == 3
    assert a["calls"][0]["evidence"] == []
    assert all(v is None for v in a["metrics"].values())
    assert a["coverage"]["report_examples_may_be_truncated"] is True


async def test_invalid_inputs_are_rejected():
    m = [{"scenario_id": "private", "call": "call_1", "session_id": "session"}]
    for bad in ([], m + m, m + [dict(m[0], scenario_id="different")], [dict(m[0], call="call_4")]):
        with pytest.raises(ValueError, match="^Invalid feedback input$"):
            await collect(bad, report())
    data = report()
    data["system"]["task_success_rate"]["failures"] = [{"scenario": "private", "call": "call_2"}]
    with pytest.raises(ValueError, match="^Invalid feedback input$"):
        await collect(m, data)
    with pytest.raises(ValueError, match="^Invalid feedback input$"):
        await collect(m, report(), [("session", "private")])
    data = copy.deepcopy(report())
    data["system"]["hallucination_rate"]["value"] = "private"
    with pytest.raises(ValueError, match="^Invalid feedback input$"):
        await collect(m, data)


async def test_explicit_customer_repeats_are_mapped_and_whitelisted():
    pii = "Private customer 0901234567"
    mapping = [{"scenario_id": pii, "call": "call_1", "session_id": pii + " session"},
               {"scenario_id": pii, "call": "call_2", "session_id": pii + " session 2"}]
    data = report()
    data["system"]["repeat_question_rate"]["examples"] = [
        {"scenario": pii, "call": "call_2", "slot": "room_area_m2", "type": "open", "turn": 3}
    ]
    observations = [{"scenario_id": pii, "call": "call_1", "slot": "room_area_m2",
                     "previous_turn": 0, "turn": 2, "text": pii}]
    result = await collect(mapping, data, customer_repeat_evidence=observations)
    assert result["calls"][0]["evidence"] == [
        {"kind": "customer_repeat", "slot": "room_area_m2", "previous_turn": 0, "turn": 2}
    ]
    assert result["calls"][1]["evidence"] == [
        {"kind": "repeat_question", "turn": 3, "slot": "room_area_m2", "question_type": "open"}
    ]
    assert pii not in json.dumps(result)
    assert "customer_repeat" not in json.dumps(await collect(mapping, data))
    assert "customer_repeat" not in json.dumps(await collect(mapping, data, customer_repeat_evidence=[]))


@pytest.mark.parametrize("observation", [
    None,
    "private",
    {"scenario_id": "other", "call": "call_1", "slot": "room_area_m2", "previous_turn": 0, "turn": 1},
    {"scenario_id": "scenario", "call": "call_2", "slot": "room_area_m2", "previous_turn": 0, "turn": 1},
    {"scenario_id": "scenario", "call": "call_1", "slot": "private", "previous_turn": 0, "turn": 1},
    {"scenario_id": "scenario", "call": "call_1", "slot": "room_area_m2", "previous_turn": True, "turn": 1},
    {"scenario_id": "scenario", "call": "call_1", "slot": "room_area_m2", "previous_turn": -1, "turn": 1},
    {"scenario_id": "scenario", "call": "call_1", "slot": "room_area_m2", "previous_turn": 1, "turn": 1},
    {"scenario_id": "scenario", "call": "call_1", "slot": "room_area_m2", "previous_turn": 2, "turn": 1},
    {"scenario_id": "scenario", "call": "call_1", "slot": "room_area_m2", "previous_turn": 0, "turn": "1"},
])
async def test_invalid_customer_repeat_observations_rejected(observation):
    mapping = [{"scenario_id": "scenario", "call": "call_1", "session_id": "session"}]
    with pytest.raises(ValueError, match="^Invalid feedback input$"):
        await collect(mapping, report(), customer_repeat_evidence=[observation])


async def test_customer_repeat_input_must_be_a_list():
    mapping = [{"scenario_id": "scenario", "call": "call_1", "session_id": "session"}]
    with pytest.raises(ValueError, match="^Invalid feedback input$"):
        await collect(mapping, report(), customer_repeat_evidence={"private": "data"})


async def test_cli_reads_customer_repeat_evidence(tmp_path, monkeypatch):
    from argparse import Namespace
    from core.backoffice.improve.feedback import __main__ as cli

    mapping = [{"scenario_id": "scenario", "call": "call_1", "session_id": "session"}]
    evidence = [{"scenario_id": "scenario", "call": "call_1", "slot": "room_area_m2",
                 "previous_turn": 0, "turn": 2}]
    paths = {name: tmp_path / (name + ".json") for name in ("mapping", "report", "evidence", "out")}
    for name, data in (("mapping", mapping), ("report", report()), ("evidence", evidence)):
        paths[name].write_text(json.dumps(data), encoding="utf-8")

    @asynccontextmanager
    async def open_pool():
        yield Pool()

    monkeypatch.setenv("FEEDBACK_HMAC_KEY", "k" * 32)
    monkeypatch.setattr(cli, "load_env_file", lambda: None)
    monkeypatch.setattr(cli, "open_pool", open_pool)
    args = Namespace(report=paths["report"], mapping=paths["mapping"], customer_repeat_evidence=paths["evidence"],
                     run_id="run", out=paths["out"], synthetic_authorized=True)
    await cli._run(args)
    result = json.loads(paths["out"].read_text(encoding="utf-8"))
    assert result["calls"][0]["evidence"] == [
        {"kind": "customer_repeat", "slot": "room_area_m2", "previous_turn": 0, "turn": 2}
    ]


async def test_price_promo_metric_and_counts_are_distinct_and_private():
    mapping = [{"scenario_id": "S", "call": "call_1", "session_id": "session"}]
    data = report()
    data["system"]["hallucination_rate"].update(
        value=20.0, price_promo_only={"value": 100.0, "wrong": 1, "total": 1, "text": "private"})
    metrics = (await collect(mapping, data))["metrics"]
    assert metrics["hallucination_rate"] == 20.0
    assert metrics["hallucination_rate_price_promo"] == 100.0
    assert metrics["hallucination_rate_price_promo_wrong"] == metrics["hallucination_rate_price_promo_total"] == 1
    assert "private" not in json.dumps(metrics)
    data["system"]["hallucination_rate"]["price_promo_only"] = {"value": None, "wrong": 0, "total": 0}
    metrics = (await collect(mapping, data))["metrics"]
    assert metrics["hallucination_rate_price_promo"] is None
    assert metrics["hallucination_rate_price_promo_wrong"] == metrics["hallucination_rate_price_promo_total"] == 0


@pytest.mark.parametrize("section", [{"value": 1, "wrong": -1, "total": 1},
                                   {"value": 1, "wrong": 2, "total": 1},
                                   {"value": 1, "wrong": True, "total": 1},
                                   {"value": 1, "wrong": 0}])
async def test_invalid_price_promo_counts_are_rejected(section):
    data = report()
    data["system"]["hallucination_rate"]["price_promo_only"] = section
    with pytest.raises(ValueError, match="^Invalid feedback input$"):
        await collect([{"scenario_id": "S", "call": "call_1", "session_id": "session"}], data)
