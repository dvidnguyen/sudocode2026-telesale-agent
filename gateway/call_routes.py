"""`/calls/*` and `/customers/*/timeline`: the web UI's view of `CallAgent` (ui/CLAUDE.md "API contract").

No AI logic here: every endpoint wraps one `CallAgent` method. The gateway keeps a small in-memory registry of the
calls it opened (who, when, the turns' quick trace rows, the end-of-call result) so the inbox and the Trace page
can list them; the call state itself lives in the agent's checkpoint. Phones are shown to staff, never logged.
Measurements of every call (channel, outcome, handoff, latency, guard, token usage; no phone, no text) also go to
`OpsStore` for the Dashboard; a failed write is logged and never breaks the call.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator
from datetime import datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from pydantic import BaseModel, Field

from app import CallAgent
from core.agent.observe import turn_messages
from core.memory.consolidate import channel_of
from core.observability.usage import cost_usd
from gateway.c5_routes import gap_judge_enabled, judge_after_call, propose_ui_gap, retire_ui_gaps, ui_call_identity
from gateway.deps import optional_user
from gateway.trace_helpers import step_view

_background: set[asyncio.Task] = set()

log = logging.getLogger(__name__)
router = APIRouter(tags=["calls"], dependencies=[Depends(optional_user)])
DEFAULT_ON = "2026-10-15"  # BTC reference_date, like the CLI


class Identity(BaseModel):
    phone: str | None = None
    zalo_id: str | None = None
    fb_id: str | None = None

    def as_dict(self) -> dict:
        return {k: v for k, v in self.model_dump().items() if v}


class StartBody(BaseModel):
    identity: Identity
    on: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    channel: str | None = None
    session_id: str | None = Field(None, min_length=8, max_length=80)


class TurnBody(BaseModel):
    text: str = Field(max_length=2000)


class PatchBody(BaseModel):
    assignee: str | None = Field(None, max_length=80, description="staff display name; null = unassigned")


class TurnFeedbackBody(BaseModel):
    vote: Literal["up", "down"]
    reason: str | None = Field(None, max_length=60)
    note: str | None = Field(None, max_length=500)
    create_gap: bool = False
    question: str | None = Field(None, max_length=1000)
    topic: str | None = Field(None, max_length=32)


async def _save_call(request: Request, info: dict) -> None:
    ui_store = getattr(request.app.state, "ui_store", None)
    if ui_store is not None:
        await ui_store.save_call(info)


def get_agent(request: Request) -> CallAgent:
    agent = getattr(request.app.state, "agent", None)
    if agent is None:
        raise HTTPException(503, {"code": "agent_unavailable", "message": "agent chưa sẵn sàng"})
    return agent


def _model_label(request: Request) -> str | None:
    runtime = getattr(request.app.state, "runtime", None)
    return runtime.model_label() if runtime is not None else None


def _prices(request: Request) -> tuple[float | None, float | None]:
    return getattr(request.app.state, "prices", None) or (None, None)


def registry(request: Request) -> dict[str, dict]:
    if not hasattr(request.app.state, "calls"):
        request.app.state.calls = {}
    return request.app.state.calls


def open_call(request: Request, session_id: str) -> dict:
    """The registry entry of a call that still takes turns (404 / 409 otherwise)."""
    info = registry(request).get(session_id)
    if not info:
        raise HTTPException(404, {"code": "not_found", "message": "không có cuộc gọi này"})
    if info["ended"]:
        raise HTTPException(409, {"code": "call_ended", "message": "cuộc gọi đã kết thúc"})
    return info


async def sync_turn_sources(request: Request, info: dict, row: dict) -> None:
    """C.5 and QA tickets learn about a finished turn; never fails the turn."""
    qa_store = getattr(request.app.state, "qa_store", None)
    if qa_store is None:
        return
    try:
        await qa_store.sync_ui_turn(getattr(request.app.state, "c5_root", None) or Path(__file__).resolve().parents[1], info, row)
    except Exception as exc:
        log.warning("QA sync_ui_turn failed: %s", type(exc).__name__)


def _customer_public(customer: dict | None) -> dict | None:
    """What the UI shows about the speaker (no phone)."""
    if not customer:
        return None
    return {k: customer.get(k) for k in ("status", "customer_id", "name", "honorific") if customer.get(k) is not None}


async def _record(request: Request, what: str, write) -> None:
    """Run one `OpsStore` write when the store is open; a failure is logged, never raised into the call."""
    ops = getattr(request.app.state, "ops", None)
    if ops is None:
        return
    try:
        await write(ops)
    except Exception as exc:
        log.warning("ops %s failed: %s", what, type(exc).__name__)


def _usage_cost(request: Request, agent: CallAgent, session_id: str, info: dict) -> dict:
    """Call-level usage so far (every LLM role) and its USD from each role's runtime model price."""
    usage = agent.usage(session_id)
    info["usage"], info["cost_usd"] = usage, cost_usd(usage, getattr(request.app.state, "role_prices", None) or {})
    return usage


