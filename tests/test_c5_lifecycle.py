"""Synthetic C5 lifecycle regressions; all external services are faked."""
import asyncio
import contextlib
from argparse import Namespace
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from core.backoffice.improve import C5Pipeline, CallIdentity
from core.memory.consolidate import ConsolidateResult


def _identity():
    return CallIdentity("cli", "", "", "", "", "synthetic-session")


def _messages():
    return [HumanMessage("Is the synthetic item available?"), AIMessage("I do not know.")]


def _valid(*questions):
    return ConsolidateResult(open_questions_status="valid", open_questions=list(questions))


class EmptyModel:
    async def ainvoke(self, messages):
        return AIMessage('{"uncertain_cases": []}')


async def test_reopened_checkpoint_change_invalidates_completed_revision():
    call = _identity()
    messages = _messages()
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    (await pipeline.start(call))
    first = await pipeline.finish(call, messages, _valid("Is the synthetic item available?"), model=EmptyModel())
    assert first["revision"] == 1 and first["status"] == "completed"
    old_ids = first["candidates"]
    assert len(old_ids) == 1
    await pipeline.close()

    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    try:
        assert (await pipeline.start(call)) == 1
        assert await pipeline.finish(call, messages, _valid("ignored on replay")) == first

        class ResumedModel:
            async def ainvoke(self, messages):
                return AIMessage('{"uncertain_cases":[{"question":"What about the synthetic accessory?","turn":2,"answered_later_turn":null}]}')

        # Another consumer changed the checkpoint while C5 was closed; no mark_changed call.
        resumed = messages + [HumanMessage("What about the synthetic accessory?"), AIMessage("I cannot tell.")]
        result = await pipeline.finish(call, resumed, _valid("stale question"), model=ResumedModel())
        assert result["revision"] == 2 and result["status"] == "completed"
        assert result["candidates"] and result["candidates"] != old_ids
        assert [item["id"] for item in (await pipeline.candidates(call, revision=1))] == old_ids
        assert {item["id"] for item in (await pipeline.candidates(call))} == set(result["candidates"])
    finally:
        await pipeline.close()


async def test_cancelled_extraction_does_not_strand_processing(tmp_path):
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    call = _identity()
    (await pipeline.start(call))
    entered = asyncio.Event()
    blocked = asyncio.Event()

    class BlockingModel:
        async def ainvoke(self, messages):
            entered.set()
            await blocked.wait()
            raise AssertionError("cancelled model must not complete")

    class EmptyModel:
        async def ainvoke(self, messages):
            return AIMessage('{"uncertain_cases": []}')

    try:
        task = asyncio.create_task(pipeline.finish(call, _messages(), model=BlockingModel()))
        await entered.wait()
        assert (await pipeline.status(call))["status"] == "processing"
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert (await pipeline.status(call))["status"] != "processing"
        result = await pipeline.finish(call, _messages(), model=EmptyModel())
        assert result["status"] == "completed" and result["candidates"] == []
    finally:
        await pipeline.close()


async def test_restart_recovers_processing_and_retry_uses_same_revision():
    call = _identity()
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    (await pipeline.start(call))
    async with pipeline.store.connection() as conn:
        await conn.execute("UPDATE c5_calls SET status='processing', updated_at='2000-01-01'")
        await conn.execute("UPDATE c5_revisions SET status='processing', updated_at='2000-01-01'")
    await pipeline.close()

    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    try:
        state = (await pipeline.status(call))
        assert (state["revision"], state["status"], state["reason"]) == (1, "pending", "interrupted")
        async with pipeline.store.connection() as conn:
            for table in ("c5_calls", "c5_revisions"):
                row = await (await conn.execute(f"SELECT status, reason, updated_at FROM {table}")).fetchone()
                assert (row["status"], row["reason"]) == ("pending", "interrupted")
                assert row["updated_at"].year != 2000
        result = await pipeline.finish(call, _messages(), _valid("Synthetic question?"))
        assert (result["revision"], result["status"]) == (1, "completed")
    finally:
        await pipeline.close()


