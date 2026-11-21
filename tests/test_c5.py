"""C5 synthetic-only ledger and call-lifecycle regressions."""
import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from core.backoffice.improve import C5Pipeline, CallIdentity
from core.memory.config import MemoryConfig
from core.backoffice.improve.knowledge_gap import publish, review
from core.memory.consolidate import ConsolidateResult, _parse
from eval.runners.run_scenarios import run_all
from tests.test_run_eval import agents


class Model:
    def __init__(self, content):
        self.content = content
        self.calls = 0

    async def ainvoke(self, messages):
        self.calls += 1
        if isinstance(self.content, Exception):
            raise self.content
        return AIMessage(self.content)


def identity(config="full", execution="exec"):
    return CallIdentity("c4", execution, config, "S1", "call_1", "same-session", run_id="run")


def dialog():
    return [HumanMessage("Máy có bộ lọc không?"), AIMessage("Em chưa biết ạ.")]


def valid(questions, cases=None):
    return ConsolidateResult(open_questions_status="valid", open_questions=questions, uncertain_cases=cases)


async def test_explicit_synthetic_authorization_is_required():
    with pytest.raises(PermissionError):
        await C5Pipeline.open()


@pytest.mark.parametrize(("value", "status"), [(None, "invalid"), ("hello", "invalid"),
                                                ([1], "invalid"), ([], "valid"),
                                                (["câu hỏi"], "valid")])
def test_consolidate_question_field_validation(value, status):
    result = _parse(json.dumps({"open_questions": value}), MemoryConfig(), set())
    assert result.open_questions_status == status
    assert result.questions == (value if status == "valid" else [])
    assert result.open_questions == (value if status == "valid" else None)


def test_consolidate_question_field_missing_and_bad_json():
    assert _parse("{}", MemoryConfig(), set()).open_questions_status == "missing"
    with pytest.raises(ValueError):
        _parse("not json", MemoryConfig(), set())


def test_consolidation_returns_uncertainty_from_same_model_reply():
    cases = [{"question": "Câu hỏi giả lập?", "turn": 1, "answered_later_turn": 2}]
    result = _parse(json.dumps({"open_questions": [], "uncertain_cases": cases}), MemoryConfig(), set())
    assert result.open_questions_status == "valid"
    assert result.uncertain_cases == cases


async def test_reuse_deduplicate_resume_and_independent_fallback(tmp_path):
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    call = identity()
    (await pipeline.start(call))
    messages = dialog() + [AIMessage("", tool_calls=[{"name": "handoff__transfer", "args": {"brief": {"open_questions": ["Máy có bộ lọc không?"]}}, "id": "h"}]),
                           ToolMessage('{"ticket_id":"T1"}', tool_call_id="h")]
    model = Model(RuntimeError("must not run"))
    first = await pipeline.finish(call, messages, valid(["Máy có bộ lọc không?"], [
        {"question": "Máy có bộ lọc không?", "turn": 1, "answered_later_turn": None}]), model=model)
    assert first["status"] == "completed" and model.calls == 0
    candidates = (await pipeline.candidates(call))
    assert len(candidates) == 1
    assert {x["source_type"] for x in candidates[0]["occurrences"]} == {"handoff", "consolidate", "consolidate_case", "agent_uncertainty"}
    await review(pipeline.store, candidates[0]["id"], "knowledge_gap", "Đã kiểm tra", "QA", "Câu trả lời", "Nguồn")
    assert await pipeline.finish(call, messages, valid(["Máy có bộ lọc không?"]), model=model) == first
    assert (await pipeline.start(call)) == 1
    assert (await pipeline.mark_changed(call)) == 2
    with pytest.raises(ValueError):
        await publish(pipeline.store, candidates[0]["id"], tmp_path)
    assert (await pipeline.status(call))["status"] == "pending"
    model = Model('{"uncertain_cases": []}')
    resumed = await pipeline.finish(call, messages + [HumanMessage("Đã rõ rồi"), AIMessage("Vâng ạ")], ConsolidateResult(), model=model)
    assert model.calls == 1 and resumed["status"] == "completed"
    assert (await pipeline.candidates(call))[0]["question_status"] == "unknown"
    assert len((await pipeline.candidates(call, revision=1))) == 1
    await pipeline.close()