async def _record_turn(request: Request, agent: CallAgent, session_id: str, info: dict, row: dict, values: dict) -> None:
    """Call-level usage / cost and the turn's measurements into `OpsStore`; never raises."""
    try:
        usage = _usage_cost(request, agent, session_id, info)
        settled = await agent.tool_outcome(session_id)
    except Exception as exc:
        log.warning("turn measurements failed: %s", type(exc).__name__)
        return
    who = values.get("customer") or {}
    await _record(request, "turn", lambda ops: ops.turn(
        session_id, turn=row["turn"], ttft_ms=row["ttft_ms"], ttft_content_ms=row.get("ttft_content_ms"),
        total_ms=row["total_ms"], route=row["route"], tools=[c["name"] for c in row["tool_calls"]],
        fallback=row["fallback"], guard_events=row["guard"], customer_id=who.get("customer_id"),
        customer_status=who.get("status"), has_brief=bool(info.get("brief")), outcome=settled["outcome"],
        handoff=settled["handoff"], handoff_reason=settled["handoff_reason"], usage=usage, cost_usd=info["cost_usd"]))


def _summary(info: dict) -> dict:
    last = info["turns"][-1] if info["turns"] else None
    if "usage" not in info:  # no call-level usage yet: the agent-only per-turn costs
        costs = [t["cost_usd"] for t in info["turns"] if t.get("cost_usd") is not None]
        info["cost_usd"] = round(sum(costs), 6) if costs else None
    return {k: info[k] for k in ("session_id", "identity", "on", "channel", "started_at", "customer", "ended")} | {
        "n_turns": len(info["turns"]), "outcome": (info.get("result") or {}).get("outcome"),
        "has_brief": bool(info.get("brief")), "assignee": info.get("assignee"), "mode": info.get("mode") or "auto",
        "updated_at": last["at"] if last else info["started_at"],
        "last_text": (last["agent_text"] or last["customer_text"])[:120] if last else None,
        "model": info.get("model"), "cost_usd": info["cost_usd"], "usage": info.get("usage"),
        "tokens": {"input": sum((t.get("tokens") or {}).get("input", 0) for t in info["turns"]),
                   "output": sum((t.get("tokens") or {}).get("output", 0) for t in info["turns"])},
    }


def _tokens(turn: list) -> dict | None:
    """Input / output tokens of the agent model calls of one turn (provider usage metadata), like the eval trace."""
    tot = {"input": 0, "output": 0}
    for m in turn:
        u = getattr(m, "usage_metadata", None) or {}
        tot["input"] += int(u.get("input_tokens") or 0)
        tot["output"] += int(u.get("output_tokens") or 0)
    return tot if tot["input"] or tot["output"] else None


def _cost(tokens: dict | None, prices: tuple[float | None, float | None]) -> float | None:
    """USD for the turn from the agent model's prices (USD per 1M tokens); None when a price is unknown."""
    if not tokens or prices[0] is None or prices[1] is None:
        return None
    return round((tokens["input"] * prices[0] + tokens["output"] * prices[1]) / 1_000_000, 6)


