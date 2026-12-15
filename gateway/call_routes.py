"""`/calls/*` and `/customers/*/timeline`: the web UI's view of `CallAgent` (ui/CLAUDE.md "API contract").

No AI logic here: every endpoint wraps one `CallAgent` method. The gateway keeps a small in-memory registry of the
calls it opened (who, when, the turns' quick trace rows, the end-of-call result) so the inbox and the Trace page
can list them; the call state itself lives in the agent's checkpoint. Phones are shown to staff, never logged.
Measurements of every call (channel, outcome, handoff, latency, guard, token usage; no phone, no text) also go to
`OpsStore` for the Dashboard; a failed write is logged and never breaks the call.
"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from gateway.c5_routes import propose_ui_gap
from gateway.deps import optional_user

from gateway.calls.common import (
    DEFAULT_ON as DEFAULT_ON,
    Identity as Identity,
    StartBody,
    TurnBody,
    PatchBody,
    TurnFeedbackBody,
    _save_call as _save_call,
    get_agent as get_agent,
    _prices as _prices,
    registry as registry,
    open_call as open_call,
    sync_turn_sources as sync_turn_sources,
    _customer_public as _customer_public,
    _record_turn as _record_turn,
    _summary,
    _turn_row as _turn_row,
)
from gateway.calls import lifecycle, chat

log = logging.getLogger(__name__)
router = APIRouter(tags=["calls"], dependencies=[Depends(optional_user)])


@router.get("/calls")
async def list_calls(request: Request) -> dict:
    calls = sorted(registry(request).values(), key=lambda c: c["started_at"], reverse=True)
    return {"calls": [_summary(c) for c in calls]}


@router.post("/calls")
async def start_call(body: StartBody, request: Request) -> dict:
    return await lifecycle.start_call(body, request)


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
async def turn(
    session_id: str, body: TurnBody, request: Request, steps: bool = False
) -> StreamingResponse:
    return await chat.turn(session_id, body, request, steps)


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
    if (info.get("result") or {}).get("deleted") or (info.get("c5_summary") or {}).get(
        "status"
    ) == "restricted":
        raise HTTPException(
            409, {"code": "restricted", "message": "cuộc gọi đã xóa dữ liệu theo QT-06"}
        )
    turn_row = next((t for t in info["turns"] if t.get("turn") == turn_no), None)
    if turn_row is None:
        raise HTTPException(404, {"code": "not_found", "message": "không có lượt thoại này"})
    ui_store = getattr(request.app.state, "ui_store", None)
    if ui_store is None:
        raise HTTPException(
            503, {"code": "storage_unavailable", "message": "chưa có kết nối Postgres"}
        )

    proposed_case_id: str | None = None
    if body.vote == "down" and body.create_gap:
        c5_store = getattr(request.app.state, "c5_store", None)
        if c5_store is not None:
            q_text = (body.question or turn_row.get("customer_text") or "").strip()
            if not q_text:
                raise HTTPException(
                    400,
                    {"code": "invalid_value", "message": "cần câu hỏi khách để tạo candidate C.5"},
                )
            proposed = await propose_ui_gap(
                c5_store, session_id=session_id, question=q_text, turn=turn_no, topic=body.topic
            )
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
        rows.append(
            {
                **row,
                "intent": note.get("intent"),
                "questions": note.get("questions"),
                "claims": note.get("claims"),
                "facts": note.get("facts"),
                "facts_used": note.get("facts_used"),
                "judge": note.get("judge"),
                "note_source": note.get("source"),
                "feedback": fb.get(row["turn"]),
            }
        )
    return {**_summary(info), "turns": rows}


@router.post("/calls/{session_id}/end")
async def end_call(session_id: str, request: Request) -> dict:
    return await lifecycle.end_call(session_id, request)


@router.get("/customers/{customer_id}/timeline")
async def timeline(customer_id: str, request: Request, limit: int = 10) -> dict:
    """Past calls (latest first) and their events (oldest first) from long-term memory."""
    memory = get_agent(request).context.long_term_memory
    if memory is None:
        return {"episodes": [], "events": []}
    episodes = await memory.episodes.recent(customer_id, limit=limit)
    events = await memory.episodes.events(customer_id)
    return {"episodes": episodes, "events": events}
