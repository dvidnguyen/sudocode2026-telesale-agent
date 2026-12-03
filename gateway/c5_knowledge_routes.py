"""`/c5/knowledge`: the flow of the knowledge page. A reviewer gives the new information and who or what confirms
it; the review rationale is filled in here. Built on the same review / publish steps as `/c5/candidates`.

Only documents published from a case of this database can be edited or removed, so the team's committed
documents under `knowledge/approved/` cannot be touched from a machine that did not publish them.
"""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from core.backoffice.improve.knowledge_check import check_knowledge
from core.backoffice.improve.knowledge_gap import REOPEN_SQL, _text, lock_case, review
from core.backoffice.improve.store import mutation_lock
from core.backoffice.improve.triage import needs_official_fact, publish_blocker
from core.knowledge.sparse_colbert.config import COLLECTION_NAME
from core.knowledge.sparse_colbert.impl.ingest import parse_markdown
from core.knowledge.sparse_colbert.index_status import indexed_texts
from gateway.c5_routes import (SAFE_ID, _approved_ids, _gap_verdicts, _gateway_regression_turn, _judge_model, candidate_context,
                               _regression_cases, _root, _store, publish_candidate, refresh_search_index)
from gateway.deps import optional_user, supervisor_or_open
from gateway.knowledge_replay import replay_context

log = logging.getLogger(__name__)
router = APIRouter(prefix="/c5/knowledge", tags=["c5"], dependencies=[Depends(optional_user)])
RATIONALE = "Bổ sung tri thức từ giao diện."


class AnswerBody(BaseModel):
    answer: str = Field(min_length=2, max_length=4000)
    source: str = Field(min_length=3, max_length=300)  # who or which document confirms the answer
    official_fact: bool = False  # health questions: "this is the maker's published fact, not advice"


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _clean(text: str) -> str:
    try:
        return _text(text)
    except ValueError as exc:
        raise HTTPException(400, {"code": "invalid_value",
                                  "message": "Nội dung không được để trống, chứa số điện thoại hay địa chỉ khách, "
                                             "hoặc có dòng bắt đầu bằng ##."}) from exc


def _check_id(case_id: str) -> None:
    if not SAFE_ID.fullmatch(case_id):
        raise HTTPException(400, {"code": "invalid_value", "message": "case_id không hợp lệ"})


async def _allow(request: Request, case_id: str, answer: str, official_fact: bool) -> None:
    async with _store(request).connection() as conn:
        row = await (await conn.execute("SELECT question FROM gaps WHERE id=%s", (case_id,))).fetchone()
    question = row["question"] if row else None
    if blocker := publish_blocker(question, answer):
        raise HTTPException(400, {"code": "not_publishable", "message": blocker})
    tags = ((await _gap_verdicts(request.app)).get(case_id) or {}).get("tags")
    if not official_fact and needs_official_fact(question, tags):
        raise HTTPException(400, {"code": "needs_official_fact",
                                  "message": "Câu y tế: hãy xác nhận đây là thông tin hãng công bố, không phải lời tư vấn."})


async def _row(store, case_id: str) -> dict | None:
    async with store.connection() as conn:
        return await (await conn.execute("SELECT approved, category FROM gaps WHERE id=%s", (case_id,))).fetchone()


def _chunk_id(case_id: str) -> str:
    return f"TEAMGAP-{case_id}"


async def _index_states(root: Path, case_ids: list[str]) -> dict[str, str]:
    """Where each document stands in the search collection: "indexed" (same text), "outdated" (older text),
    "missing", or "unknown" when the collection cannot be asked."""
    found = await asyncio.to_thread(indexed_texts, [_chunk_id(i) for i in case_ids])
    states = {}
    for case_id in case_ids:
        if found is None:
            states[case_id] = "unknown"
            continue
        chunks, _, _ = parse_markdown(root / "knowledge" / "approved" / f"{case_id}.md")
        text = found.get(_chunk_id(case_id))
        states[case_id] = ("missing" if text is None
                           else "indexed" if chunks and text == chunks[0]["text"] else "outdated")
    return states


async def _destination(root: Path, case_id: str) -> dict:
    """The file written for a document and what the search collection says about it afterwards."""
    return {"case_id": case_id, "chunk_id": _chunk_id(case_id), "doc_path": f"knowledge/approved/{case_id}.md",
            "collection": COLLECTION_NAME, "index_state": (await _index_states(root, [case_id]))[case_id]}


def _last_test(test: dict | None, current_text: str) -> dict | None:
    """`stale`: the document was edited after this test, so the result no longer speaks for it."""
    return {**test, "stale": test.get("knowledge") != current_text} if test else None


