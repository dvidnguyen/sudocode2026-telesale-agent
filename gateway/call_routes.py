"""`/calls/*` and `/customers/*/timeline`: the web UI's view of `CallAgent` (ui/CLAUDE.md "API contract").

No AI logic here: every endpoint wraps one `CallAgent` method. The gateway keeps a small in-memory registry of the
calls it opened (who, when, the turns' quick trace rows, the end-of-call result) so the inbox and the Trace page
can list them; the call state itself lives in the agent's checkpoint. Phones are shown to staff, never logged.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import AsyncIterator
from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from pydantic import BaseModel, Field

from app import CallAgent
from core.loop.observe import turn_messages
from core.memory.consolidate import channel_of
from gateway.deps import optional_user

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


def _customer_public(customer: dict | None) -> dict | None:
    """What the UI shows about the speaker (no phone)."""
    if not customer:
        return None
    return {k: customer.get(k) for k in ("status", "customer_id", "name", "honorific") if customer.get(k) is not None}


def _summary(info: dict) -> dict:
    last = info["turns"][-1] if info["turns"] else None
    costs = [t["cost_usd"] for t in info["turns"] if t.get("cost_usd") is not None]
    info["cost_usd"] = round(sum(costs), 6) if costs else None
    return {k: info[k] for k in ("session_id", "identity", "on", "channel", "started_at", "customer", "ended")} | {
        "n_turns": len(info["turns"]), "outcome": (info.get("result") or {}).get("outcome"),
        "has_brief": bool(info.get("brief")), "assignee": info.get("assignee"),
        "updated_at": last["at"] if last else info["started_at"],
        "last_text": (last["agent_text"] or last["customer_text"])[:120] if last else None,
        "model": info.get("model"), "cost_usd": info["cost_usd"],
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
        "tokens": tokens, "cost_usd": _cost(tokens, prices),
        "turn": n, "customer_text": text, "customer_text_norm": seen if (text and seen != text) else None, "agent_text": reply,
        "tool_calls": _tool_rows(turn), "ttft_ms": stats.get("ttft_ms"), "ttft_content_ms": stats.get("ttft_content_ms"),
        "pre_tool_sentence": stats.get("pre_tool_sentence"), "total_ms": total_ms,
        "route": (values.get("route") or {}).get("intent"), "retrieval": values.get("retrieval") or None,
        "guard": values.get("guard_events") or [], "judge_tool": values.get("judge_events") or [],
        "fallback": getattr(messages[-1], "response_metadata", {}).get("fallback") if messages else None,
        "at": datetime.now().isoformat(timespec="seconds"),
    }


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
        "assignee": None, "model": _model_label(request),
    })
    info["brief"] = brief or {}
    info["customer"] = _customer_public(values.get("customer"))
    return {"session_id": session_id, "brief": info["brief"], "customer": info["customer"]}


@router.get("/calls/{session_id}")
async def get_call(session_id: str, request: Request) -> dict:
    info = registry(request).get(session_id)
    if not info:
        raise HTTPException(404, {"code": "not_found", "message": "không có cuộc gọi này"})
    return {**_summary(info), "brief": info.get("brief") or {}, "turns": info["turns"], "result": info.get("result")}


@router.patch("/calls/{session_id}")
async def patch_call(session_id: str, body: PatchBody, request: Request) -> dict:
    """Assign the call to a staff member (or clear it). Gateway-side registry only; no AI involved."""
    info = registry(request).get(session_id)
    if not info:
        raise HTTPException(404, {"code": "not_found", "message": "không có cuộc gọi này"})
    info["assignee"] = body.assignee or None
    return _summary(info)


@router.post("/calls/{session_id}/turns")
async def turn(session_id: str, body: TurnBody, request: Request) -> StreamingResponse:
    """One customer turn → SSE: `data: {"chunk": ...}` per sentence, then `data: {"done": true, "turn": row}`."""
    agent = get_agent(request)
    info = registry(request).get(session_id)
    if not info:
        raise HTTPException(404, {"code": "not_found", "message": "không có cuộc gọi này"})
    if info["ended"]:
        raise HTTPException(409, {"code": "call_ended", "message": "cuộc gọi đã kết thúc"})

    async def events() -> AsyncIterator[str]:
        started = time.perf_counter()
        chunks: list[str] = []
        try:
            async for chunk in agent.respond_stream(session_id, body.text):
                chunks.append(chunk)
                yield f"data: {json.dumps({'chunk': chunk}, ensure_ascii=False)}\n\n"
            total_ms = round((time.perf_counter() - started) * 1000)
            row = await _turn_row(agent, session_id, len(info["turns"]) + 1, body.text, "".join(chunks).strip(), total_ms, _prices(request))
            info["turns"].append(row)
            values = (await agent.graph.aget_state(agent._config(session_id))).values
            customer = _customer_public(values.get("customer"))
            if customer != info.get("customer"):  # identified mid-call: the UI refreshes the brief panel
                info["customer"], info["brief"] = customer, values.get("brief") or info.get("brief") or {}
                row["customer"], row["brief"] = customer, info["brief"]
            yield f"data: {json.dumps({'done': True, 'turn': row}, ensure_ascii=False)}\n\n"
        except Exception as exc:  # the stream must end with an event the client understands
            log.warning("turn failed: %s", type(exc).__name__)
            yield f"data: {json.dumps({'error': type(exc).__name__})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/calls/{session_id}/trace")
async def trace(session_id: str, request: Request) -> dict:
    """Turn rows merged with the observe step's notes (intent, questions, claims, facts, Jev verify)."""
    agent = get_agent(request)
    info = registry(request).get(session_id)
    if not info:
        raise HTTPException(404, {"code": "not_found", "message": "không có cuộc gọi này"})
    notes = await agent.turn_notes(session_id)  # waits for the last observe step
    rows = []
    for row in info["turns"]:
        note = notes.get(str(row["turn"])) or {}
        rows.append({**row, "intent": note.get("intent"), "questions": note.get("questions"), "claims": note.get("claims"),
                     "facts": note.get("facts"), "facts_used": note.get("facts_used"), "judge": note.get("judge"),
                     "note_source": note.get("source")})
    return {**_summary(info), "turns": rows}


@router.post("/calls/{session_id}/end")
async def end_call(session_id: str, request: Request) -> dict:
    agent = get_agent(request)
    info = registry(request).get(session_id)
    if not info:
        raise HTTPException(404, {"code": "not_found", "message": "không có cuộc gọi này"})
    result = await agent.end_call(session_id)
    out = {"written": result.written, "deleted": result.deleted, "outcome": result.outcome, "summary_ok": result.summary_ok,
           "writes": result.writes, "events": result.events}
    info["ended"], info["result"] = True, out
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
