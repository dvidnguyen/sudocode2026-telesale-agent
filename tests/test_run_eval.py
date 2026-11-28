"""C.4 runner: scenario → calls → trace rows in BTC's format, without an LLM or Postgres."""
from __future__ import annotations

import contextlib
import json
from pathlib import Path

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

import run_eval
from app import CallAgent
from core.identity.decide import FakeDecider
from core.memory.connect import MemoryDB
from eval.runners import trace
from eval.runners.run_scenarios import (
    call_dates, customer_turns, identity_of, input_mode, load_scenarios, run_all, run_scenario,
)
from tests.fakes import StreamToolCalls

SAMPLES = Path("BTC-Data-Vong1-TEAMS/test_set/public_sample")


class FakeToolModel(StreamToolCalls, GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def agents(messages):
    """`make_agent` over a scripted model: no MCP subprocess, no long-term memory."""

    @contextlib.asynccontextmanager
    async def make_agent(scn, config):
        model = FakeToolModel(messages=iter(messages))
        agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), model=model,
                          decider=FakeDecider(), memory_enabled=(config == "full"))
        agent.harness_filler = False  # scripted model: deterministic replies
        yield agent, None

    return make_agent


# ----------------------------------------------------------------------------- scenario fields
def test_call_dates_from_call_date_and_days_later():
    calls = {"call_1": {}, "call_2": {"days_later": 2}, "call_3": {"call_date": "2026-11-01"}, "call_4": {"days_later": 1}}
    assert call_dates(calls) == {"call_1": "2026-10-15", "call_2": "2026-10-17", "call_3": "2026-11-01", "call_4": "2026-11-02"}


def test_identity_follows_the_channel():
    scn = {"customer_phone": "0984726714"}
    assert identity_of(scn, {}) == ({"phone": "0984726714"}, "hotline")
    assert identity_of(scn, {"channel": "chat_fanpage", "channel_identity": "fb.hoa.479"}) == ({"fb_id": "fb.hoa.479"}, "chat_fanpage")
    assert identity_of(scn, {"channel": "zalo_oa", "channel_identity": "zalo_hoa73"}) == ({"zalo_id": "zalo_hoa73"}, "zalo_oa")
    assert identity_of(scn, {"channel": "zalo_oa"}) == ({"phone": "0984726714"}, "zalo_oa")


def test_asr_turns_are_taken_when_present():
    call = {"customer_turns": ["Còn hàng không em?"], "customer_turns_asr": ["con hang k e"], "input_mode": "chat_teencode"}
    assert customer_turns(call) == ["con hang k e"]
    assert input_mode(call) == "chat_teencode"
    assert input_mode({"customer_turns": ["x"]}) == "clean"
    assert input_mode({"customer_turns": ["x"], "customer_turns_asr": ["y"]}) == "clean"  # mode missing: not counted


def test_load_scenarios_skips_underscore_files_and_filters(tmp_path):
    for name, sid in (("A.json", "A"), ("_notes.json", "N"), ("B.json", "B")):
        (tmp_path / name).write_text(json.dumps({"scenario_id": sid, "calls": {}}), encoding="utf-8")
    assert [s["scenario_id"] for s in load_scenarios(tmp_path)] == ["A", "B"]
    assert [s["scenario_id"] for s in load_scenarios(tmp_path, {"B"})] == ["B"]


# ----------------------------------------------------------------------------- trace rows
def test_memory_writes_land_on_their_turn_with_btc_source():
    rows = [{"turn": 1, "memory_writes": []}, {"turn": 2, "memory_writes": []}]
    writes = [{"key": "size", "value": "L", "op": "set", "source": "run-S1-call_1#turn2", "customer_id": "C001"},
              {"key": "blocker", "value": "hỏi chồng", "op": "set", "source": "run-S1-call_1#end", "customer_id": "C001"},
              {"key": "color", "value": "be", "op": "supersede", "source": "run-S1-call_1#turn9", "customer_id": "C001"}]
    trace.attach_writes(rows, writes, "call_1")
    assert rows[0]["memory_writes"] == []
    assert [w["source"] for w in rows[1]["memory_writes"]] == ["call_1#turn2", "call_1#end", "call_1#turn9"]
    assert rows[1]["memory_writes"][0]["key"] == "size"


