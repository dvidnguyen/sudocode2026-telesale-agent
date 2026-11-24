"""`/qa/*` Runtime & Dev QA Ticket endpoints (Guard, Jev, Tool, Prompt triage)."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from core.backoffice.improve.knowledge_gap import _text
from core.backoffice.improve.store import lock_gap_id, mutation_lock
from core.agent.pii import hide
from gateway.c5_routes import propose_ui_gap
from gateway.deps import optional_user, supervisor_or_open
from gateway.qa_tickets import QaTicketStore, TICKET_ID_RX
from gateway.trace_helpers import find_eval_context, format_ui_turns, sanitize_brief

router = APIRouter(prefix="/qa", tags=["qa"], dependencies=[Depends(optional_user)])
REPO_ROOT = Path(__file__).resolve().parents[1]


def _root(request: Request) -> Path:
    return getattr(request.app.state, "c5_root", None) or REPO_ROOT


def _qa(request: Request) -> QaTicketStore:
    store = getattr(request.app.state, "qa_store", None)
    if store is None:
        raise HTTPException(503, {"code": "storage_unavailable", "message": "QA Ticket store chưa sẵn sàng (cần PostgreSQL)."})
    return store


async def _ensure_bootstrapped(request: Request, store: QaTicketStore) -> None:
    if getattr(request.app.state, "qa_bootstrapped", False):
        return
    request.app.state.qa_bootstrapped = True
    current = await store.list_tickets(limit=1)
    if current["summary"]["total"] > 0:
        return
    ui_calls = getattr(request.app.state, "calls", None) or {}
    ui_store = getattr(request.app.state, "ui_store", None)
    fbs = await ui_store.all_feedback() if ui_store is not None else {}
    await store.sync_from_sources(_root(request), ui_calls, fbs)


class CreateQaTicketBody(BaseModel):
    session_id: str | None = None
    turn: int | None = Field(None, ge=1)
    scenario: str | None = Field(None, max_length=120)
    call_name: str | None = Field(None, max_length=60)
    run_id: str | None = Field(None, max_length=120)
    run_dir: str | None = Field(None, max_length=120)
    severity: Literal["high", "medium"] = "high"
    customer_text: str = Field(default="", max_length=2000)
    draft_agent_text: str | None = Field(None, max_length=2000)
    final_agent_text: str = Field(default="", max_length=2000)
    customer_heard_wrong: bool = True
    impact_summary: str | None = Field(None, max_length=500)
    suggested_category: Literal[
        "knowledge_gap",
        "retrieval",
        "tool",
        "prompt",
        "guard_false_positive",
        "guard_ok",
        "label_error",
        "handoff",
        "unclear",
    ] = "tool"
    diagnosis_note: str | None = Field(None, max_length=1000)
    proposed_fix_layer: Literal["tool_desc", "prompt", "code_guard", "rag_doc", "retrieval", "none"] | None = None
    proposed_fix_note: str | None = Field(None, max_length=1000)
    trace_ref: str | None = Field(None, max_length=500)


class DecisionBody(BaseModel):
    decision: Literal["approve", "request_revision", "reject", "mark_applied", "mark_verified"]
    rationale: str = Field(min_length=1, max_length=2000)
    confirmed_category: (
        Literal[
            "knowledge_gap",
            "retrieval",
            "tool",
            "prompt",
            "guard_false_positive",
            "guard_ok",
            "label_error",
            "handoff",
            "unclear",
        ]
        | None
    ) = None
    fix_layer: Literal["tool_desc", "prompt", "code_guard", "rag_doc", "retrieval", "none"] | None = None
    target_files: list[str] | None = None
    risk_note: str | None = Field(None, max_length=1000)
    regression_test_ref: str | None = Field(None, max_length=300)
    trace_ref: str | None = Field(None, max_length=500)
    verification_note: str | None = Field(None, max_length=1000)
    verified_golden_set: str | None = Field(None, max_length=200)
    rollback_ref: str | None = Field(None, max_length=200)
    push_to_m1: bool = False


async def _push_ticket_to_m1_gap(request: Request, ticket: dict) -> str | None:
    c5_store = getattr(request.app.state, "c5_store", None)
    if c5_store is None:
        return None
    q_raw = (ticket.get("customer_text") or ticket.get("impact_summary") or "").strip()
    if not q_raw:
        return None
    if ticket.get("session_id"):
        res = await propose_ui_gap(c5_store, session_id=ticket["session_id"], question=q_raw, turn=ticket.get("turn"))
        return res["case_id"]

    clean = hide(q_raw)
    try:
        validated = _text(clean)
    except ValueError:
        return None
    digest = hashlib.sha256(f"qa_gap:{ticket['id']}:{validated}".encode()).hexdigest()
    case_id = "QAGAP" + digest[:25]
    scen_ref = hashlib.sha256(f"qa_scenario:{ticket.get('scenario') or ticket['id']}".encode()).hexdigest()
    sess_ref = hashlib.sha256(f"qa_session:{ticket['id']}".encode()).hexdigest()
    async with c5_store.connection() as conn, conn.transaction():
        await mutation_lock(conn, c5_store.schema)
        await lock_gap_id(conn, case_id)
        if await (await conn.execute("SELECT 1 FROM c5_retired_ids WHERE id=%s", (case_id,))).fetchone():
            return None
        await conn.execute(
            "INSERT INTO gaps (id, scenario_ref, session_ref, question) VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING",
            (case_id, scen_ref, sess_ref, validated),
        )
    return case_id


@router.get("/tickets")
async def list_qa_tickets(
    request: Request,
    status: str = "all",
    category: str = "all",
    trigger_source: str = "all",
    impact: Literal["all", "heard_wrong", "blocked_draft"] = "all",
    severity: Literal["all", "high", "medium"] = "all",
    q: str = "",
    limit: int = Query(200, ge=1, le=500),
) -> dict:
    store = _qa(request)
    await _ensure_bootstrapped(request, store)
    return await store.list_tickets(
        status=status,
        category=category,
        trigger_source=trigger_source,
        impact=impact,
        severity=severity,
        q=q,
        limit=limit,
    )


@router.post("/tickets/sync", dependencies=[Depends(supervisor_or_open)])
async def sync_qa_tickets(request: Request, eval_limit: int = Query(2, ge=1, le=5)) -> dict:
    store = _qa(request)
    ui_calls = getattr(request.app.state, "calls", None) or {}
    ui_store = getattr(request.app.state, "ui_store", None)
    fbs = await ui_store.all_feedback() if ui_store is not None else {}
    res = await store.sync_from_sources(_root(request), ui_calls, fbs, eval_limit=eval_limit)
    request.app.state.qa_bootstrapped = True
    return res


@router.post("/tickets")
async def create_qa_ticket(body: CreateQaTicketBody, request: Request) -> dict:
    store = _qa(request)
    if body.session_id:
        calls = getattr(request.app.state, "calls", None) or {}
        info = calls.get(body.session_id)
        if info and ((info.get("result") or {}).get("deleted") or (info.get("c5_summary") or {}).get("status") == "restricted"):
            raise HTTPException(409, {"code": "restricted", "message": "Cuộc gọi đã xóa dữ liệu theo QT-06."})
    return await store.create_manual_ticket(_root(request), body.model_dump())


@router.get("/tickets/{ticket_id}/context")
async def qa_ticket_context(ticket_id: str, request: Request) -> dict:
    if not TICKET_ID_RX.fullmatch(ticket_id):
        raise HTTPException(400, {"code": "invalid_value", "message": "ticket_id không hợp lệ"})
    store = _qa(request)
    ticket = await store.get_ticket(ticket_id)
    if ticket is None:
        raise HTTPException(404, {"code": "not_found", "message": "Không tìm thấy ticket QA"})
    highlight = [int(ticket["turn"])] if ticket.get("turn") is not None else []

    sid = ticket.get("session_id")
    if sid:
        calls = getattr(request.app.state, "calls", None) or {}
        info = calls.get(sid)
        if info and ((info.get("result") or {}).get("deleted") or (info.get("c5_summary") or {}).get("status") == "restricted"):
            return {
                "ticket_id": ticket_id,
                "available": False,
                "reason": "restricted",
                "outcome": None,
                "brief": None,
                "highlight_turns": highlight,
                "turns": [],
            }
        if info is not None:
            ui_store = getattr(request.app.state, "ui_store", None)
            fb = await ui_store.session_feedback(sid) if ui_store is not None else {}
            turns = format_ui_turns(info, fb)
            return {
                "ticket_id": ticket_id,
                "available": bool(turns),
                "reason": None if turns else "empty",
                "outcome": (info.get("result") or {}).get("outcome"),
                "brief": sanitize_brief(info.get("brief")),
                "highlight_turns": highlight,
                "turns": turns,
            }

    _, outcome, brief, turns = find_eval_context(
        _root(request),
        dir_name=ticket.get("run_dir"),
        run_id=ticket.get("run_id"),
        scenario=ticket.get("scenario"),
        call_name=ticket.get("call_name"),
    )
    return {
        "ticket_id": ticket_id,
        "available": bool(turns),
        "reason": None if turns else "not_found",
        "outcome": outcome,
        "brief": brief,
        "highlight_turns": highlight,
        "turns": turns,
    }


@router.post("/tickets/{ticket_id}/decision", dependencies=[Depends(supervisor_or_open)])
async def decide_qa_ticket(
    ticket_id: str,
    body: DecisionBody,
    request: Request,
    user: Any = Depends(optional_user),
) -> dict:
    if not TICKET_ID_RX.fullmatch(ticket_id):
        raise HTTPException(400, {"code": "invalid_value", "message": "ticket_id không hợp lệ"})
    store = _qa(request)
    existing = await store.get_ticket(ticket_id)
    if existing is None:
        raise HTTPException(404, {"code": "not_found", "message": "Không tìm thấy ticket QA"})

    linked_gap_id = existing.get("linked_gap_id")
    if (
        body.push_to_m1
        and body.decision == "approve"
        and (body.confirmed_category or existing.get("suggested_category")) == "knowledge_gap"
        and not linked_gap_id
    ):
        linked_gap_id = await _push_ticket_to_m1_gap(request, existing)

    reviewer = getattr(user, "display_name", None) or "supervisor"
    try:
        updated = await store.apply_decision(
            ticket_id,
            decision=body.decision,
            reviewer=reviewer,
            rationale=body.rationale,
            confirmed_category=body.confirmed_category,
            fix_layer=body.fix_layer,
            target_files=body.target_files,
            risk_note=body.risk_note,
            regression_test_ref=body.regression_test_ref,
            trace_ref=body.trace_ref,
            verification_note=body.verification_note,
            verified_golden_set=body.verified_golden_set,
            rollback_ref=body.rollback_ref,
            linked_gap_id=linked_gap_id,
        )
    except KeyError as exc:
        raise HTTPException(404, {"code": "not_found", "message": str(exc)}) from exc
    except ValueError as exc:
        raise HTTPException(400, {"code": "invalid_value", "message": str(exc)}) from exc
    return updated
