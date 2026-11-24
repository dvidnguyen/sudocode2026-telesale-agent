"""Synthetic demonstration labels are fixtures, not human-study evidence."""
import copy
import json
import psycopg
import subprocess
import sys

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from core.backoffice.improve import C5Pipeline, CallIdentity
from core.backoffice.improve.coverage import assess
from core.backoffice.improve.store import Store
from core.memory.consolidate import ConsolidateResult


class FailingModel:
    async def ainvoke(self, messages):
        raise RuntimeError("provider secret")


def identity(session):
    return CallIdentity("test", "exec", "full", "scenario", session, session)


async def annotation(pipeline, call, events=(), matches=()):
    state = (await pipeline.status(call))
    return {"call_ref": pipeline._ref(call), "revision": state["revision"],
            "status": state["status"], "reason": state["reason"],
            "extraction_source": state["extraction_source"], "adjudicated": True,
            "events": [{"id": event} for event in events],
            "candidate_ids": state["candidates"],
            "matches": [{"event_id": e, "candidate_id": c} for e, c in matches]}


def dataset(*calls):
    return {"schema_version": 1, "annotator": "demo-reviewer", "calls": list(calls)}


@pytest.fixture
async def examples(tmp_path):
    store = Store(synthetic_authorized=True)
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    positive, negative, clean, partial, failed, pending, restricted, insufficient = map(
        identity, ("positive", "negative", "clean", "partial", "failed", "pending", "restricted", "insufficient"))
    for call in (positive, negative, clean, partial, failed, pending, restricted, insufficient):
        (await pipeline.start(call))
    messages = [HumanMessage("Synthetic question?"), AIMessage("Em chưa rõ ạ.")]
    valid = ConsolidateResult(open_questions_status="valid", open_questions=[], uncertain_cases=[])
    await pipeline.finish(positive, messages, valid)
    candidates = (await pipeline.status(positive))["candidates"]
    await pipeline.finish(negative, messages, valid)
    await pipeline.finish(clean, [HumanMessage("Hello"), AIMessage("Hello")], valid)
    await pipeline.finish(partial, messages, ConsolidateResult(open_questions_status="valid", open_questions=[]))
    await pipeline.finish(failed, messages, model=FailingModel())
    await pipeline.finish(restricted, [AIMessage("", tool_calls=[{"name": "privacy__delete_data", "args": {}, "id": "x"}])])
    await pipeline.finish(insufficient, [])
    labels = dataset((await annotation(pipeline, positive, ["E1", "E2", "E3"],
                                [("E1", candidates[0]), ("E2", candidates[0])])),
                     (await annotation(pipeline, negative)), (await annotation(pipeline, clean)),
                     (await annotation(pipeline, partial, ["E4"])), (await annotation(pipeline, failed, ["E5"])),
                     (await annotation(pipeline, pending)), (await annotation(pipeline, restricted)), (await annotation(pipeline, insufficient)))
    await pipeline.close()
    await store.open()
    try:
        yield store, labels
    finally:
        await store.close()


async def test_assess_partitions_metrics_and_cli_are_read_only(examples, tmp_path):
    path, labels = examples
    async with path.connection() as conn:
        before = await (await conn.execute("SELECT * FROM c5_calls ORDER BY call_ref")).fetchall()
    report = (await assess(path, labels, synthetic_authorized=True))
    assert report["annotated_call_count"] == report["ledger_current_call_count"] == 8
    assert report["unannotated_current_call_count"] == 0
    assert report["status_counts_annotated"] == {"pending": 1, "processing": 0, "completed": 4,
                                                  "failed": 1, "insufficient_data": 1, "restricted": 1}
    assert report["partition_counts_annotated"] == {"assessable": 3, "partial": 1, "incomplete": 2,
                                                     "failed": 1, "restricted": 1}
    metrics = report["metrics_assessable_only"]
    assert metrics["event_recall"] == {"numerator": 2, "denominator": 3, "rate": 2 / 3}
    assert metrics["missed_events"] == 1
    assert metrics["matched_candidates"] == 1 and metrics["unmatched_candidates"] == 1
    assert metrics["false_raise_on_negative_calls"] == {"numerator": 1, "denominator": 2, "rate": 0.5}
    assert report["calls"][0]["missed_event_ids"] == ["E3"]
    assert report["calls"][1]["unmatched_candidate_ids"] == labels["calls"][1]["candidate_ids"]
    annotations = tmp_path / "annotations.json"
    annotations.write_text(json.dumps(labels), encoding="utf-8")
    run = subprocess.run([sys.executable, "-m", "core.backoffice.improve.coverage",
                          "--annotations", str(annotations), "--synthetic-authorized"],
                         capture_output=True, text=True, check=True)
    assert json.loads(run.stdout) == report
    async with path.connection() as conn:
        assert await (await conn.execute("SELECT * FROM c5_calls ORDER BY call_ref")).fetchall() == before
    assert "Synthetic question" not in run.stdout and "provider secret" not in run.stderr