def test_row_validates_against_btc_schema():
    row = trace.make_row(run_id="r", config="full", scenario_id="S", call="call_1", turn=1, customer_text="alo",
                         agent_text="Dạ em nghe ạ.", notes={}, tool_calls=[], ttft_ms=100, total_ms=200,
                         input_mode="clean", extra={"ttft_content_ms": None, "_x": 1})
    assert trace.problems(row) == []
    assert row["_ttft_content_ms"] is None and row["_x"] == 1
    bad = {**row, "call": "call_9", "latency": {"ttft_ms": 1}}
    assert len(trace.problems(bad)) == 2
    assert trace.tool_name("order__create") == "order.create"


# ----------------------------------------------------------------------------- end to end (fake model)
async def test_sample_01_runs_through_both_calls(tmp_path):
    scn = load_scenarios(SAMPLES, {"SAMPLE-01"})[0]
    messages = [AIMessage("Dạ em chào chị Hoa ạ.")] * 4 + [AIMessage("Dạ em chào chị ạ.")] + [  # 4 turns + closing turn
        AIMessage("Dạ em nhớ rồi ạ."),
        AIMessage("Dạ vẫn vậy ạ."),
        AIMessage("", tool_calls=[{"name": "inventory__check", "args": {"sku": "SKU-AP-Y"}, "id": "c1"}]),
        AIMessage("Dạ còn hàng, em lên đơn ạ."),
        AIMessage("Dạ em cảm ơn chị ạ."),  # closing turn of call_2
    ]
    log = []
    rows = await run_scenario(scn, "full", "run1", agents(messages), log.append)

    # BTC 11/2026: one extra agent turn per call after the customer's last line, customer_text ""
    assert [(r["call"], r["turn"]) for r in rows] == [("call_1", i) for i in range(1, 6)] + [("call_2", i) for i in range(1, 5)]
    assert all(trace.problems(r) == [] for r in rows)
    assert {r["config"] for r in rows} == {"full"} and {r["customer_input_mode"] for r in rows} == {"clean"}
    assert rows[0]["customer_text"] == scn["calls"]["call_1"]["customer_turns"][0]
    assert rows[4]["customer_text"] == "" and rows[4]["_closing_turn"] is True and rows[3]["_closing_turn"] is False
    assert rows[5]["call_brief_latency_ms"] is not None and "call_brief_latency_ms" not in rows[0]
    assert rows[-2]["tool_calls"][0]["name"] == "inventory.check"
    assert rows[-2]["tool_calls"][0]["result"]["in_stock"] is True
    assert rows[-2]["agent_text"] == "Dạ còn hàng, em lên đơn ạ."
    assert rows[-1]["customer_text"] == "" and rows[-1]["agent_text"] == "Dạ em cảm ơn chị ạ."
    assert any("call_2 on=2026-10-17" in line for line in log)

    without = await run_scenario(scn, "full", "run2", agents(messages), log.append, closing_turn=False)
    assert len(without) == 7 and not any(r["customer_text"] == "" for r in without)


async def test_seed_history_scenario_runs_in_full(tmp_path):
    """A scenario with seed_history must not crash in full (J033 / J034, 2026-11-15: a local shadowed `customer`)."""
    scn = load_scenarios(SAMPLES, {"SAMPLE-01"})[0]
    scn["calls"]["call_1"]["seed_history"] = [{"session_id": "OLD-1", "date": "2026-10-01", "channel": "hotline",
                                                "summary": "hỏi AirPure Y", "outcome": "hen_goi_lai"}]
    n = sum(len(customer_turns(c)) + 1 for c in scn["calls"].values())
    rows = await run_scenario(scn, "full", "run1", agents([AIMessage("Dạ vâng ạ.")] * n), lambda m: None)
    assert len(rows) == n