def _tool_rows(turn: list) -> list[dict]:
    """Tool calls of one turn with their parsed results, in call order."""
    results = {m.tool_call_id: m.content for m in turn if isinstance(m, ToolMessage)}
    rows = []
    for m in turn:
        if isinstance(m, AIMessage):
            for c in m.tool_calls:
                raw = results.get(c["id"], "{}")
                try:
                    result = json.loads(raw)
                except (TypeError, ValueError):
                    result = {"text": raw}
                rows.append({"name": c["name"], "args": c["args"], "result": result})
    return rows


async def _turn_row(agent: CallAgent, session_id: str, n: int, text: str, reply: str, total_ms: int,
                    prices: tuple[float | None, float | None] = (None, None)) -> dict:
    """Quick trace row of the turn just answered, from the checkpoint (before the observe step finishes)."""
    values = (await agent.graph.aget_state(agent._config(session_id))).values
    messages = values.get("messages", [])
    _, turn = turn_messages(messages)
    stats = agent.stream_stats.get(session_id, {})
    seen = turn[0].text if turn and isinstance(turn[0], HumanMessage) else None
    tokens = _tokens(turn)
    return {
        "lesson_versions": [ref for message in turn if isinstance(message, AIMessage) for ref in message.response_metadata.get("lesson_versions", [])],
        "tokens": tokens, "cost_usd": _cost(tokens, prices),
        "turn": n, "customer_text": text, "customer_text_norm": seen if (text and seen != text) else None, "agent_text": reply,
        "tool_calls": _tool_rows(turn), "ttft_ms": stats.get("ttft_ms"), "ttft_content_ms": stats.get("ttft_content_ms"),
        "pre_tool_sentence": stats.get("pre_tool_sentence"), "total_ms": total_ms,
        "route": (values.get("route") or {}).get("intent"), "retrieval": values.get("retrieval") or None,
        "guard": values.get("guard_events") or [], "judge_tool": values.get("judge_events") or [],
        "fallback": getattr(messages[-1], "response_metadata", {}).get("fallback") if messages else None,
        "at": datetime.now().isoformat(timespec="seconds"),
    }


async def _pieces(agent: CallAgent, session_id: str, text: str, steps: bool) -> AsyncIterator[tuple[str, object]]:
    """The turn's reply as ("chunk", text); with `steps` also each graph step as ("step", view), merged in arrival order."""
    if not steps:
        async for chunk in agent.respond_stream(session_id, text):
            yield "chunk", chunk
        return
    queue: asyncio.Queue = asyncio.Queue()
    started = last = time.perf_counter()

    def sink(node: str, update: dict) -> None:
        nonlocal last
        now = time.perf_counter()
        queue.put_nowait(("step", {"node": node, "ms": round((now - last) * 1000), "at_ms": round((now - started) * 1000),
                                   **step_view(node, update)}))
        last = now

    async def produce() -> None:
        try:
            async for chunk in agent.respond_stream(session_id, text):
                queue.put_nowait(("chunk", chunk))
        except BaseException as exc:
            queue.put_nowait(("error", exc))
        else:
            queue.put_nowait(("end", None))

    agent.step_sinks[session_id] = sink
    task = asyncio.create_task(produce())
    try:
        while True:
            kind, item = await queue.get()
            if kind == "end":
                return
            if kind == "error":
                raise item
            yield kind, item
    finally:
        agent.step_sinks.pop(session_id, None)
        if not task.done():
            task.cancel()


@router.get("/calls")
async def list_calls(request: Request) -> dict:
    calls = sorted(registry(request).values(), key=lambda c: c["started_at"], reverse=True)
    return {"calls": [_summary(c) for c in calls]}


