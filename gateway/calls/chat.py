from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator

from fastapi import HTTPException, Request
from fastapi.responses import StreamingResponse

from app import CallAgent
from gateway.c5_routes import ui_call_identity
from gateway.trace_helpers import step_view

from gateway.calls.common import (
    TurnBody,
    _save_call,
    get_agent,
    _prices,
    registry,
    sync_turn_sources,
    _customer_public,
    _record_turn,
    _turn_row,
)

log = logging.getLogger(__name__)


async def _pieces(
    agent: CallAgent, session_id: str, text: str, steps: bool
) -> AsyncIterator[tuple[str, object]]:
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
        queue.put_nowait(
            (
                "step",
                {
                    "node": node,
                    "ms": round((now - last) * 1000),
                    "at_ms": round((now - started) * 1000),
                    **step_view(node, update),
                },
            )
        )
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


async def turn(
    session_id: str, body: TurnBody, request: Request, steps: bool = False
) -> StreamingResponse:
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
            row = await _turn_row(
                agent,
                session_id,
                len(info["turns"]) + 1,
                body.text,
                "".join(chunks).strip(),
                total_ms,
                _prices(request),
            )
            info["turns"].append(row)
            values = (await agent.graph.aget_state(agent._config(session_id))).values
            customer = _customer_public(values.get("customer"))
            if customer != info.get(
                "customer"
            ):  # identified mid-call: the UI refreshes the brief panel
                info["customer"], info["brief"] = (
                    customer,
                    values.get("brief") or info.get("brief") or {},
                )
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

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