async def test_asr_scenario_feeds_the_asr_turns(tmp_path):
    scn = load_scenarios(SAMPLES, {"SAMPLE-06"})[0]  # both calls carry an ASR / teencode version
    n = sum(len(customer_turns(c)) + 1 for c in scn["calls"].values())  # + closing turn per call
    rows = await run_scenario(scn, "baseline_no_memory", "run1", agents([AIMessage("Dạ vâng ạ.")] * n), lambda m: None)
    for name, call in scn["calls"].items():
        call_rows = [r for r in rows if r["call"] == name]
        assert [r["customer_text"] for r in call_rows] == call["customer_turns_asr"] + [""]
        assert {r["customer_input_mode"] for r in call_rows} == {call["input_mode"]}
    assert {r["customer_input_mode"] for r in rows} == {"asr_transcript", "chat_teencode"}


async def test_run_all_writes_jsonl_and_survives_a_crash(tmp_path):
    scenarios = load_scenarios(SAMPLES, {"SAMPLE-01", "SAMPLE-02"})
    scenarios[0] = {**scenarios[0], "calls": {"call_1": {"customer_turns": ["alo"], "channel": "hotline"}}}
    scenarios[1] = {**scenarios[1], "calls": {"call_1": {}}}  # no customer_turns: KeyError inside the runner
    out = tmp_path / "full.jsonl"
    log = []
    rows = await run_all(scenarios, "full", out, "run1", agents([AIMessage("Dạ em nghe ạ."), AIMessage("Dạ em chào ạ.")]), log.append)
    assert len(rows) == 2 and trace.read_jsonl(out) == rows  # "alo" + the closing turn
    assert any("SAMPLE-02 full crashed: KeyError" in line for line in log)


def test_run_eval_cli_takes_btc_arguments():
    args = run_eval.parse_args(["--scenarios", "x", "--config", "baseline_no_memory", "--out", "t.jsonl"])
    assert (str(args.scenarios), args.config, str(args.out), args.rag) == ("x", "baseline_no_memory", "t.jsonl", "sparse_colbert")


def test_file_logger_creates_the_output_folder(tmp_path):
    from eval.runners.run_scenarios import file_logger

    log_path = tmp_path / "runs" / "new" / "full.jsonl.log"  # README command on a fresh clone: runs/ does not exist
    file_logger(log_path)("== start")
    assert log_path.read_text(encoding="utf-8") == "== start\n"


def test_trace_records_the_arguments_the_tool_actually_sent():
    """dev91 J077 / J084 / J122: the order was created with SKU-SS-AX40 but the trace showed the model's "Samsung-AX40"."""
    from langchain_core.messages import HumanMessage, ToolMessage

    sent = {"sku": "SKU-SS-AX40", "qty": 1, "price_vnd": 6490000, "payment": "bank"}
    msgs = [HumanMessage("chốt nhé"),
            AIMessage("", tool_calls=[{"id": "1", "name": "order__create", "args": {"sku": "Samsung-AX40", "price_vnd": 6490000}}]),
            ToolMessage(json.dumps({"order_id": "OD1", "_skus": ["SKU-SS-AX40"], "_args": sent}), tool_call_id="1"),
            AIMessage("Dạ em lên đơn rồi ạ.")]
    rows = trace.tool_rows(msgs)
    assert rows[0]["name"] == "order.create" and rows[0]["args"] == sent


# ----------------------------------------------------------------------------- RAG probe before a run
class _Client:
    def __init__(self, reply):
        self.reply = reply

    async def call(self, server, tool, args, timeout_s=None):
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