@router.post("/calls")
async def start_call(body: StartBody, request: Request) -> dict:
    if not body.identity.as_dict():
        raise HTTPException(400, {"code": "invalid_value", "message": "cần phone, zalo_id hoặc fb_id"})
    agent = get_agent(request)
    session_id = body.session_id or str(uuid4())
    identity = body.identity.as_dict()
    on = body.on or DEFAULT_ON
    brief = await agent.start_call(session_id, identity, on, body.channel)
    values = (await agent.graph.aget_state(agent._config(session_id))).values
    info = registry(request).setdefault(session_id, {
        "session_id": session_id, "identity": identity, "on": on, "channel": body.channel or channel_of(identity),
        "started_at": datetime.now().isoformat(timespec="seconds"), "turns": [], "ended": False, "result": None,
        "assignee": None, "model": _model_label(request), "c5_summary": None, "mode": "auto",
    })
    info["brief"] = brief or {}
    info["customer"] = _customer_public(values.get("customer"))
    customer = values.get("customer") or {}
    await _record(request, "start", lambda ops: ops.start(
        session_id, channel=info["channel"], customer_id=customer.get("customer_id"),
        customer_status=customer.get("status"), has_brief=bool(info["brief"]), model=info["model"]))
    await _save_call(request, info)
    c5 = getattr(request.app.state, "c5", None)
    if c5 is not None:
        try:
            await c5.start(ui_call_identity(session_id, info.get("model")))
        except Exception as exc:
            log.warning("C5 start failed: %s", type(exc).__name__)
    return {"session_id": session_id, "brief": info["brief"], "customer": info["customer"]}


@router.get("/calls/{session_id}")
async def get_call(session_id: str, request: Request) -> dict:
    info = registry(request).get(session_id)
    if not info:
        raise HTTPException(404, {"code": "not_found", "message": "không có cuộc gọi này"})
    ui_store = getattr(request.app.state, "ui_store", None)
    fb = await ui_store.session_feedback(session_id) if ui_store is not None else {}
    turns = [{**t, "feedback": fb.get(t["turn"])} for t in info["turns"]]
    result = info.get("result")
    if isinstance(result, dict) and info.get("c5_summary") is not None and "c5" not in result:
        result = {**result, "c5": info.get("c5_summary")}
    return {**_summary(info), "brief": info.get("brief") or {}, "turns": turns, "result": result}


@router.patch("/calls/{session_id}")
async def patch_call(session_id: str, body: PatchBody, request: Request) -> dict:
    """Assign the call to a staff member (or clear it). Gateway-side registry only; no AI involved."""
    info = registry(request).get(session_id)
    if not info:
        raise HTTPException(404, {"code": "not_found", "message": "không có cuộc gọi này"})
    info["assignee"] = body.assignee or None
    await _save_call(request, info)
    return _summary(info)


@router.post("/calls/{session_id}/turns")
async def turn(session_id: str, body: TurnBody, request: Request, steps: bool = False) -> StreamingResponse:
    """One customer turn → SSE: `data: {"chunk": ...}` per sentence, then `data: {"done": true, "turn": row}`.
    With `?steps=1` (test console) each graph step also arrives as `data: {"step": {node, ms, at_ms, ...}}`."""
    agent = get_agent(request)
    info = registry(request).get(session_id)
    if not info:
        raise HTTPException(404, {"code": "not_found", "message": "không có cuộc gọi này"})
    if info["ended"]:
        raise HTTPException(409, {"code": "call_ended", "message": "cuộc gọi đã kết thúc"})
    if info.get("mode") == "copilot":
        raise HTTPException(409, {"code": "copilot_mode", "message": "cuộc đang ở chế độ copilot"})
    c5 = getattr(request.app.state, "c5", None)
    if c5 is not None:
        try:
            await c5.mark_changed(ui_call_identity(session_id, info.get("model")))
        except Exception as exc:
            log.warning("C5 mark_changed failed: %s", type(exc).__name__)

    async def events() -> AsyncIterator[str]:
        started = time.perf_counter()
        chunks: list[str] = []
        try:
            async for kind, item in _pieces(agent, session_id, body.text, steps):
                if kind == "step":
                    yield f"data: {json.dumps({'step': item}, ensure_ascii=False, default=str)}\n\n"
                    continue
                chunks.append(item)
                yield f"data: {json.dumps({'chunk': item}, ensure_ascii=False)}\n\n"
            total_ms = round((time.perf_counter() - started) * 1000)
            row = await _turn_row(agent, session_id, len(info["turns"]) + 1, body.text, "".join(chunks).strip(), total_ms, _prices(request))
            info["turns"].append(row)
            values = (await agent.graph.aget_state(agent._config(session_id))).values
            customer = _customer_public(values.get("customer"))
            if customer != info.get("customer"):  # identified mid-call: the UI refreshes the brief panel
                info["customer"], info["brief"] = customer, values.get("brief") or info.get("brief") or {}
                row["customer"], row["brief"] = customer, info["brief"]
            # Measurements before `done`: the reply is already streamed, and a client that stops reading at `done`
            # cannot cancel the write. A few ms on `done` only.
            await _record_turn(request, agent, session_id, info, row, values)
            row["call_cost_usd"] = info.get("cost_usd")
            await _save_call(request, info)
            await sync_turn_sources(request, info, row)
            yield f"data: {json.dumps({'done': True, 'turn': row}, ensure_ascii=False)}\n\n"
        except Exception as exc:  # the stream must end with an event the client understands
            log.warning("turn failed: %s", type(exc).__name__)
            yield f"data: {json.dumps({'error': type(exc).__name__})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/calls/{session_id}/turns/{turn_no}/feedback")
