"""Run a directory of BTC scenarios (`schemas/scenario_format.md`) through `CallAgent` and write the trace.

Used by `run_eval.py` (the entry point BTC runs) and `run_samples.py`. For each scenario and each `call_n`:
date from `call_date` / `days_later` (call_1 defaults to the BTC reference date), identity from `channel` /
`channel_identity`, `seed_history` loaded into long-term memory before call_1 (config `full` only), then
`start_call` → one `respond_stream` per customer turn (`customer_turns_asr` when present) → one closing agent turn
with an empty `customer_text` (BTC 11/2026; `closing_turn=False` to skip) → `end_call`.
Each scenario runs on a fresh memory (throwaway Postgres schema) and fresh mock tool state, so scenarios do
not see each other and the baseline really has no memory.

`make_agent(scenario, config)` is an async context manager yielding `(CallAgent, LongTermMemory | None)`;
`production_agents(...)` is the real one (configured models, MCP stdio servers, Postgres). Tests pass a fake.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
import time
import uuid
from datetime import date, timedelta
from pathlib import Path
from typing import AsyncIterator, Callable

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

from app import CallAgent
from core.observability import sent, timing, usage
from core.identity import resolve
from core.agent.nodes import ProviderUnavailable
from core.agent.observe import turn_messages
from core.llm.factory import model_label, observer_label
from core.agent.observe import observe_version
from core.agent.prompts import PLAYBOOK_VERSION
from core.memory import LongTermMemory
from core.memory.config import CHANNELS, FACT_TTL_DAYS, OUTCOMES
from core.memory.connect import MemoryDB
from eval.runners import trace

logger = logging.getLogger(__name__)

REF_DATE = "2026-10-15"  # BTC reference_date: call_1 without call_date
CONFIGS = trace.CONFIGS
Log = Callable[[str], None]


# ----------------------------------------------------------------------------- scenario files
def load_scenarios(folder: Path, only: set[str] | None = None) -> list[dict]:
    """Scenario files of a folder (names starting with `_` are skipped, as in reference_eval.py)."""
    out = []
    for f in sorted(Path(folder).glob("*.json")):
        if f.name.startswith("_"):
            continue
        scn = json.loads(f.read_text(encoding="utf-8"))
        if only is None or scn["scenario_id"] in only:
            out.append(scn)
    return out


def call_dates(calls: dict) -> dict[str, str]:
    """Date of each call: `call_date`, else the previous call's date + `days_later` (call_1: REF_DATE)."""
    out, prev = {}, None
    for name, call in calls.items():
        if call.get("call_date"):
            on = call["call_date"]
        elif prev:
            on = (date.fromisoformat(prev) + timedelta(days=int(call.get("days_later", 0)))).isoformat()
        else:
            on = (date.fromisoformat(REF_DATE) + timedelta(days=int(call.get("days_later", 0)))).isoformat()
        out[name] = prev = on
    return out


def identity_of(scn: dict, call: dict) -> tuple[dict, str]:
    """Gateway identity for the call: Fanpage / Zalo id when the scenario gives one, else the phone."""
    channel = call.get("channel") or "hotline"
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


def customer_turns(call: dict) -> list[str]:
    """The system must take the ASR / teencode version when the scenario has one."""
    return list(call.get("customer_turns_asr") or call["customer_turns"])


# ----------------------------------------------------------------------------- seed history
def _tokens(turn_msgs: list, by_role: dict | None = None) -> dict | None:
    """Tokens of one turn for cost tracking (`eval.runners.cost`).

    `input` / `output`: the agent model, from the kept messages' usage metadata (older traces have only these).
    `by_role`: every model call of the turn as metered by `CallAgent.usage` (agent incl. dropped drafts and
    regenerations, decider, observer; extractor on the last turn of a call), {"input", "output", "cached", "calls"}.
    """
    tot = {"input": 0, "output": 0}
    for m in turn_msgs:
        u = getattr(m, "usage_metadata", None) or {}
        tot["input"] += int(u.get("input_tokens") or 0)
        tot["output"] += int(u.get("output_tokens") or 0)
    if by_role:
        tot["by_role"] = by_role
    return tot if tot["input"] or tot["output"] or by_role else None