@pytest.mark.parametrize("content", ['not-json', '{}', '{"uncertain_cases": null}',
                                      '{"uncertain_cases": "question"}', RuntimeError("provider secret")])
async def test_invalid_or_failed_fallback_is_not_empty_success(tmp_path, content):
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    call = identity()
    (await pipeline.start(call))
    result = await pipeline.finish(call, dialog(), ConsolidateResult(open_questions_status="error"), model=Model(content))
    assert result["status"] == "failed"
    assert result["candidates"]  # the observed uncertainty survives extraction failure
    await pipeline.close()


async def test_missing_conversation_and_valid_empty_are_distinct(tmp_path):
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    a, b = identity(), identity(execution="other")
    (await pipeline.start(a))
    (await pipeline.start(b))
    missing = await pipeline.finish(a, [], ConsolidateResult())
    empty = await pipeline.finish(b, [HumanMessage("Xin chào"), AIMessage("Chào bạn")],
                                  valid([]), model=Model('{"uncertain_cases": []}'))
    assert missing["status"] == "insufficient_data"
    assert empty["status"] == "completed" and not empty["candidates"]
    await pipeline.close()


async def test_deletion_restricts_even_without_memory_and_after_resume(tmp_path):
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    call = identity(config="baseline_no_memory")
    (await pipeline.start(call))
    await pipeline.finish(call, dialog(), valid(["Câu hỏi?"]), model=Model('{"uncertain_cases": []}'))
    (await pipeline.mark_changed(call))
    deletion = AIMessage("", tool_calls=[{"name": "privacy__delete_data", "args": {}, "id": "d"}])
    model = Model(RuntimeError("must not run"))
    result = await pipeline.finish(call, dialog() + [deletion], ConsolidateResult(), model=model)
    assert result["status"] == "restricted" and model.calls == 0
    assert (await pipeline.candidates(call, revision=1)) == []
    await pipeline.close()


async def test_c4_integration_separates_config_and_execution(tmp_path, monkeypatch):
    import core.llm.factory
    model = Model('{"uncertain_cases": []}')
    monkeypatch.setattr(core.llm.factory, "build_model", lambda: model)
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    scn = {"scenario_id": "S1", "customer_phone": "0000000000", "calls": {"call_1": {"customer_turns": ["Xin chào"], "channel": "hotline"}}}
    for config in ("full", "baseline_no_memory", "full"):
        rows = await run_all([scn], config, tmp_path / f"{config}.jsonl", "run", agents([AIMessage("Chào bạn")]), lambda _: None, closing_turn=False, c5=pipeline)
        assert len(rows) == 1
    async with pipeline.store.connection() as conn:
        rows = await (await conn.execute("SELECT execution_id, config, run_id, status FROM c5_calls")).fetchall()
    assert len(rows) == 3 and len({r["execution_id"] for r in rows}) == 3
    assert {r["config"] for r in rows} == {"full", "baseline_no_memory"}
    assert all(r["run_id"] == "run" and r["status"] == "completed" for r in rows)
    assert model.calls == 3
    await pipeline.close()


async def test_c4_failed_scenario_marks_insufficient_data_before_teardown(tmp_path):
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    scn = {"scenario_id": "S1", "customer_phone": "0000000000", "calls": {"call_1": {"channel": "hotline"}}}
    rows = await run_all([scn], "baseline_no_memory", tmp_path / "trace.jsonl", "run",
                         agents([]), lambda _: None, c5=pipeline)
    assert rows == []
    async with pipeline.store.connection() as conn:
        calls = await (await conn.execute("SELECT status FROM c5_calls")).fetchall()
    assert len(calls) == 1 and calls[0]["status"] == "insufficient_data"
    await pipeline.close()