async def submit_turn_feedback(
    session_id: str,
    turn_no: int,
    body: TurnFeedbackBody,
    request: Request,
    user=Depends(optional_user),
) -> dict:
    """Save staff 👍/👎 feedback for a turn (with PII-masked note); optionally raise a C.5 candidate."""
    info = registry(request).get(session_id)
    if not info:
        raise HTTPException(404, {"code": "not_found", "message": "không có cuộc gọi này"})
    if (info.get("result") or {}).get("deleted") or (info.get("c5_summary") or {}).get("status") == "restricted":
        raise HTTPException(409, {"code": "restricted", "message": "cuộc gọi đã xóa dữ liệu theo QT-06"})
    turn_row = next((t for t in info["turns"] if t.get("turn") == turn_no), None)
    if turn_row is None:
        raise HTTPException(404, {"code": "not_found", "message": "không có lượt thoại này"})
    ui_store = getattr(request.app.state, "ui_store", None)
    if ui_store is None:
        raise HTTPException(503, {"code": "storage_unavailable", "message": "chưa có kết nối Postgres"})

    proposed_case_id: str | None = None
    if body.vote == "down" and body.create_gap:
        c5_store = getattr(request.app.state, "c5_store", None)
        if c5_store is not None:
            q_text = (body.question or turn_row.get("customer_text") or "").strip()
            if not q_text:
                raise HTTPException(400, {"code": "invalid_value", "message": "cần câu hỏi khách để tạo candidate C.5"})
            proposed = await propose_ui_gap(c5_store, session_id=session_id, question=q_text, turn=turn_no, topic=body.topic)
            proposed_case_id = proposed["case_id"]

    voter = getattr(user, "display_name", None)
    saved_fb = await ui_store.upsert_feedback(
        session_id,
        turn_no,
        vote=body.vote,
        reason=body.reason,
        note=body.note,
        proposed_case_id=proposed_case_id,
        voter=voter,
    )
    qa_store = getattr(request.app.state, "qa_store", None)
    if qa_store is not None and body.vote == "down":
        try:
            await qa_store.sync_ui_turn(
                getattr(request.app.state, "c5_root", None) or Path(__file__).resolve().parents[1],
                info,
                turn_row,
                fb=saved_fb,
            )
        except Exception as exc:
            log.warning("QA feedback sync failed: %s", type(exc).__name__)
    return saved_fb


@router.get("/calls/{session_id}/trace")
async def trace(session_id: str, request: Request) -> dict:
    """Turn rows merged with the observe step's notes (intent, questions, claims, facts, Jev verify)."""
    agent = get_agent(request)
    info = registry(request).get(session_id)
    if not info:
        raise HTTPException(404, {"code": "not_found", "message": "không có cuộc gọi này"})
    notes = await agent.turn_notes(session_id)  # waits for the last observe step
    ui_store = getattr(request.app.state, "ui_store", None)
    fb = await ui_store.session_feedback(session_id) if ui_store is not None else {}
    rows = []
    for row in info["turns"]:
        note = notes.get(str(row["turn"])) or {}
        rows.append({**row, "intent": note.get("intent"), "questions": note.get("questions"), "claims": note.get("claims"),
                     "facts": note.get("facts"), "facts_used": note.get("facts_used"), "judge": note.get("judge"),
                     "note_source": note.get("source"), "feedback": fb.get(row["turn"])})
    return {**_summary(info), "turns": rows}


