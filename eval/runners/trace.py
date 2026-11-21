"""Trace lines in BTC's format (`schemas/trace_log.schema.json`): one JSONL row per agent turn.

The row is built from what the harness already has after a turn: the checkpoint messages (tool calls and
results), `turn_notes` (questions, claims, facts_used from `core/agent/observe.py`), `stream_stats` (TTFT) and,
after `end_call`, the `memory_writes` of the call. Rows are validated against the BTC schema before they are
written; keys starting with `_` are ours (debug / extra measurements) and are ignored by `reference_eval.py`.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage

from core.agent.observe import turn_messages

REPO = Path(__file__).resolve().parents[2]
SCHEMA_PATH = REPO / "BTC-Data-Vong1-TEAMS" / "schemas" / "trace_log.schema.json"
CONFIGS = ("full", "baseline_no_memory")
SOURCE_RX = re.compile(r"#(turn(\d+)|end)$")


@lru_cache(maxsize=1)
def validator() -> Draft202012Validator:
    return Draft202012Validator(json.loads(SCHEMA_PATH.read_text(encoding="utf-8")))


def tool_name(name: str) -> str:
    """Harness tool names use `__` (OpenAI-style function names reject dots); BTC traces use `order.create`."""
    return name.replace("__", ".")


def tool_rows(messages: list[BaseMessage]) -> list[dict]:
    """`tool_calls` of the last turn: [{"name": "order.create", "args", "result"}] in call order."""
    _, turn = turn_messages(messages)
    results = {m.tool_call_id: m.content for m in turn if isinstance(m, ToolMessage)}
    out = []
    for m in turn:
        if isinstance(m, AIMessage):
            for c in m.tool_calls:
                raw = results.get(c["id"], "{}")
                try:
                    result = json.loads(raw)
                except (TypeError, ValueError):
                    result = {"text": raw}
                # a tool that resolved the model's arguments (order__create: "AF-6L" → SKU-AF-6L) reports what it
                # actually sent in `_args`; the trace shows that call
                args = result.get("_args") if isinstance(result, dict) and isinstance(result.get("_args"), dict) else c["args"]
                out.append({"name": tool_name(c["name"]), "args": args, "result": result})
    return out


def make_row(*, run_id: str, config: str, scenario_id: str, call: str, turn: int, customer_text: str,
             agent_text: str, notes: dict, tool_calls: list[dict], ttft_ms: int, total_ms: int,
             input_mode: str, call_brief_latency_ms: int | None = None, extra: dict | None = None) -> dict:
    """One trace line. `notes` = the turn's entry of `CallAgent.turn_notes`. `memory_writes` is filled after
    `end_call` (`attach_writes`)."""
    row = {
        "run_id": run_id, "config": config, "scenario_id": scenario_id, "call": call, "turn": turn,
        "customer_text": customer_text, "agent_text": agent_text,
        "questions": list(notes.get("questions", [])), "facts_used": list(notes.get("facts_used", [])),
        "claims": list(notes.get("claims", [])), "tool_calls": tool_calls,
        "latency": {"ttft_ms": int(ttft_ms), "total_ms": int(total_ms), "ttfa_ms": None},
        "memory_writes": [], "customer_input_mode": input_mode,
    }
    if call_brief_latency_ms is not None:
        row["call_brief_latency_ms"] = int(call_brief_latency_ms)
    for k, v in (extra or {}).items():
        row[k if k.startswith("_") else f"_{k}"] = v
    return row


def attach_writes(rows: list[dict], writes: list[dict], call: str) -> None:
    """Put the call's `memory_writes` (from `ConsolidateResult.writes`) on the turn each write came from.

    `source` in the harness is `<session_id>#turn<n>` or `<session_id>#end`; BTC wants `call_1#turn3`. Writes
    made at the end of the call (LLM summary pass) go on the last turn with source `call_n#end`.
    """
    if not rows:
        return
    by_turn = {r["turn"]: r for r in rows}
    last = rows[-1]
    for w in writes:
        m = SOURCE_RX.search(str(w.get("source", "")))
        turn = int(m.group(2)) if m and m.group(2) else None
        target = by_turn.get(turn, last)
        tag = f"turn{turn}" if turn in by_turn else ("end" if not turn else f"turn{turn}")
        target["memory_writes"].append({**w, "source": f"{call}#{tag}"})


def problems(row: dict) -> list[str]:
    """Schema violations of one row (empty = valid)."""
    return [f"{'/'.join(str(p) for p in e.absolute_path) or '<root>'}: {e.message}"
            for e in validator().iter_errors(row)]


def write_jsonl(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]