async def test_empty_denominators_and_excluded_raised_signals(examples):
    path, labels = examples
    report = (await assess(path, dataset(labels["calls"][3], labels["calls"][4]), synthetic_authorized=True))
    assert report["annotated_call_count"] == 2 and report["unannotated_current_call_count"] == 6
    metrics = report["metrics_assessable_only"]
    assert metrics["event_recall"] == {"numerator": 0, "denominator": 0, "rate": None}
    assert metrics["false_raise_on_negative_calls"]["rate"] is None
    assert report["calls"][1]["unmatched_candidate_ids"]

async def test_positive_call_without_candidate_is_a_miss(examples):
    path, labels = examples
    clean = copy.deepcopy(labels["calls"][2])
    clean["events"] = [{"id": "missed-event"}]
    report = (await assess(path, dataset(clean), synthetic_authorized=True))
    assert report["metrics_assessable_only"]["event_recall"] == {
        "numerator": 0, "denominator": 1, "rate": 0.0}
    assert report["metrics_assessable_only"]["missed_events"] == 1
    assert report["metrics_assessable_only"]["false_raise_on_negative_calls"]["denominator"] == 0
    assert report["calls"][0]["missed_event_ids"] == ["missed-event"]


async def test_many_to_one_and_stale_revision_ignores_orphan(tmp_path):
    path = None
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    path = pipeline.store
    call = identity("many-to-one")
    (await pipeline.start(call))
    messages = [
        AIMessage("Em chưa rõ ạ."),
        HumanMessage("Câu giả lập một?"),
        AIMessage("Em chưa rõ câu một ạ."),
        HumanMessage("Câu giả lập hai?"),
        AIMessage("Em chưa biết câu hai ạ."),
    ]
    valid = ConsolidateResult(open_questions_status="valid", open_questions=[], uncertain_cases=[])
    await pipeline.finish(call, messages, valid)
    candidates = (await pipeline.candidates(call))
    assert len(candidates) == 2 and all(c["question"] for c in candidates)
    links = [("E1", candidate["id"]) for candidate in candidates]
    labels = dataset((await annotation(pipeline, call, ["E1"], links)))
    report = (await assess(path, labels, synthetic_authorized=True))
    assert report["metrics_assessable_only"]["matched_candidates"] == 2
    assert report["metrics_assessable_only"]["event_recall"]["numerator"] == 1
    (await pipeline.mark_changed(call))
    with pytest.raises(ValueError):
        (await assess(path, labels, synthetic_authorized=True))
    await pipeline.close()


@pytest.mark.parametrize("change", [
    lambda a: a["calls"][0].update(revision=2),
    lambda a: a["calls"][0].update(status="failed"),
    lambda a: a["calls"][0].update(reason="stale"),
    lambda a: a["calls"][0].update(extraction_source="independent"),
    lambda a: a["calls"][0].update(adjudicated=False),
    lambda a: a["calls"][0].update(candidate_ids=[]),
    lambda a: a["calls"][0].pop("events"),
    lambda a: a["calls"][0].pop("matches"),
    lambda a: a["calls"][0].pop("adjudicated"),
    lambda a: a["calls"][0]["events"].append({"id": "E1"}),
    lambda a: a["calls"][0]["matches"].append({"event_id": "E1", "candidate_id": "missing"}),
    lambda a: a["calls"][0]["matches"].append(a["calls"][0]["matches"][0]),
    lambda a: a["calls"].append(a["calls"][0]),
    lambda a: a.update(annotator=""),
    lambda a: a["calls"][0]["events"][0].update(text="transcript"),
])
async def test_rejects_invalid_or_stale_adjudication(examples, change):
    path, original = examples
    labels = copy.deepcopy(original)
    change(labels)
    with pytest.raises(ValueError):
        (await assess(path, labels, synthetic_authorized=True))


async def test_requires_authorization_and_missing_db_is_not_created(examples, tmp_path):
    path, labels = examples
    with pytest.raises(PermissionError):
        (await assess(path, labels))
    missing = Store(schema="c5_missing", synthetic_authorized=True)
    await missing.open()
    try:
        with pytest.raises(psycopg.errors.UndefinedTable):
            await assess(missing, labels, synthetic_authorized=True)
    finally:
        await missing.close()
    result = subprocess.run([sys.executable, "-m", "core.backoffice.improve.coverage",
                             "--annotations", "ignored"], capture_output=True, text=True)
    assert result.returncode != 0