@router.get("")
async def list_knowledge(request: Request) -> dict:
    """Documents added through C.5, newest first; `editable` when this database holds the case behind it."""
    store, root = _store(request), _root(request)
    questions = {c["case_id"]: c.get("question") for c in _regression_cases(root)}
    ids = sorted(_approved_ids(root))
    async with store.connection() as conn:
        rows = await (await conn.execute("SELECT id FROM gaps WHERE id = ANY(%s) AND approved=1", (ids,))).fetchall()
    owned = {r["id"] for r in rows}
    states = await _index_states(root, ids)
    ui_store = getattr(request.app.state, "ui_store", None)
    tests = await ui_store.knowledge_tests() if ui_store is not None else {}
    items = []
    for case_id in ids:
        path = root / "knowledge" / "approved" / f"{case_id}.md"
        chunks, _, _ = parse_markdown(path)
        if chunks:
            items.append({"case_id": case_id, "question": questions.get(case_id) or "", "answer": chunks[0]["text"],
                          "editable": case_id in owned, "updated_at": path.stat().st_mtime,
                          "source": chunks[0]["source_note"].removeprefix("Nguồn:").strip(),
                          "needs_official_fact": needs_official_fact(questions.get(case_id)),
                          "chunk_id": chunks[0]["chunk_id"], "doc_path": f"knowledge/approved/{path.name}",
                          "index_state": states[case_id],
                          "test": _last_test(tests.get(case_id), chunks[0]["text"])})
    items.sort(key=lambda x: (not x["editable"], -x["updated_at"]))
    return {"items": items, "collection": COLLECTION_NAME}


@router.post("/{case_id}", dependencies=[Depends(supervisor_or_open)])
async def teach(case_id: str, body: AnswerBody, request: Request, user=Depends(optional_user)) -> dict:
    """Review as a knowledge gap and publish in one step. Calling it again after a failed publish finishes the job."""
    _check_id(case_id)
    store = _store(request)
    answer, source = _clean(body.answer), _clean(_one_line(body.source))
    row = await _row(store, case_id)
    if row is None:
        raise HTTPException(404, {"code": "not_found", "message": "Không tìm thấy câu hỏi."})
    await _allow(request, case_id, answer, body.official_fact)
    try:
        if not row["approved"]:
            reviewer = getattr(user, "display_name", None) or "supervisor"
            await review(store, case_id, "knowledge_gap", RATIONALE, reviewer, answer, source)
        elif row["category"] == "knowledge_gap" and case_id not in _approved_ids(_root(request)):
            async with store.connection() as conn, conn.transaction():
                await mutation_lock(conn, store.schema)
                await lock_case(conn, case_id)
                await conn.execute("UPDATE gaps SET answer=%s, source=%s WHERE id=%s",
                                   (answer, source, case_id))
        else:
            raise HTTPException(409, {"code": "conflict", "message": "Câu này đã được xử lý rồi."})
    except ValueError as exc:
        raise HTTPException(409, {"code": "conflict", "message": str(exc)}) from exc
    published = await publish_candidate(case_id, request)
    return {**published, **await _destination(_root(request), case_id)}


async def _comparison(case_id: str, request: Request, question: str, turn: int | None = None) -> dict:
    try:
        context = await candidate_context(case_id, request)
    except HTTPException as exc:
        if exc.status_code != 404:
            raise
        context = {"available": False, "reason": "not_found"}
    try:
        preview = replay_context(context, question, turn)
    except ValueError as exc:
        raise HTTPException(400, {"code": "invalid_turn", "message": str(exc)}) from exc
    return {**preview, "brief": context.get("brief")}


@router.get("/{case_id}/comparison")
async def knowledge_comparison(case_id: str, request: Request, turn: int | None = Query(default=None, ge=1)) -> dict:
    _check_id(case_id)
    question = next((c.get("question") for c in _regression_cases(_root(request)) if c["case_id"] == case_id), None)
    if not question:
        raise HTTPException(404, {"code": "not_found", "message": "Không tìm thấy ca kiểm thử."})
    preview = await _comparison(case_id, request, question, turn)
    return {k: v for k, v in preview.items() if k != "brief"}


class TestBody(BaseModel):
    turn: int | None = Field(default=None, ge=1)


