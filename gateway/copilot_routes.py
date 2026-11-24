"""`/calls/{id}/mode` and `/calls/{id}/copilot/*`: the staff member answers, the agent drafts (docs/plan-tracking/m2/c6-copilot.md).

No AI logic here: each route wraps one `CallAgent` copilot method. The call's mode lives in the registry; in copilot
mode `/turns` and `/voice/turn` answer 409, so the two modes never run on the same turn. The registry row of a turn is
written when the reply is sent (`row["copilot"]` says how the suggestion was used), never for a draft.
"""

from __future__ import annotations

import logging
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app import CopilotError
from gateway.call_routes import (_customer_public, _prices, _record_turn, _save_call, _turn_row, get_agent, open_call,
                                 sync_turn_sources)
from gateway.c5_routes import ui_call_identity
from gateway.deps import optional_user

log = logging.getLogger(__name__)
router = APIRouter(tags=["copilot"], dependencies=[Depends(optional_user)])
MESSAGES = {
    "busy": "agent đang soạn, chờ một chút",
    "draft_pending": "lượt trước chưa trả lời khách",
    "no_open_turn": "chưa có lời khách cần trả lời",
    "not_an_action": "không có thao tác chờ duyệt",
    "no_draft": "đang chờ duyệt thao tác, chưa có câu để soạn lại",
    "copilot_mode": "cuộc đang ở chế độ copilot",
    "auto_mode": "cuộc đang ở chế độ tự động",
}


class ModeBody(BaseModel):
    mode: Literal["auto", "copilot"]


class SuggestBody(BaseModel):
    text: str = Field(min_length=1, max_length=2000, pattern=r"\S")


class RewriteBody(BaseModel):
    hint: str = Field("", max_length=300)


class DecideBody(BaseModel):
    approve: bool
    reason: str = Field("", max_length=300)


class ReplyBody(BaseModel):
    text: str = Field(min_length=1, max_length=2000, pattern=r"\S")
    acknowledged: bool = False


def _conflict(code: str) -> HTTPException:
    return HTTPException(409, {"code": code, "message": MESSAGES.get(code, code)})


def _copilot_call(request: Request, session_id: str) -> dict:
    info = open_call(request, session_id)
    if info.get("mode") != "copilot":
        raise _conflict("auto_mode")
    return info


async def _run(info: dict, step) -> dict:
    """One drafting step; its time counts towards the turn."""
    started = time.perf_counter()
    try:
        draft = await step
    except CopilotError as exc:
        raise _conflict(exc.code) from exc
    info["draft_ms"] = info.get("draft_ms", 0) + round((time.perf_counter() - started) * 1000)
    return {"pending": draft}


@router.put("/calls/{session_id}/mode")
async def set_mode(session_id: str, body: ModeBody, request: Request) -> dict:
    info = open_call(request, session_id)
    if body.mode == "auto" and await get_agent(request).pending(session_id):
        raise _conflict("draft_pending")  # an unanswered customer line cannot be handed to the agent silently
    info["mode"] = body.mode
    await _save_call(request, info)
    return {"mode": body.mode}


@router.get("/calls/{session_id}/copilot")
async def state(session_id: str, request: Request) -> dict:
    info = open_call(request, session_id)
    mode = info.get("mode") or "auto"
    pending = await get_agent(request).pending(session_id) if mode == "copilot" else None
    return {"mode": mode, "pending": pending}


@router.post("/calls/{session_id}/copilot/suggest")
async def suggest(session_id: str, body: SuggestBody, request: Request) -> dict:
    info = _copilot_call(request, session_id)
    c5 = getattr(request.app.state, "c5", None)
    if c5 is not None:
        try:
            await c5.mark_changed(ui_call_identity(session_id, info.get("model")))
        except Exception as exc:
            log.warning("C5 mark_changed failed: %s", type(exc).__name__)
    info["draft_ms"] = 0
    out = await _run(info, get_agent(request).suggest(session_id, body.text))
    info["customer_text"] = body.text
    return out


@router.post("/calls/{session_id}/copilot/rewrite")
async def rewrite(session_id: str, body: RewriteBody, request: Request) -> dict:
    info = _copilot_call(request, session_id)
    return await _run(info, get_agent(request).rewrite(session_id, body.hint))


@router.post("/calls/{session_id}/copilot/decide")
async def decide(session_id: str, body: DecideBody, request: Request) -> dict:
    info = _copilot_call(request, session_id)
    return await _run(info, get_agent(request).decide(session_id, body.approve, body.reason))


@router.post("/calls/{session_id}/copilot/check")
async def check(session_id: str, body: ReplyBody, request: Request) -> dict:
    _copilot_call(request, session_id)
    return {"findings": await get_agent(request).check_reply(session_id, body.text)}


@router.post("/calls/{session_id}/copilot/send")
async def send(session_id: str, body: ReplyBody, request: Request, user=Depends(optional_user)) -> dict:
    info = _copilot_call(request, session_id)
    agent = get_agent(request)
    pending = await agent.pending(session_id)
    if pending is None:
        raise _conflict("no_open_turn")
    findings = await agent.check_reply(session_id, body.text)
    if any(f["severity"] == "error" for f in findings) and not body.acknowledged:
        raise HTTPException(422, {"code": "policy_warning", "message": "câu có lỗi, cần xác nhận trước khi gửi",
                                  "findings": findings})
    author = getattr(user, "display_name", None)
    try:
        sent = await agent.send_reply(session_id, body.text, author)
    except CopilotError as exc:
        raise _conflict(exc.code) from exc
    text = info.pop("customer_text", None) or pending["customer_text"]
    row = await _turn_row(agent, session_id, len(info["turns"]) + 1, text, sent["text"], info.pop("draft_ms", 0),
                          _prices(request))
    row["copilot"] = {"suggested": sent["suggested"], "edited": sent["edited"], "author": author,
                      "acknowledged": [f["kind"] for f in findings]}
    info["turns"].append(row)
    values = (await agent.graph.aget_state(agent._config(session_id))).values
    customer = _customer_public(values.get("customer"))
    if customer != info.get("customer"):  # identified in this turn: the UI refreshes the brief panel
        info["customer"], info["brief"] = customer, values.get("brief") or info.get("brief") or {}
        row["customer"], row["brief"] = customer, info["brief"]
    await _record_turn(request, agent, session_id, info, row, values)
    await _save_call(request, info)
    await sync_turn_sources(request, info, row)
    return {"turn": row}
