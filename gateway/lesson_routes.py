"""HTTP workflow for versioned sales lessons, reviewed experiments and activation."""
import asyncio
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from config.env import optional_env
from core.backoffice.improve.lesson_library import LessonLibrary, GROUPS, TOPIC_GROUP, fingerprint, now
from core.backoffice.improve.lesson_experiments import compare, propose, validate_content
from core.backoffice.improve.reflection import LessonStore
from core.backoffice.improve.knowledge_gap import person
from gateway.deps import c5_reviewer, optional_user, supervisor_or_open
from core.agent.pii import hide

router = APIRouter(tags=["lessons"], dependencies=[Depends(optional_user)])
library = LessonLibrary()
_tasks = set()
_initialized = False
_init_lock = asyncio.Lock()


async def ready():
    global _initialized
    async with _init_lock:
        if not _initialized:
            await asyncio.to_thread(library.initialize, LessonStore().load())
            _initialized = True


class DecisionBody(BaseModel):
    revision: int
    status: Literal["approved", "active", "rejected", "retired", "edit", "assess"]
    reviewer: str = Field("", max_length=80)
    lesson: str | None = Field(None, min_length=15, max_length=1000)
    objection: str | None = None
    assessments: list[bool] | None = None
    reason: str = Field("", max_length=1000)


class TrialBody(BaseModel):
    revision: int
    lesson: str | None = Field(None, min_length=15, max_length=1000)
    objection: str | None = None


class GenerateBody(BaseModel):
    session_id: str = Field(min_length=1, max_length=150)


def current(rows, id):
    row = next((x for x in rows if x["id"] == id), None)
    if row is None:
        raise HTTPException(404, detail={"message": "Không tìm thấy bài học."})
    return row


@router.get("/lessons")
async def list_lessons(request: Request):
    await ready()
    rows = await asyncio.to_thread(library.list)
    for row in rows:
        uses = [{"call": key, "turn": turn.get("turn"), "at": turn.get("at"), "version": ref.get("version")}
                for key, call in request.app.state.calls.items() for turn in call.get("turns", [])
                for ref in turn.get("lesson_versions", []) if ref.get("id") == row["id"]]
        for evidence in row.get("evidence", []):
            evidence["available"] = evidence.get("call") in request.app.state.calls
        row["uses"] = sorted(uses, key=lambda use: use.get("at") or "", reverse=True)
    return {"lessons": rows, "rounds": await asyncio.to_thread(library.rounds), "in_prompt": __import__("os").environ.get("HARNESS_LESSON_LIBRARY", "").lower() == "true",
            "groups": GROUPS, "storage": "postgresql", "calls": [
                {"id": key, "turns": len(c.get("turns", [])), "label": hide(c.get("turns", [{}])[0].get("customer_text", ""))[:70]}
                for key, c in reversed(list(request.app.state.calls.items())) if c.get("ended") and c.get("turns")][:100]}


@router.post("/lessons/generate")
async def generate(body: GenerateBody, request: Request, user=Depends(supervisor_or_open)):
    await ready()
    if optional_env("C5_SYNTHETIC_AUTHORIZED", "false").lower() != "true":
        raise HTTPException(409, detail={"message": "Chưa bật quyền phân tích dữ liệu cuộc gọi giả lập C.5."})
    info = request.app.state.calls.get(body.session_id)
    if not info or not info.get("ended"):
        raise HTTPException(409, detail={"message": "Chọn cuộc gọi đã kết thúc."})
    call = {"id": body.session_id, "on": info.get("on"), "turns": [
        {"turn": t["turn"], "customer": hide(t.get("customer_text", "")), "agent": hide(t.get("agent_text", ""))}
        for t in info.get("turns", [])], "tools": [tool.get("name", "") for t in info.get("turns", []) for tool in t.get("tool_calls", [])], "guardrail": []}
    try:
        rows = await propose(request.app.state.runtime.roles["observer"], call)
        await asyncio.to_thread(library.add, rows)
        return {"count": sum(row["status"] == "proposed" for row in rows)}
    except Exception as exc:
        raise HTTPException(502, detail={"message": "Không tạo được đề xuất. Kiểm tra model và kết nối nhà cung cấp."}) from exc