def _usage(agent, session: str) -> dict:
    """`CallAgent.usage` when the agent has it (test doubles may not)."""
    get = getattr(agent, "usage", None)
    return get(session) if callable(get) else {}


def seed_of(scn: dict) -> list[dict]:
    """`seed_history` of a scenario: a call_1 field (scenario_format.md) or, in older files, a top-level key."""
    return (scn["calls"].get("call_1") or {}).get("seed_history") or scn.get("seed_history") or []


ADDRESS_RX = re.compile(r"địa chỉ(?: giao)?(?: hàng)?\s*(?:là|:)\s*([^.;]+?)(?=$|[.;]|, (?:khách|giá|hẹn|phòng))", re.I)
AREA_RX = re.compile(r"(\d{1,3})\s*(?:m²|m2)", re.I)


def seed_facts(session: dict) -> list[dict]:
    """[{field, value, as_of}] of one seed session. BTC `facts` is a list of {field, value, as_of} (also accepted: a
    {field: value} dict); empty or missing → extracted from `summary` (address, room area). `as_of` defaults to the
    session date."""
    on = session.get("date") or session.get("call_date") or REF_DATE
    raw = session.get("facts") or []
    if isinstance(raw, dict):
        raw = [{"field": k, "value": v} for k, v in raw.items()]
    out = [{"field": f.get("field"), "value": f.get("value"), "as_of": f.get("as_of") or on} for f in raw]
    if not out:
        text = session.get("summary") or ""
        if m := ADDRESS_RX.search(text):
            out.append({"field": "address", "value": m.group(1).strip(), "as_of": on})
        if m := AREA_RX.search(text):
            out.append({"field": "room_area_m2", "value": m.group(1), "as_of": on})
    return out


async def seed_history(memory: LongTermMemory, customer_id: str, sessions: list[dict], log: Log) -> int:
    """Load a scenario's `seed_history` into long-term memory as closed episodes (before call_1).

    BTC shape (answers 11/2026): old sessions in time order with the CRM fields (`session_id`, `date`, `channel`,
    `summary`, `outcome`) plus `facts` [{field, value, as_of}] (may be empty: then taken from `summary`). Two facts of
    one field that disagree → the newest `as_of` wins (no `as_of` → the session date), so facts are applied in `as_of`
    order whatever the order of the sessions. `interest_sku` becomes a `product_advised` event; the other fields are
    profile keys. Also accepted: `products` ([{sku, price_vnd, promo_code}] → product_advised / price_quoted) and
    `blocker`. Returns the number of episodes written.
    """
    n = 0
    pending: list[tuple[str, str, str, str]] = []  # (as_of, key, value, session id)
    for i, s in enumerate(sorted(sessions, key=lambda x: x.get("date") or x.get("call_date") or REF_DATE), 1):
        sid = s.get("session_id") or f"seed-{customer_id}-{i}"
        on = s.get("date") or s.get("call_date") or REF_DATE
        channel = s.get("channel") if s.get("channel") in CHANNELS else "other"
        outcome = s.get("outcome") if s.get("outcome") in OUTCOMES else "khac"
        await memory.episodes.open(sid, customer_id, channel, on)
        products = list(s.get("products") or [])
        for p in products:
            if not p.get("sku"):
                continue
            await memory.episodes.add_event(sid, "product_advised", {"sku": p["sku"]}, source="tool")
            await memory.episodes.add_event(sid, "price_quoted", {
                "sku": p["sku"], "price_quoted_vnd": p.get("price_vnd"), "list_price_vnd": p.get("list_price_vnd"),
                "promo_codes": [p["promo_code"]] if p.get("promo_code") else [], "quoted_on": on}, source="tool")
        if s.get("blocker"):
            await memory.episodes.add_event(sid, "blocker_raised", {"text": s["blocker"]}, source="llm")
        for f in seed_facts(s):
            key, value = f["field"], f["value"]
            if key == "interest_sku" and value:
                if not any(p.get("sku") == value for p in products):
                    await memory.episodes.add_event(sid, "product_advised", {"sku": str(value)}, source="tool")
            elif key in FACT_TTL_DAYS and value not in (None, ""):
                pending.append((f["as_of"], key, str(value), sid))
            else:
                log(f"    seed_history: fact {key!r} is not a profile key, skipped")
        await memory.episodes.close(sid, s.get("summary") or "", outcome)
        n += 1
    for as_of, key, value, sid in sorted(pending, key=lambda x: x[0]):  # the newest as_of is written last
        await memory.profile.set(customer_id, key, value, as_of, sid, "seed")
    return n