@pytest.mark.parametrize("reply, problem", [
    ({"docs": [{"chunk_id": "DT-01"}]}, None),
    ({"docs": []}, "probe search returned no documents"),
    ({"docs": [], "error": "ConnectError"}, "ConnectError"),
    (ConnectionError("down"), "ConnectionError"),
])
async def test_rag_probe_reports_a_broken_mcp_retriever(reply, problem):
    from core.mcp.proxies import KnowledgeProxy

    found = await run_eval.rag_problem(KnowledgeProxy(_Client(reply), variant="sparse_colbert"))
    assert found is None if problem is None else found.startswith(problem)


async def test_rag_probe_in_process_and_off():
    from core.knowledge.retriever import FakeRetriever

    class Ready(FakeRetriever):
        def warm_up(self):
            pass

    assert await run_eval.rag_problem(None) is None  # --rag none
    assert await run_eval.rag_problem(Ready(docs=[{"chunk_id": "DT-01"}])) is None
    assert (await run_eval.rag_problem(Ready())).startswith("probe search")
    assert await run_eval.rag_problem(FakeRetriever()) == "AttributeError"  # cannot load: reported, not raised


# ----------------------------------------------------------------------------- executed arguments in the trace
def test_trace_lists_only_sent_write_calls_with_the_harness_arguments():
    """BTC schemas/tools.schema.json + handoff_brief.schema.json; answers 11/2026: refused calls are not listed."""
    from langchain_core.messages import HumanMessage, ToolMessage

    calls = [{"id": "q", "name": "pricing__get_quote", "args": {"sku": "SKU-AP-X"}},
             {"id": "a", "name": "schedule__callback", "args": {"callback_at": "2026-10-16T10:00"}},
             {"id": "b", "name": "handoff__transfer", "args": {"brief": {"escalation_reason": "khac"}}},
             {"id": "c", "name": "order__create", "args": {"sku": "SKU-AP-X"}}]
    replies = {"q": {}, "a": {"callback_id": "CB1"}, "b": {"ticket_id": "HT1"}, "c": {"error": "qty_mismatch"}}
    msgs = [HumanMessage("alo"), AIMessage("", tool_calls=calls),
            *[ToolMessage(json.dumps(r), tool_call_id=i) for i, r in replies.items()]]
    brief = {"escalation_reason": "khac", "customer_phone": "0901234567", "generated_at": "2026-10-15T09:00:00"}
    sent = {"a": {"customer_phone": "0901234567"}, "b": {"brief": brief}}

    rows = trace.tool_rows(msgs, sent)
    assert [r["name"] for r in rows] == ["pricing.get_quote", "schedule.callback", "handoff.transfer"]
    assert rows[1]["args"] == {"callback_at": "2026-10-16T10:00", "customer_phone": "0901234567"}
    assert rows[2]["args"] == {"brief": brief}
    assert trace.refused_rows(msgs, sent) == [{"name": "order.create", "args": {"sku": "SKU-AP-X"}, "error": "qty_mismatch"}]
    assert len(trace.tool_rows(msgs)) == 4 and trace.refused_rows(msgs, None) == []  # not recording: nothing dropped


def test_trace_names_the_agent_model_of_the_runtime_file(monkeypatch):
    """The label must come from HARNESS_RUNTIME, not from the web UI's OPENAI_MODEL default."""
    from eval.runners.run_scenarios import agent_label

    for name, value in (("HARNESS_PROVIDER", "openai"), ("OPENAI_MODEL", "gpt-4o-mini"),
                        ("HARNESS_RUNTIME", "config/runtime.json")):
        monkeypatch.setenv(name, value)
    for name in ("HARNESS_OBSERVER_PROVIDER", "HARNESS_OBSERVER_MODEL", "HARNESS_JUDGE_VERIFY",
                 "HARNESS_JUDGE_APPROVE", "TYPESAFE_MODEL", "HARNESS_RAG", "HARNESS_FILLER"):
        monkeypatch.setenv(name, "")  # stored_runtime mirrors the file into these: restored after the test
    assert agent_label() == "openai/gpt-4.1-mini"