async def test_candidate_cli_exposes_review_gate_and_history(monkeypatch, capsys):
    import json
    import sys
    from core.backoffice.improve.__main__ import main
    from core.backoffice.improve.knowledge_gap import review

    call = _identity()
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    (await pipeline.start(call))
    first = await pipeline.finish(call, _messages(), _valid("Synthetic question?"))
    old_id = first["candidates"][0]
    await review(pipeline.store, old_id, "retrieval", "Synthetic review", "reviewer")
    (await pipeline.mark_changed(call))
    resumed = _messages() + [HumanMessage("Another synthetic question?"), AIMessage("I cannot tell.")]
    second = await pipeline.finish(call, resumed, model=EmptyModel(), interrupted=True)
    assert second["status"] == "pending"
    await pipeline.close()

    async def view(*options):
        monkeypatch.setattr(sys, "argv", ["c5", "--synthetic-authorized", "candidates", *options])
        assert await asyncio.to_thread(main) == 0
        return [json.loads(line) for line in capsys.readouterr().out.splitlines()]

    current = await view()
    assert current and all(row["call_status"] == "pending" and row["call_reason"] == "interrupted" for row in current)
    assert all(row["revision"] == row["current_revision"] == 2 for row in current)
    history = await view("--all-revisions", "--candidate-id", old_id)
    assert len(history) == 1
    assert (history[0]["revision"], history[0]["current_revision"], history[0]["revision_status"]) == (1, 2, "completed")
    assert history[0]["category"] == "retrieval" and history[0]["reviewer"] == "reviewer"
    assert history[0]["occurrences"]
    assert await view("--candidate-id", old_id) == []


class _LifecycleAgent:
    def __init__(self, events, failure):
        self.events = events
        self.failure = failure
        self.graph = self

    async def start_call(self, *args):
        self.events.append("start")
        return None

    async def respond_stream(self, *args):
        self.events.append("respond")
        if self.failure == "respond":
            raise RuntimeError("synthetic failure")
        yield "synthetic reply"

    async def end_call(self, *args):
        self.events.append("end")
        if self.failure == "end":
            raise RuntimeError("synthetic failure")
        return None

    def _config(self, session):
        return session

    async def aget_state(self, config):
        assert "teardown" not in self.events
        self.events.append("checkpoint")
        return SimpleNamespace(values={"messages": _messages()})

    async def turn_notes(self, session):
        return {}


class _RecordingC5:
    def __init__(self, events):
        self.events = events
        self.messages = None

    async def start(self, identity):
        self.events.append("c5_start")

    async def mark_changed(self, identity):
        pass

    async def finish(self, identity, messages, result=None, **kwargs):
        assert "teardown" not in self.events
        self.events.append("finish")
        self.messages = messages

    async def close(self):
        self.events.append("close")


@pytest.mark.parametrize("failure", ["respond", "end"])
async def test_c4_failure_hands_off_checkpoint_before_teardown(failure):
    from eval.runners.run_scenarios import run_scenario

    events = []
    agent = _LifecycleAgent(events, failure)
    c5 = _RecordingC5(events)

    @contextlib.asynccontextmanager
    async def make_agent(scn, config):
        try:
            yield agent, None
        finally:
            events.append("teardown")

    scenario = {"scenario_id": "synthetic", "customer_phone": "0000000000", "calls": {"call_1": {
        "channel": "hotline", "customer_turns": ["synthetic question"]}}}
    with pytest.raises(RuntimeError, match="synthetic failure"):
        await run_scenario(scenario, "baseline_no_memory", "run", make_agent, lambda _: None,
                           closing_turn=False, c5=c5)
    assert c5.messages == _messages()
    assert events.index("checkpoint") < events.index("finish") < events.index("teardown")