# ----------------------------------------------------------------------------- one scenario
class ScriptedTurns:
    """The scenario's own customer turns, one per agent reply (C.4), then the closing turn ("") if asked."""

    def __init__(self, call: dict, closing_turn: bool):
        self._turns = customer_turns(call) + ([""] if closing_turn else [])

    def next(self, agent_text: str | None, rows: list[dict]) -> str | None:
        """Next customer text after the agent said `agent_text` (None before the first turn); None ends the call."""
        return self._turns.pop(0) if self._turns else None


async def run_scenario(scn: dict, config: str, run_id: str, make_agent, log: Log, closing_turn: bool = True,
                       customer: Callable[[dict, str, dict], object] | None = None,
                       *, c5=None, execution_id: str | None = None, feedback=None) -> list[dict]:
    """All calls of one scenario in one config → trace rows (validated).

    `closing_turn` (BTC 11/2026): after the last customer turn one more agent turn with an empty `customer_text`,
    so the agent can read the order back and call `order.create`.
    `customer(scn, call_name, call)`: the source of customer turns, an object with `next(agent_text, rows)`; default
    the scripted `customer_turns` (C.4); M2 passes the customer simulator (`simulator.m2`)."""
    sid = scn["scenario_id"]
    dates = call_dates(scn["calls"])
    rows: list[dict] = []
    if c5:
        from core.backoffice.improve import CallIdentity
        execution_id = execution_id or uuid.uuid4().hex
    active = None
    active_feedback = None

    @contextlib.asynccontextmanager
    async def managed_agent():
        async with make_agent(scn, config) as pair:
            try:
                yield pair
            finally:
                if c5 and active is not None:
                    agent = pair[0]
                    restricted = False
                    privacy_unverified = True
                    try:
                        state = (await agent.graph.aget_state(agent._config(active.session))).values
                        await c5.finish(active, state.get("messages", []), None, interrupted=True)
                        restricted = (await c5.status(active))["status"] == "restricted"
                        privacy_unverified = False
                    except BaseException as exc:
                        logger.warning("C5 handoff failed: %s", type(exc).__name__)
                    if feedback and active_feedback is not None:
                        feedback.finish(active_feedback, None, interrupted=True, restricted=restricted,
                                        privacy_unverified=privacy_unverified)

    # The C5 handoff occurs inside the scenario context, before its temporary schema is dropped.
    async with managed_agent() as (agent, memory):
        first_call = True
        for call_name, call in scn["calls"].items():
            on = dates[call_name]
            session = f"{run_id}-{sid}-{call_name}"
            identity, channel = identity_of(scn, call)
            if first_call and seed_of(scn) and config == "full":
                known = resolve(identity, agent.crm)  # the first call's channel identity (a shared phone alone is ambiguous)
                if known["status"] == "known" and memory is not None:
                    n = await seed_history(memory, known["customer_id"], seed_of(scn), log)
                    log(f"[{config}] {sid} seed_history: {n} session(s) → {known['customer_id']}")
                else:
                    log(f"[{config}] {sid} seed_history skipped (customer {known['status']}, memory={'yes' if memory else 'no'})")
            first_call = False
            t0 = time.perf_counter()
            brief = await agent.start_call(session, identity, on, channel)
            c5_identity = CallIdentity("c4", execution_id, config, sid, call_name, session,
                                       run_id=run_id) if c5 else None
            if c5:
                await c5.start(c5_identity)
                active = c5_identity
                if feedback:
                    active_feedback = feedback.start(c5_identity, c5._ref(c5_identity))
            brief_ms = brief.get("latency_ms") if brief else round((time.perf_counter() - t0) * 1000)
            mode = input_mode(call)
            log(f"[{config}] {sid} {call_name} on={on} channel={channel} brief={'yes' if brief else 'no'} ({brief_ms} ms)")
            call_rows: list[dict] = []
            source = customer(scn, call_name, call) if customer else ScriptedTurns(call, closing_turn)
            i, reply = 0, None
            while (text := source.next(reply, call_rows)) is not None:
                i += 1
                if c5:
                    await c5.mark_changed(c5_identity)
                before = _usage(agent, session)
                t0, first, chunks = time.perf_counter(), None, []
                timing.start()
                sent.start()
                async for chunk in agent.respond_stream(session, text):
                    if first is None:
                        first = time.perf_counter()
                    chunks.append(chunk)
                total_ms = round((time.perf_counter() - t0) * 1000)
                tool_ms = timing.drain()
                sent_calls = sent.drain()
                # TTFT measured inside the harness when `CallAgent` exposes it; else the first chunk seen here.
                stats = getattr(agent, "stream_stats", {}).get(session, {})
                ttft_ms = stats.get("ttft_ms") or round(((first or time.perf_counter()) - t0) * 1000)
                notes = (await agent.turn_notes(session)).get(str(i), {})  # waits for the observe step
                state = (await agent.graph.aget_state(agent._config(session))).values
                messages = state.get("messages", [])
                reply = "".join(chunks).strip() or (messages[-1].text if messages else "")
                last = messages[-1] if messages else None
                _, turn_msgs = turn_messages(messages)  # what the model saw: masked + normalised customer text
                seen = turn_msgs[0].text if turn_msgs and isinstance(turn_msgs[0], HumanMessage) else None
                row = trace.make_row(
                    run_id=run_id, config=config, scenario_id=sid, call=call_name, turn=i, customer_text=text,
                    agent_text=reply, notes=notes, tool_calls=trace.tool_rows(messages, sent_calls), ttft_ms=ttft_ms,
                    total_ms=total_ms, input_mode=mode,
                    call_brief_latency_ms=brief_ms if (i == 1 and call_name != "call_1") else None,
                    extra={"ttft_content_ms": stats.get("ttft_content_ms"),
                           "pre_tool_sentence": stats.get("pre_tool_sentence"),
                           "intent": notes.get("intent"), "note_source": notes.get("source"), "closing_turn": text == "",
                           "customer_text_norm": seen if (text and seen != text) else None,
                           "playbook_version": PLAYBOOK_VERSION if i == 1 else None,
                           "model": agent_label() if i == 1 else None,
                           "observer_model": observer_label() if i == 1 else None,
                           "observer_version": observe_version() if i == 1 else None,
                           "tokens": _tokens(turn_msgs, usage.diff(_usage(agent, session), before)),
                           "route": (state.get("route") or {}).get("intent"),
                           "retrieval": state.get("retrieval") or None,
                           "guard": state.get("guard_events") or None,
                           "judge": notes.get("judge"),
                           "judge_tool": state.get("judge_events") or None,
                           "guardrail_events": trace.refused_rows(messages, sent_calls) or None,
                           "brief": ({"must_not_ask": brief.get("must_not_ask"), "facts": sorted(brief.get("profile_facts") or {}),
                                      "products": [p.get("sku") for p in brief.get("products_advised") or []],
                                      "blockers": brief.get("open_blockers")} if (i == 1 and brief) else None),
                           "fallback": getattr(last, "response_metadata", {}).get("fallback") if last else None,
                           # J117: why the speaker was taken as this customer (shared phone → ambiguous), for reading a trace
                           "tool_ms": tool_ms,
                           "identity": ({"status": (state.get("customer") or {}).get("status"),
                                         "source": (state.get("customer") or {}).get("source"),
                                         "customer_id": (state.get("customer") or {}).get("customer_id"),
                                         "evidence": (state.get("customer") or {}).get("evidence")}
                                        if i == 1 else None)})
                call_rows.append(row)
                log(f"    T{i} ttft {ttft_ms} / total {total_ms} ms | tools={[c['name'] for c in row['tool_calls']]} | {reply[:100]}")
            before = _usage(agent, session)
            result = await agent.end_call(session)
            end_usage = usage.diff(_usage(agent, session), before)
            if end_usage and call_rows:  # extractor tokens go on the call's last turn
                tok = call_rows[-1].setdefault("_tokens", None) or {"input": 0, "output": 0}
                tok["by_role"] = {**(tok.get("by_role") or {}), **end_usage}
                call_rows[-1]["_tokens"] = tok
            if c5:
                state = (await agent.graph.aget_state(agent._config(session))).values
                await c5.finish(c5_identity, state.get("messages", []), result)
                if feedback:
                    feedback.finish(active_feedback, result, restricted=(await c5.status(c5_identity))["status"] == "restricted")
                    active_feedback = None
                active = None
            writes = list(getattr(result, "writes", []) or [])
            trace.attach_writes(call_rows, writes, call_name)
            log(f"    end_call: outcome={getattr(result, 'outcome', None)} writes={len(writes)}")
            rows += call_rows
    bad = [(r["call"], r["turn"], p) for r in rows for p in trace.problems(r)]
    for call_name, turn, p in bad:
        log(f"!! {sid} {call_name} T{turn} trace schema: {p}")
    return rows


