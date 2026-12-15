from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import HTTPException, Request
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from pydantic import BaseModel, Field

from app import CallAgent
from core.agent.observe import turn_messages
from core.observability.usage import cost_usd

log = logging.getLogger(__name__)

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
    assignee: str | None = Field(
        None, max_length=80, description="staff display name; null = unassigned"
    )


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
        await qa_store.sync_ui_turn(
            getattr(request.app.state, "c5_root", None) or Path(__file__).resolve().parents[1],
            info,
            row,
        )
    except Exception as exc:
        log.warning("QA sync_ui_turn failed: %s", type(exc).__name__)


def _customer_public(customer: dict | None) -> dict | None:
    """What the UI shows about the speaker (no phone)."""
    if not customer:
        return None
    return {
        k: customer.get(k)
        for k in ("status", "customer_id", "name", "honorific")
        if customer.get(k) is not None
    }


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
    info["usage"], info["cost_usd"] = (
        usage,
        cost_usd(usage, getattr(request.app.state, "role_prices", None) or {}),
    )
    return usage


async def _record_turn(
    request: Request, agent: CallAgent, session_id: str, info: dict, row: dict, values: dict
) -> None:
    """Call-level usage / cost and the turn's measurements into `OpsStore`; never raises."""
    try:
        usage = _usage_cost(request, agent, session_id, info)
        settled = await agent.tool_outcome(session_id)
    except Exception as exc:
        log.warning("turn measurements failed: %s", type(exc).__name__)
        return
    who = values.get("customer") or {}
    await _record(
        request,
        "turn",
        lambda ops: ops.turn(
            session_id,
            turn=row["turn"],
            ttft_ms=row["ttft_ms"],
            ttft_content_ms=row.get("ttft_content_ms"),
            total_ms=row["total_ms"],
            route=row["route"],
            tools=[c["name"] for c in row["tool_calls"]],
            fallback=row["fallback"],
            guard_events=row["guard"],
            customer_id=who.get("customer_id"),
            customer_status=who.get("status"),
            has_brief=bool(info.get("brief")),
            outcome=settled["outcome"],
            handoff=settled["handoff"],
            handoff_reason=settled["handoff_reason"],
            usage=usage,
            cost_usd=info["cost_usd"],
        ),
    )


def _summary(info: dict) -> dict:
    last = info["turns"][-1] if info["turns"] else None
    if "usage" not in info:  # no call-level usage yet: the agent-only per-turn costs
        costs = [t["cost_usd"] for t in info["turns"] if t.get("cost_usd") is not None]
        info["cost_usd"] = round(sum(costs), 6) if costs else None
    return {
        k: info[k]
        for k in ("session_id", "identity", "on", "channel", "started_at", "customer", "ended")
    } | {
        "n_turns": len(info["turns"]),
        "outcome": (info.get("result") or {}).get("outcome"),
        "has_brief": bool(info.get("brief")),
        "assignee": info.get("assignee"),
        "mode": info.get("mode") or "auto",
        "updated_at": last["at"] if last else info["started_at"],
        "last_text": (last["agent_text"] or last["customer_text"])[:120] if last else None,
        "model": info.get("model"),
        "cost_usd": info["cost_usd"],
        "usage": info.get("usage"),
        "tokens": {
            "input": sum((t.get("tokens") or {}).get("input", 0) for t in info["turns"]),
            "output": sum((t.get("tokens") or {}).get("output", 0) for t in info["turns"]),
        },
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


async def _turn_row(
    agent: CallAgent,
    session_id: str,
    n: int,
    text: str,
    reply: str,
    total_ms: int,
    prices: tuple[float | None, float | None] = (None, None),
) -> dict:
    """Quick trace row of the turn just answered, from the checkpoint (before the observe step finishes)."""
    values = (await agent.graph.aget_state(agent._config(session_id))).values
    messages = values.get("messages", [])
    _, turn = turn_messages(messages)
    stats = agent.stream_stats.get(session_id, {})
    seen = turn[0].text if turn and isinstance(turn[0], HumanMessage) else None
    tokens = _tokens(turn)
    return {
        "lesson_versions": [
            ref
            for message in turn
            if isinstance(message, AIMessage)
            for ref in message.response_metadata.get("lesson_versions", [])
        ],
        "tokens": tokens,
        "cost_usd": _cost(tokens, prices),
        "turn": n,
        "customer_text": text,
        "customer_text_norm": seen if (text and seen != text) else None,
        "agent_text": reply,
        "tool_calls": _tool_rows(turn),
        "ttft_ms": stats.get("ttft_ms"),
        "ttft_content_ms": stats.get("ttft_content_ms"),
        "pre_tool_sentence": stats.get("pre_tool_sentence"),
        "total_ms": total_ms,
        "route": (values.get("route") or {}).get("intent"),
        "retrieval": values.get("retrieval") or None,
        "guard": values.get("guard_events") or [],
        "judge_tool": values.get("judge_events") or [],
        "fallback": getattr(messages[-1], "response_metadata", {}).get("fallback")
        if messages
        else None,
        "at": datetime.now().isoformat(timespec="seconds"),
    }
