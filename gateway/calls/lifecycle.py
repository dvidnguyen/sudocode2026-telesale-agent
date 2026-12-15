from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from uuid import uuid4

from fastapi import HTTPException, Request

from core.memory.consolidate import channel_of
from gateway.c5_routes import gap_judge_enabled, judge_after_call, retire_ui_gaps, ui_call_identity

from gateway.calls.common import (
    StartBody,
    _save_call,
    get_agent,
    _model_label,
    registry,
    _customer_public,
    _record,
    _usage_cost,
    DEFAULT_ON,
)

log = logging.getLogger(__name__)
_background: set[asyncio.Task] = set()


async def start_call(body: StartBody, request: Request) -> dict:
    if not body.identity.as_dict():
        raise HTTPException(
            400, {"code": "invalid_value", "message": "cần phone, zalo_id hoặc fb_id"}
        )
    agent = get_agent(request)
    session_id = body.session_id or str(uuid4())
    identity = body.identity.as_dict()
    on = body.on or DEFAULT_ON
    brief = await agent.start_call(session_id, identity, on, body.channel)
    values = (await agent.graph.aget_state(agent._config(session_id))).values
    info = registry(request).setdefault(
        session_id,
        {
            "session_id": session_id,
            "identity": identity,
            "on": on,
            "channel": body.channel or channel_of(identity),
            "started_at": datetime.now().isoformat(timespec="seconds"),
            "turns": [],
            "ended": False,
            "result": None,
            "assignee": None,
            "model": _model_label(request),
            "c5_summary": None,
            "mode": "auto",
        },
    )
    info["brief"] = brief or {}
    info["customer"] = _customer_public(values.get("customer"))
    customer = values.get("customer") or {}
    await _record(
        request,
        "start",
        lambda ops: ops.start(
            session_id,
            channel=info["channel"],
            customer_id=customer.get("customer_id"),
            customer_status=customer.get("status"),
            has_brief=bool(info["brief"]),
            model=info["model"],
        ),
    )
    await _save_call(request, info)
    c5 = getattr(request.app.state, "c5", None)
    if c5 is not None:
        try:
            await c5.start(ui_call_identity(session_id, info.get("model")))
        except Exception as exc:
            log.warning("C5 start failed: %s", type(exc).__name__)
    return {"session_id": session_id, "brief": info["brief"], "customer": info["customer"]}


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
        await _record(
            request,
            "end",
            lambda ops: ops.end(
                session_id,
                outcome=result.outcome or settled["outcome"],
                handoff=settled["handoff"],
                handoff_reason=settled["handoff_reason"],
                usage=usage,
                cost_usd=info["cost_usd"],
            ),
        )
        agent.forget_usage(session_id)
    out: dict = {
        "written": result.written,
        "deleted": result.deleted,
        "outcome": result.outcome,
        "summary_ok": result.summary_ok,
        "writes": result.writes,
        "events": result.events,
        "cost_usd": info.get("cost_usd"),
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
            c5_summary = {
                "status": "restricted",
                "reason": "privacy_request",
                "candidates": 0,
                "candidate_ids": [],
            }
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
    if (
        first_end
        and (c5_summary or {}).get("status") == "completed"
        and not result.deleted
        and gap_judge_enabled()
    ):
        task = asyncio.create_task(
            judge_after_call(request, session_id, list(c5_summary.get("candidate_ids") or []))
        )
        _background.add(task)  # the loop keeps only a weak reference
        task.add_done_callback(_background.discard)
    return out