async def run_all(scenarios: list[dict], config: str, out: Path, run_id: str, make_agent, log: Log,
                  closing_turn: bool = True, parallel: int = 1, customer=None,
                  *, c5=None, feedback_out: Path | None = None) -> list[dict]:
    """Every scenario in one config; the trace is written after each scenario (a crash keeps what ran).

    `parallel` scenarios run at a time (each has its own Postgres schema, MCP servers and mock-tool state, so
    they do not share anything but the LLM API); rows are kept in scenario order."""
    done: dict[int, list[dict]] = {}
    execution_id = uuid.uuid4().hex
    if feedback_out is not None and c5 is None:
        raise ValueError("Feedback handoff requires C5 synthetic authorization")
    if feedback_out is not None:
        from core.backoffice.improve.feedback.runner import Handoff
        feedback = Handoff(feedback_out, run_id, config, execution_id, scenarios, closing_turn=closing_turn)
    else:
        feedback = None
    gate = asyncio.Semaphore(max(1, parallel))

    async def one(i: int, scn: dict) -> None:
        async with gate:
            try:
                done[i] = await run_scenario(scn, config, run_id, make_agent, log, closing_turn, customer,
                                             c5=c5, execution_id=execution_id, feedback=feedback)
            except ProviderUnavailable:
                raise  # no balance / bad key: stop the whole run, the traces so far are kept
            except Exception as exc:  # one scenario must not take the run down
                done[i] = []
                log(f"!! {scn['scenario_id']} {config} crashed: {type(exc).__name__}")
                logger.error("scenario %s (%s) crashed: %s", scn["scenario_id"], config, type(exc).__name__)
            trace.write_jsonl([r for k in sorted(done) for r in done[k]], out)

    tasks = [asyncio.create_task(one(i, scn)) for i, scn in enumerate(scenarios)]
    try:
        await asyncio.gather(*tasks)
    except BaseException:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise
    rows = [r for k in sorted(done) for r in done[k]]
    trace.write_jsonl(rows, out)
    if feedback:
        feedback.finalize(out)
    log(f"== {config}: {len(rows)} turns → {out}")
    return rows