@router.post("/{case_id}/test", dependencies=[Depends(supervisor_or_open)])
async def test_knowledge(case_id: str, request: Request, body: TestBody | None = None) -> dict:
    """Ask the document's question to a fresh agent and grade the reply. Costs a few model calls."""
    _check_id(case_id)
    _store(request)
    root = _root(request)
    doc = root / "knowledge" / "approved" / f"{case_id}.md"
    chunks = parse_markdown(doc)[0] if doc.exists() else []
    question = next((c.get("question") for c in _regression_cases(root) if c["case_id"] == case_id), None)
    if not chunks or not question:
        raise HTTPException(404, {"code": "not_found", "message": "Không tìm thấy tài liệu hoặc câu hỏi để kiểm tra."})
    preview = await _comparison(case_id, request, question, body.turn if body else None)
    replay = preview["replay"]
    if preview["reason"] == "select_turn":
        raise HTTPException(409, {"code": "select_turn", "message": "Chọn lượt trong cuộc gọi gốc để chạy lại."})
    if preview["reason"] == "restricted":
        raise HTTPException(409, {"code": "restricted", "message": "Cuộc gọi gốc đã xóa theo yêu cầu riêng tư."})
    if replay:
        question = replay["before"]["question"]
    info = (getattr(request.app.state, "calls", None) or {}).get((replay or {}).get("session_id"), {})
    custom_turn = getattr(request.app.state, "regression_turn", None)
    turn = custom_turn or (lambda q: _gateway_regression_turn(
        request, q, history=replay["history"] if replay else None, brief=preview["brief"],
        on=info.get("on"), channel=info.get("channel")))
    model = getattr(request.app.state, "knowledge_check_model", None) or _judge_model(request.app)[0]
    try:
        result = await check_knowledge(question, chunks[0]["text"], chunks[0]["chunk_id"], turn, model)
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("C5 knowledge test failed: %s", type(exc).__name__)
        raise HTTPException(502, {"code": "test_failed",
                                  "message": f"Không chạy được trợ lý ({type(exc).__name__})."}) from exc
    result["comparison"] = replay
    result["changed"] = (" ".join(result["answer"].split()) != " ".join(replay["before"]["answer"].split())) if replay else None
    ui_store = getattr(request.app.state, "ui_store", None)
    if ui_store is not None:
        await ui_store.save_knowledge_test(case_id, result)
    return {**result, "stale": False}


async def _published_case(request: Request, case_id: str):
    _check_id(case_id)
    store = _store(request)
    doc = _root(request) / "knowledge" / "approved" / f"{case_id}.md"
    row = await _row(store, case_id)
    if not doc.exists() or row is None or not row["approved"]:
        raise HTTPException(409, {"code": "conflict",
                                  "message": "Chỉ sửa hoặc gỡ được tri thức đã bổ sung từ máy này."})
    return store, doc


@router.put("/{case_id}", dependencies=[Depends(supervisor_or_open)])
async def update_knowledge(case_id: str, body: AnswerBody, request: Request) -> dict:
    store, doc = await _published_case(request, case_id)
    answer, source = _clean(body.answer), _clean(_one_line(body.source))
    await _allow(request, case_id, answer, body.official_fact)
    async with store.connection() as conn, conn.transaction():
        await mutation_lock(conn, store.schema)
        await conn.execute("UPDATE gaps SET answer=%s, source=%s WHERE id=%s", (answer, source, case_id))
        doc.write_text(f"Nguồn: {source}\n\n## [TEAMGAP-{case_id}] Câu hỏi đã duyệt\n{answer}\n", encoding="utf-8")
    refreshed = await refresh_search_index(request)
    return {**refreshed, **await _destination(_root(request), case_id)}


@router.delete("/{case_id}", dependencies=[Depends(supervisor_or_open)])
async def remove_knowledge(case_id: str, request: Request) -> dict:
    """Take the document out of the knowledge base; the question is waiting for an answer again."""
    store, doc = await _published_case(request, case_id)
    case_file = _root(request) / "eval" / "testsets" / "knowledge_regression" / f"{case_id}.json"
    async with store.connection() as conn, conn.transaction():
        await mutation_lock(conn, store.schema)
        await conn.execute(REOPEN_SQL, (case_id,))
        doc.unlink()
        case_file.unlink(missing_ok=True)
    ui_store = getattr(request.app.state, "ui_store", None)
    if ui_store is not None:
        await ui_store.delete_knowledge_test(case_id)
    refreshed = await refresh_search_index(request)
    found = await asyncio.to_thread(indexed_texts, [_chunk_id(case_id)])
    return {"case_id": case_id, "chunk_id": _chunk_id(case_id), "doc_path": f"knowledge/approved/{case_id}.md",
            "collection": COLLECTION_NAME, **refreshed,
            "index_state": "unknown" if found is None else "outdated" if found else "missing"}