@router.patch("/lessons/{lesson_id}")
async def decide(lesson_id: str, body: DecisionBody, request: Request, user=Depends(c5_reviewer)):
    await ready()
    reviewer = getattr(user, "display_name", None) or getattr(user, "name", None) or body.reviewer.strip()
    if not reviewer:
        raise HTTPException(422, detail={"message": "Cần tên người duyệt."})
    try:
        reviewer = person(reviewer)
    except ValueError as exc:
        raise HTTPException(422, detail={"message": "Người duyệt phải là người thật, không phải AI hay ủy quyền."}) from exc

    def update(row):
        state = row["status"]
        if state == "testing":
            raise ValueError("Chờ phép thử hoàn tất trước khi thay đổi bài học.")
        if body.status == "edit":
            if not body.lesson or body.objection not in TOPIC_GROUP:
                raise ValueError("Chọn tình huống và nhập nội dung bài học.")
            if state == "testing":
                raise ValueError("Chờ phép thử hoàn tất trước khi chỉnh sửa.")
            row.update(lesson=body.lesson.strip(), objection=body.objection, group=TOPIC_GROUP[body.objection])
            validate_content(row)
            row.update(version=row["version"] + 1, status="proposed", reasons=[], avoid="", suggested_reply=None)
        elif body.status == "approved":
            if state != "proposed":
                raise ValueError("Chỉ duyệt bài đang chờ duyệt.")
            validate_content(row)
            row.update(status="approved", reviewer=reviewer)
        elif body.status == "assess":
            trial = row.get("trials", [])[-1] if row.get("trials") else None
            if state != "approved" or not trial or trial["fingerprint"] != fingerprint(row) or trial["version"] != row["version"] or trial.get("mode") != "agent_sandbox":
                raise ValueError("Cần chạy thử phiên bản hiện tại.")
            if body.assessments is None or len(body.assessments) != len(trial["cases"]):
                raise ValueError("Đánh giá từng tình huống thử.")
            for case, verdict in zip(trial["cases"], body.assessments):
                if verdict and not case.get("observable_ok"):
                    raise ValueError("Có câu trả lời trống hoặc fallback. Cần chạy thử lại.")
                case["assessment"] = verdict
            trial.update(reviewer=reviewer, note=body.reason)
        elif body.status == "active":
            if optional_env("HARNESS_LESSON_LIBRARY", "false").lower() != "true":
                raise ValueError("Agent chưa bật sử dụng kho bài học. Chưa thể áp dụng bài học này.")
            validate_content(row)
            trial = row.get("trials", [])[-1] if row.get("trials") else None
            if state != "approved" or not trial or not trial.get("cases") or trial["fingerprint"] != fingerprint(row) or trial["version"] != row["version"] or trial.get("mode") != "agent_sandbox" or not all(c.get("assessment") is True and c.get("observable_ok") is True for c in trial["cases"]):
                raise ValueError("Cần duyệt và đánh giá đạt tất cả tình huống thử của phiên bản này.")
            row.update(status="active", reviewer=reviewer)
            row["active_snapshot"] = {k: row.get(k) for k in ("id", "version", "lesson", "avoid", "objection")}
        elif body.status == "retired":
            if state != "active" and not row.get("active_snapshot"):
                raise ValueError("Bài học hiện chưa áp dụng.")
            row["status"] = "retired"
            row.pop("active_snapshot", None)
        elif body.status == "rejected":
            if state not in ("proposed", "approved"):
                raise ValueError("Chỉ loại bài đang chờ duyệt hoặc chờ áp dụng.")
            row["status"] = "rejected"
        row["decision_note"] = body.reason
    try:
        return await asyncio.to_thread(library.mutate, lesson_id, body.revision, body.status, reviewer, update)
    except (KeyError, ValueError) as exc:
        raise HTTPException(409, detail={"message": str(exc)}) from exc


@router.post("/lessons/{lesson_id}/trial")
async def trial(lesson_id: str, body: TrialBody, request: Request, user=Depends(supervisor_or_open)):
    await ready()
    current(await asyncio.to_thread(library.list), lesson_id)
    def start(value):
        if value["status"] not in ("proposed", "approved"):
            raise ValueError("Chỉ chạy thử bài học đang chờ duyệt.")
        if body.objection is not None and body.objection not in TOPIC_GROUP:
            raise ValueError("Tình huống không hợp lệ.")
        if ((body.lesson is not None and body.lesson.strip() != value["lesson"])
                or (body.objection is not None and body.objection != value["objection"])):
            value["versions"].append({k: value.get(k) for k in ("version", "lesson", "avoid", "objection", "status")})
            value.update(lesson=body.lesson.strip() if body.lesson is not None else value["lesson"],
                         objection=body.objection or value["objection"], version=value["version"] + 1,
                         suggested_reply=None)
            value["group"] = TOPIC_GROUP[value["objection"]]
        validate_content(value)
        value.update(status="testing", trial_error=None, trial_started_at=now())
    try:
        started = await asyncio.to_thread(library.mutate, lesson_id, body.revision, "trial_started", "system", start)
    except ValueError as exc:
        raise HTTPException(409, detail={"message": str(exc)}) from exc
    async def run():
        try:
            result = await asyncio.wait_for(compare(started, request.app.state.runtime.roles["agent"], request.app.state.retriever, request.app.state.runtime.roles["decider"]), 300)
            def finish(value):
                value["trials"].append(result)
                value["status"] = "approved"
            await asyncio.to_thread(library.mutate, lesson_id, started["revision"], "trial_completed", "system", finish)
        except Exception:
            def fail(value):
                value.update(status="approved", trial_error="Chạy thử thất bại hoặc hết thời gian. Kiểm tra model rồi thử lại.")
            await asyncio.to_thread(library.mutate, lesson_id, started["revision"], "trial_failed", "system", fail)
    task = asyncio.create_task(run())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return started
