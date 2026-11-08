"""Run BTC's public sample scenarios through the real harness (DeepSeek + MCP stdio servers) for both
configs, write BTC-format traces, then score with BTC's reference_eval.py.

    .venv/bin/python eval/runners/run_samples.py eval/runs/<date> [--rag] [--only SAMPLE-01,SAMPLE-05]
                                                                 [--config full|baseline_no_memory]

Prototype of the C.4 runner (`run_eval.py --scenarios <dir> --config … --out trace.jsonl`): one throwaway
Postgres schema per scenario, identity from channel / channel_identity (Zalo without an id = phone), call
dates from call_date / days_later, customer_turns_asr when present, trace fields from the checkpoint and
turn_notes, memory_writes from end_call. Needs DEEPSEEK_API_KEY and HARNESS_POSTGRES_URI in .env.
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
import uuid
from datetime import date, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
os.chdir(REPO)
os.environ["LANGSMITH_TRACING"] = "false"

from config.env import load_env_file  # noqa: E402

load_env_file()

import psycopg  # noqa: E402
from langchain_core.messages import AIMessage, ToolMessage  # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402

from app import CallAgent  # noqa: E402
from core.loop.llm import build_model  # noqa: E402
from core.loop.observe import turn_messages  # noqa: E402
from core.mcp.client import MCPClient  # noqa: E402
from core.mcp.servers import local_servers, tool_timeout_s  # noqa: E402
from core.memory.connect import MemoryDB  # noqa: E402

SAMPLES = REPO / "BTC-Data-Vong1-TEAMS" / "test_set" / "public_sample"
REF_DATE = "2026-10-15"
BASE_URI = os.environ["HARNESS_POSTGRES_URI"]


def identity_of(scn: dict, call: dict) -> tuple[dict, str]:
    channel = call.get("channel", "hotline")
    ident = call.get("channel_identity")
    if channel == "chat_fanpage" and ident:
        return {"fb_id": ident}, channel
    if channel == "zalo_oa" and ident:
        return {"zalo_id": ident}, channel
    return {"phone": scn["customer_phone"]}, channel  # Zalo without an id: the account is phone-based


def input_mode(call: dict) -> str:
    mode = call.get("input_mode")
    if call.get("customer_turns_asr") and mode in ("asr_transcript", "chat_teencode"):
        return mode
    return "clean"


async def fresh_schema() -> tuple[str, str]:
    schema = f"eval_{uuid.uuid4().hex[:10]}"
    admin = await psycopg.AsyncConnection.connect(BASE_URI, autocommit=True, connect_timeout=5)
    await admin.execute(f"CREATE SCHEMA {schema}")
    await admin.close()
    sep = "&" if "?" in BASE_URI else "?"
    return schema, f"{BASE_URI}{sep}options=-csearch_path%3D{schema}"


async def drop_schema(schema: str) -> None:
    admin = await psycopg.AsyncConnection.connect(BASE_URI, autocommit=True, connect_timeout=5)
    await admin.execute(f"DROP SCHEMA {schema} CASCADE")
    await admin.close()


def tool_rows(messages) -> list[dict]:
    _, turn = turn_messages(messages)
    results = {m.tool_call_id: m.content for m in turn if isinstance(m, ToolMessage)}
    out = []
    for m in turn:
        if isinstance(m, AIMessage):
            for c in m.tool_calls:
                try:
                    result = json.loads(results.get(c["id"], "{}"))
                except (TypeError, ValueError):
                    result = {"text": results.get(c["id"])}
                out.append({"name": c["name"].replace("__", "."), "args": c["args"], "result": result})
    return out


async def run_scenario(scn: dict, config: str, run_id: str, observer, retriever, log) -> list[dict]:
    sid = scn["scenario_id"]
    schema, uri = await fresh_schema()
    rows: list[dict] = []
    try:
        with MCPClient(local_servers(env_overrides={"HARNESS_POSTGRES_URI": uri}), timeout_s=tool_timeout_s()) as mcp:
            agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), mcp=mcp,
                              memory_enabled=(config == "full"), observer=observer, retriever=retriever)
            prev: date | None = None
            for call_name, call in scn["calls"].items():
                on = call.get("call_date") or (
                    (prev + timedelta(days=int(call.get("days_later", 0)))).isoformat() if prev else REF_DATE)
                prev = date.fromisoformat(on)
                session = f"{run_id}-{sid}-{call_name}"
                identity, channel = identity_of(scn, call)
                t0 = time.perf_counter()
                brief = await agent.start_call(session, identity, on, channel)
                brief_ms = brief.get("latency_ms") if brief else round((time.perf_counter() - t0) * 1000)
                turns = call.get("customer_turns_asr") or call["customer_turns"]
                mode = input_mode(call)
                log(f"[{config}] {sid} {call_name} on={on} channel={channel} brief={'yes' if brief else 'no'} ({brief_ms} ms)")
                for i, text in enumerate(turns, 1):
                    t0, first = time.perf_counter(), None
                    chunks = []
                    async for chunk in agent.respond_stream(session, text):
                        if first is None:
                            first = time.perf_counter()
                        chunks.append(chunk)
                    total_ms = round((time.perf_counter() - t0) * 1000)
                    ttft_ms = round(((first or time.perf_counter()) - t0) * 1000)
                    state0 = (await agent.graph.aget_state({"configurable": {"thread_id": session}})).values
                    reply = "".join(chunks).strip() or state0["messages"][-1].text  # what the customer heard
                    notes = (await agent.turn_notes(session)).get(str(i), {})
                    state = (await agent.graph.aget_state({"configurable": {"thread_id": session}})).values
                    calls = tool_rows(state.get("messages", []))
                    last_ai = state["messages"][-1]
                    rows.append({
                        "run_id": run_id, "config": config, "scenario_id": sid, "call": call_name, "turn": i,
                        "customer_text": text, "agent_text": reply,
                        "questions": notes.get("questions", []), "facts_used": notes.get("facts_used", []),
                        "claims": notes.get("claims", []), "tool_calls": calls,
                        "latency": {"ttft_ms": ttft_ms, "total_ms": total_ms},
                        "_streamed": "".join(chunks),
                        "call_brief_latency_ms": brief_ms if (i == 1 and call_name != "call_1") else None,
                        "memory_writes": [], "customer_input_mode": mode,
                        "_intent": notes.get("intent"), "_note_source": notes.get("source"),
                        "_fallback": getattr(last_ai, "response_metadata", {}).get("fallback"),
                    })
                    log(f"    T{i} ttft {ttft_ms} / total {total_ms} ms | tools={[c['name'] for c in calls]} | {reply[:100]}")
                result = await agent.end_call(session)
                if rows and rows[-1]["scenario_id"] == sid and rows[-1]["call"] == call_name:
                    rows[-1]["memory_writes"] = list(getattr(result, "writes", []) or [])
                log(f"    end_call: outcome={getattr(result, 'outcome', None)} writes={len(getattr(result, 'writes', []) or [])}")
    finally:
        await drop_schema(schema)
    return rows


async def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    args = sys.argv[2:]
    only = None
    configs = ["full", "baseline_no_memory"]
    if "--only" in args:
        only = set(args[args.index("--only") + 1].split(","))
    if "--config" in args:
        configs = [args[args.index("--config") + 1]]
    retriever = None
    if "--rag" in args:
        from core.loop.knowledge import QdrantRetriever

        retriever = QdrantRetriever.named("sparse_colbert")
        retriever.warm_up()
    logf = (out / "run.log").open("a", encoding="utf-8")

    def log(msg: str) -> None:
        print(msg, flush=True)
        logf.write(msg + "\n")
        logf.flush()

    scenarios = [json.load(open(f, encoding="utf-8")) for f in sorted(SAMPLES.glob("*.json"))]
    if only:
        scenarios = [s for s in scenarios if s["scenario_id"] in only]
    observer = build_model()
    run_id = time.strftime("%Y%m%d-%H%M")
    for config in configs:
        rows = []
        for scn in scenarios:
            try:
                rows += await run_scenario(scn, config, run_id, observer, retriever, log)
            except Exception as exc:
                log(f"!! {scn['scenario_id']} {config} crashed: {type(exc).__name__}: {exc}")
        with (out / f"{config}.jsonl").open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        log(f"== wrote {len(rows)} rows → {out / f'{config}.jsonl'}")
    if set(configs) == {"full", "baseline_no_memory"}:
        cmd = [sys.executable, str(REPO / "BTC-Data-Vong1-TEAMS/eval/reference_eval.py"), "--scenarios", str(SAMPLES),
               "--trace", str(out / "full.jsonl"), "--baseline", str(out / "baseline_no_memory.jsonl"),
               "--out", str(out / "report.json")]
        log("== " + " ".join(cmd))
        res = subprocess.run(cmd, capture_output=True, text=True)
        log(res.stdout + res.stderr)


if __name__ == "__main__":
    asyncio.run(main())