# ----------------------------------------------------------------------------- the real agent
def stored_runtime():
    """RuntimeConfig of the deployed system, or None (HARNESS_RUNTIME unset / "env": models and Jev from the env).

    HARNESS_RUNTIME=<file.json> (config/runtime.json is the deployed one, what BTC should use) or "db" (the gateway's
    `app_config` row "runtime" in Postgres). With it an eval run measures the system as deployed: same agent / decider /
    observer / extractor models, Jev modes, RAG and filler switches. The environment is mirrored (observer, judge, RAG)
    so trace labels and the ledger match."""
    source = os.environ.get("HARNESS_RUNTIME", "env").strip()
    if source.lower() in ("", "env"):
        return None
    from core.llm.runtime import RuntimeConfig

    if source.lower() == "db":
        import psycopg

        with psycopg.connect(os.environ["HARNESS_POSTGRES_URI"], connect_timeout=5) as conn:
            row = conn.execute("SELECT value FROM public.app_config WHERE key = 'runtime'").fetchone()
        if not row:
            raise SystemExit("HARNESS_RUNTIME=db but no saved runtime config in app_config")
        value = row[0] if isinstance(row[0], dict) else json.loads(row[0])
    else:
        path = Path(source)
        if not path.is_file():
            raise SystemExit(f"HARNESS_RUNTIME={source}: no such file (use env, db or a runtime JSON such as config/runtime.json)")
        value = json.loads(path.read_text(encoding="utf-8"))
    cfg = RuntimeConfig.from_dict(value)
    obs = cfg.roles["observer"]
    os.environ.update({"HARNESS_OBSERVER_PROVIDER": obs.provider, "HARNESS_OBSERVER_MODEL": obs.model,
                       "HARNESS_JUDGE_VERIFY": cfg.judge.verify, "HARNESS_JUDGE_APPROVE": cfg.judge.approve,
                       "TYPESAFE_MODEL": cfg.judge.model, "HARNESS_RAG": cfg.switches.rag,
                       "HARNESS_FILLER": "1" if cfg.switches.filler else "0"})
    return cfg