@router.post("/calls/{session_id}/end")
async def end_call(session_id: str, request: Request) -> dict:
    agent = get_agent(request)
    info = registry(request).get(session_id)
    if not info:
        raise HTTPException(404, {"code": "not_found", "message": "không có cuộc gọi này"})
    first_end = not info["ended"]
    result = await agent.end_call(session_id)
    if first_end:  # usage is stored and dropped at the first end; end_call joined observe and ran the extractor
        usage = _usage_cost(request, agent, session_id, info)
        settled = await agent.tool_outcome(session_id)
        await _record(request, "end", lambda ops: ops.end(
            session_id, outcome=result.outcome or settled["outcome"], handoff=settled["handoff"],
            handoff_reason=settled["handoff_reason"], usage=usage, cost_usd=info["cost_usd"]))
        agent.forget_usage(session_id)
    out: dict = {
        "written": result.written, "deleted": result.deleted, "outcome": result.outcome, "summary_ok": result.summary_ok,
        "writes": result.writes, "events": result.events, "cost_usd": info.get("cost_usd"),
    }

    c5_summary = None
    c5 = getattr(request.app.state, "c5", None)
    if c5 is not None:
        try:
            values = (await agent.graph.aget_state(agent._config(session_id))).values
            state = await c5.finish(
                ui_call_identity(session_id, info.get("model")),
                values.get("messages", []),
                result,
                model=getattr(agent, "_extractor", None),
            )
            c5_summary = {
                "status": state["status"],
                "reason": state.get("reason"),
                "candidates": len(state.get("candidates") or []),
                "candidate_ids": state.get("candidates") or [],
            }
        except Exception as exc:
            log.warning("C5 finish failed: %s", type(exc).__name__)

    ui_store = getattr(request.app.state, "ui_store", None)
    if result.deleted:
        c5_store = getattr(request.app.state, "c5_store", None)
        if c5_store is not None:
            try:
                await retire_ui_gaps(c5_store, session_id)
            except Exception as exc:
                log.warning("C5 retire_ui_gaps failed: %s", type(exc).__name__)
        if c5_summary is None:
            c5_summary = {"status": "restricted", "reason": "privacy_request", "candidates": 0, "candidate_ids": []}
        info["identity"] = {}
        info["customer"] = None
        info["brief"] = {}
        info["turns"] = []
        if ui_store is not None:
            await ui_store.scrub_call(session_id)
    elif ui_store is not None:
        await ui_store.save_call({**info, "ended": True, "result": out, "c5_summary": c5_summary})

    if c5_summary is not None:
        out["c5"] = c5_summary
    info["ended"], info["result"], info["c5_summary"] = True, out, c5_summary
    # Every completed call is looked at, also one that recorded nothing: that is where a confident answer hides.
    if first_end and (c5_summary or {}).get("status") == "completed" and not result.deleted and gap_judge_enabled():
        task = asyncio.create_task(judge_after_call(request, session_id, list(c5_summary.get("candidate_ids") or [])))
        _background.add(task)  # the loop keeps only a weak reference
        task.add_done_callback(_background.discard)
    return out


@router.get("/customers/{customer_id}/timeline")
async def timeline(customer_id: str, request: Request, limit: int = 10) -> dict:
    """Past calls (latest first) and their events (oldest first) from long-term memory."""
    memory = get_agent(request).context.long_term_memory
    if memory is None:
        return {"episodes": [], "events": []}
    episodes = await memory.episodes.recent(customer_id, limit=limit)
    events = await memory.episodes.events(customer_id)
    return {"episodes": episodes, "events": events}