@pytest.mark.parametrize("failure", ["respond", "end"])
async def test_gateway_failure_hands_off_checkpoint_before_teardown(tmp_path, monkeypatch, failure):
    import core.backoffice.improve
    import gateway.cli as cli

    events = []
    agent = _LifecycleAgent(events, failure)
    c5 = _RecordingC5(events)

    @contextlib.contextmanager
    def mcp(*args, **kwargs):
        yield object()

    @contextlib.asynccontextmanager
    async def db():
        try:
            yield object()
        finally:
            events.append("teardown")

    monkeypatch.setattr(cli, "load_env_file", lambda: None)
    monkeypatch.setattr(cli, "local_servers", lambda **_: {})
    monkeypatch.setattr(cli, "tool_timeout_s", lambda: 1)
    monkeypatch.setattr(cli, "MCPClient", mcp)
    monkeypatch.setattr(cli, "open_db", db)
    monkeypatch.setattr(cli, "CallAgent", lambda *args, **kwargs: agent)
    monkeypatch.setattr(cli, "build_observer", lambda: object())
    async def open_c5(**kwargs):
        return c5
    monkeypatch.setattr(core.backoffice.improve, "C5Pipeline", SimpleNamespace(open=open_c5))
    inputs = iter(["synthetic question", "/quit"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(inputs))
    args = Namespace(session_id="synthetic-session", rag="none", phone="", zalo_id="", fb_id="",
                     on="2026-10-15", c5_synthetic=True, c5_db=tmp_path / "c5.sqlite")
    with pytest.raises(RuntimeError, match="synthetic failure"):
        await cli.run(args)
    assert c5.messages == _messages()
    assert events.index("checkpoint") < events.index("finish") < events.index("close") < events.index("teardown")


async def test_retry_same_checkpoint_keeps_revision_and_replaces_interrupted_candidates(tmp_path):
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    call = _identity()
    (await pipeline.start(call))
    await pipeline.finish(call, _messages(), _valid("first question"), model=EmptyModel())
    (await pipeline.mark_changed(call))
    resumed = _messages() + [HumanMessage("Another question?"), AIMessage("I cannot verify.")]

    class Broken:
        async def ainvoke(self, messages):
            raise RuntimeError("failure")

    failed = await pipeline.finish(call, resumed, model=Broken())
    assert (failed["revision"], failed["status"]) == (2, "failed")
    retry = await pipeline.finish(call, resumed, _valid("Another question?"), model=EmptyModel(), interrupted=True)
    assert (retry["revision"], retry["status"]) == (2, "pending")
    assert len(retry["candidates"]) == 2
    completed = await pipeline.finish(call, resumed, _valid(), model=EmptyModel())
    assert (completed["revision"], completed["status"]) == (2, "completed")
    assert len(completed["candidates"]) == 1  # previous uncertainty is retained
    await pipeline.close()


async def test_fallback_prompt_distinguishes_unknown_from_substantive_answer(tmp_path):
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    call = _identity()
    (await pipeline.start(call))

    class InspectModel:
        async def ainvoke(self, messages):
            assert "lacks information" in messages[0].text
            assert "substantive answer" in messages[0].text
            return AIMessage('{"uncertain_cases":[{"question":"Synthetic question?","turn":1,"answered_later_turn":null}]}')

    result = await pipeline.finish(call, _messages(), model=InspectModel())
    assert result["status"] == "completed" and len(result["candidates"]) == 1
    await pipeline.close()


async def test_c4_cancel_during_finish_hands_off_before_teardown():
    from eval.runners.run_scenarios import run_scenario

    events = []
    agent = _LifecycleAgent(events, "end")
    agent.end_call = lambda session: _return_none()
    c5 = _RecordingC5(events)
    calls = 0

    async def finish(identity, messages, result=None, **kwargs):
        nonlocal calls
        calls += 1
        events.append("finish")
        if calls == 1:
            raise asyncio.CancelledError()
        assert kwargs["interrupted"] is True
        assert "teardown" not in events

    async def _return_none():
        return None

    c5.finish = finish

    @contextlib.asynccontextmanager
    async def make_agent(scn, config):
        try:
            yield agent, None
        finally:
            events.append("teardown")

    # No turns means there is no unrelated trace machinery to interfere with finalization.
    scenario = {"scenario_id": "synthetic", "customer_phone": "0000000000",
                "calls": {"call_1": {"channel": "hotline", "customer_turns": []}}}
    with pytest.raises(asyncio.CancelledError):
        await run_scenario(scenario, "baseline_no_memory", "run", make_agent, lambda _: None,
                           closing_turn=False, c5=c5)
    assert calls == 2 and events[-1] == "teardown"


@pytest.mark.parametrize("entrypoint", ["cli", "eval", "samples"])
def test_entrypoints_use_python311_compatible_runner(entrypoint, tmp_path, monkeypatch):
    import sys
    import gateway.cli as cli
    import run_eval
    from eval.runners import run_samples

    seen = []

    async def run(args):
        seen.append(asyncio.get_running_loop())
        return 17

    # Python 3.11's asyncio.run has no loop_factory argument.
    def python311_run(main, *, debug=None):
        try:
            raise AssertionError("Entrypoints must use Runner for their loop factory")
        finally:
            main.close()

    monkeypatch.setattr(asyncio, "run", python311_run)
    if entrypoint == "cli":
        module, function, argv = cli, "run", ["harness-chat", "--rag", "none"]
    elif entrypoint == "eval":
        module, function, argv = run_eval, "amain", [
            "run_eval.py", "--scenarios", str(tmp_path), "--config", "full",
            "--out", str(tmp_path / "trace.jsonl"), "--rag", "none",
        ]
    else:
        module, function, argv = run_samples, "amain", ["run_samples.py", str(tmp_path), "--rag", "none"]
    monkeypatch.setattr(module, function, run)
    monkeypatch.setattr(sys, "argv", argv)
    result = module.main()
    assert len(seen) == 1 and seen[0].is_closed()
    assert result == (None if entrypoint == "cli" else 17)