def agent_label() -> str:
    """`<provider>/<model>` of the agent the run builds: the runtime config's agent role, else the env default."""
    runtime = stored_runtime()
    if runtime is None:
        return model_label()
    role = runtime.roles["agent"]
    return model_label(role.provider, role.model)


def production_agents(*, retriever=None, observer=None, base_uri: str | None = None, mcp_timeout_s: float | None = None):
    """`make_agent` for real runs: a throwaway Postgres schema per scenario, the two MCP servers (stdio) on
    it, `CallAgent` with the working model. `memory_enabled` follows the config."""
    import psycopg

    from core.mcp.client import MCPClient
    from core.mcp.servers import local_servers, tool_timeout_s
    from core.memory.db import init_schema, open_pool

    uri0 = base_uri or os.environ["HARNESS_POSTGRES_URI"]
    timeout = mcp_timeout_s if mcp_timeout_s is not None else tool_timeout_s()
    runtime, parts = stored_runtime(), {}
    if runtime is not None:  # same construction as gateway/api.py `rebuild`
        from core.agent.judge import Judge
        from core.identity.decide import LLMDecider
        from core.llm.factory import build_model

        r = runtime.roles
        parts = {"model": build_model(r["agent"].provider, r["agent"].model),
                 "decider": LLMDecider(factory=lambda: build_model(r["decider"].provider, r["decider"].model)),
                 "extractor": build_model(r["extractor"].provider, r["extractor"].model),
                 "judge": Judge(mode="off", model=runtime.judge.model, verify_mode=runtime.judge.verify,
                                approve_mode=runtime.judge.approve)}
        observer = build_model(r["observer"].provider, r["observer"].model)

    @contextlib.asynccontextmanager
    async def make_agent(scn: dict, config: str) -> AsyncIterator[tuple[CallAgent, LongTermMemory | None]]:
        schema = f"eval_{uuid.uuid4().hex[:10]}"
        admin = await psycopg.AsyncConnection.connect(uri0, autocommit=True, connect_timeout=5)
        await admin.execute(f"CREATE SCHEMA {schema}")
        sep = "&" if "?" in uri0 else "?"
        uri = f"{uri0}{sep}options=-csearch_path%3D{schema}"
        try:
            with MCPClient(local_servers(env_overrides={"HARNESS_POSTGRES_URI": uri}), timeout_s=timeout) as mcp:
                agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), mcp=mcp,
                                  memory_enabled=(config == "full"), observer=observer, retriever=retriever, **parts)
                if runtime is not None:
                    agent.harness_filler = runtime.switches.filler
                if config == "full" and seed_of(scn):
                    async with open_pool(uri=uri) as pool:  # same tables the mcp-memory server reads
                        await init_schema(pool)
                        yield agent, LongTermMemory(pool)
                else:
                    yield agent, None
        finally:
            await admin.execute(f"DROP SCHEMA {schema} CASCADE")
            await admin.close()

    return make_agent


def file_logger(path: Path | None):
    """Print + append to `path` (run.log). Creates the folder: `--out runs/full.jsonl` on a fresh clone has no `runs/`."""
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
    f = path.open("a", encoding="utf-8") if path else None

    def log(msg: str) -> None:
        print(msg, flush=True)
        if f:
            f.write(msg + "\n")
            f.flush()

    return log
