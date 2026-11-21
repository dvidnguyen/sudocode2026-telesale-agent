"""Runtime & dev-eval QA Incident Ticket store (Guard, Jev, Tool, Prompt triage).

Kept strictly in PostgreSQL `public.qa_tickets`, separate from schema `c5`'s 7-relation M1 Knowledge Gap
allowlist. Auto-extraction scans ONLY live UI calls and `dev`/`public-sample` runs — never frozen `test_v1`
evaluation runs.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from psycopg_pool import AsyncConnectionPool

from core.agent.observe import ABSTAIN_RX
from core.agent.pii import hide
from core.agent.prompts import CLOSING_CUE, PLAYBOOK_VERSION
from gateway.trace_helpers import (
    catalog_version_short,
    extract_docs,
    format_tool_calls,
    git_revision_short,
    mask_guard_events,
    mask_value,
)

TICKET_ID_RX = re.compile(r"^[A-Za-z0-9_-]{4,40}$")
PRICE_QUOTED_RX = re.compile(
    r"(?:\b\d{1,3}(?:[.,]\d{3})+\b|\b\d+(?:[.,]\d+)?\s*(?:triệu|nghìn|ngàn|k|đ|đồng)\b)",
    re.I,
)
ABSTAIN_PHRASE_RX = re.compile(r"chưa có|chưa kinh doanh|không bán|hết hàng", re.I)

QA_STATUSES = ("open", "triaged", "approved", "rejected", "applied", "verified")
QA_CATEGORIES = (
    "knowledge_gap",
    "retrieval",
    "tool",
    "prompt",
    "guard_false_positive",
    "guard_ok",
    "label_error",
    "handoff",
    "unclear",
)
FIX_LAYERS = ("tool_desc", "prompt", "code_guard", "rag_doc", "retrieval", "none")
TRIGGER_SOURCES = (
    "guard_fallback",
    "guard_regenerate",
    "guard_flag",
    "jev_flag",
    "tool_error",
    "tool_empty",
    "turn_error",
    "ui_feedback",
    "manual",
)

DEFAULT_FIX_BY_CATEGORY: dict[str, str] = {
    "knowledge_gap": "rag_doc",
    "retrieval": "retrieval",
    "tool": "tool_desc",
    "prompt": "prompt",
    "guard_false_positive": "code_guard",
    "guard_ok": "none",
    "label_error": "none",
    "handoff": "prompt",
    "unclear": "none",
}


def make_ticket_id(source_kind: str, origin_ref: str, turn: int | None, trigger_source: str) -> str:
    raw = f"{source_kind}:{origin_ref}:{turn if turn is not None else 'call'}:{trigger_source}"
    return "QA" + hashlib.sha256(raw.encode()).hexdigest()[:22]


def _is_allowed_qa_eval_run(dir_name: str, run_id: str | None) -> bool:
    joined = f"{dir_name} {run_id or ''}".casefold()
    if "test-v1" in joined or "test_v1" in joined:
        return False
    return "dev" in joined or "public-sample" in joined


def _jev_issues(judge: Any, judge_tool: Any) -> list[dict]:
    issues: list[dict] = []
    for item in judge_tool or []:
        if not isinstance(item, dict):
            continue
        decision = item.get("decision") or {}
        if item.get("error") or decision.get("approved") is False or decision.get("action") == "block":
            issues.append(
                {
                    "source": "jev_tool",
                    "tool": item.get("tool"),
                    "action": decision.get("action") or ("error" if item.get("error") else "deny"),
                    "findings": decision.get("findings") or ([item.get("error")] if item.get("error") else []),
                }
            )
    if isinstance(judge, dict):
        decision = judge.get("decision") or {}
        findings = decision.get("findings") or []
        if findings or decision.get("approved") is False or decision.get("action") == "block" or judge.get("error"):
            issues.append(
                {
                    "source": "jev_verify",
                    "action": decision.get("action") or "flag",
                    "findings": findings or ([judge.get("error")] if judge.get("error") else []),
                }
            )
    return mask_value(issues)


def _has_tool_or_abstain(turn: dict, agent_text: str) -> bool:
    return bool(ABSTAIN_RX.search(agent_text) or ABSTAIN_PHRASE_RX.search(agent_text))


def evaluate_turn_ticket(
    turn_data: dict,
    *,
    source_kind: str,
    run_id: str | None,
    run_dir: str | None,
    scenario: str | None,
    call_name: str | None,
    session_id: str | None,
    trace_ref: str | None,
    git_revision: str | None,
    playbook_version: str | None,
    catalog_version: str | None,
    feedback: dict | None = None,
    judge_override: Any = None,
) -> dict | None:
    """Return one structured QA Ticket dict when a turn shows Guard/Jev/Tool/Error/Feedback signal, else None."""
    turn_no = int(turn_data.get("turn") or 0) or None
    customer_text = hide(str(turn_data.get("customer_text") or turn_data.get("_customer_text_norm") or "").strip())
    if customer_text == CLOSING_CUE and not (turn_data.get("guard") or turn_data.get("_guard") or turn_data.get("fallback") or turn_data.get("_fallback")):
        customer_text = ""
    agent_text = hide(str(turn_data.get("agent_text") or "").strip())
    fallback = turn_data.get("fallback") or turn_data.get("_fallback")
    guard_events = mask_guard_events(turn_data.get("guard") or turn_data.get("_guard"))
    judge = judge_override if judge_override is not None else (turn_data.get("judge") or turn_data.get("_judge"))
    judge_tool = turn_data.get("judge_tool") or turn_data.get("_judge_tool")
    jev_notes = _jev_issues(judge, judge_tool)
    tool_calls = format_tool_calls(turn_data.get("tool_calls"))
    retrieved_docs = extract_docs(turn_data.get("retrieval") or turn_data.get("_retrieval"))

    err_tools = [t for t in tool_calls if t["status"] == "error"]
    empty_tools = [t for t in tool_calls if t["status"] == "empty"]
    drafts = [e["removed"] for e in guard_events if e.get("removed")]
    draft_text = "\n---\n".join(dict.fromkeys(drafts)) if drafts else None
    guard_kinds = sorted({k for e in guard_events for k in (e.get("kinds") or [])})

    has_guard_fb = fallback == "guard" or any(e.get("action") == "fallback" for e in guard_events)
    has_guard_flag = any(e.get("action") == "flag" for e in guard_events)
    has_guard_regen = any(e.get("action") == "regenerate" for e in guard_events)
    has_turn_err = fallback in ("llm_error", "turn_error")
    has_down_fb = isinstance(feedback, dict) and feedback.get("vote") == "down"
    empty_suspect = bool(
        empty_tools
        and (has_guard_fb or has_guard_regen or (PRICE_QUOTED_RX.search(agent_text) and not _has_tool_or_abstain(turn_data, agent_text)))
    )

    trigger_source: str | None = None
    severity = "medium"
    heard_wrong = True
    suggested_cat = "tool"
    fix_layer = "tool_desc"
    impact = ""
    diagnosis = ""
    proposed_fix_note = ""

    if has_guard_fb:
        trigger_source = "guard_fallback"
        severity = "high"
        suggested_cat = "tool" if (err_tools or empty_tools) else "prompt"
        fix_layer = "tool_desc" if suggested_cat == "tool" else "prompt"
        kinds_txt = f" ({', '.join(guard_kinds)})" if guard_kinds else ""
        impact = f"Khách ĐÃ nhận câu fallback do Guard chặn hết lượt sinh lại{kinds_txt}."
        diagnosis = "Chẩn đoán máy đề xuất (chưa xác nhận): Bản nháp vi phạm kiểm tra nguồn/giá nhiều lần nên Guard chuyển sang câu chữa cháy cố định."
        proposed_fix_note = "Kiểm tra lại bản nháp bị chặn + mô tả tool/prompt ở lượt này để Agent không tự suy số khi thiếu kết quả tool."
    elif jev_notes or has_guard_flag:
        trigger_source = "guard_flag" if has_guard_flag else "jev_flag"
        severity = "high"
        has_tool_block = any(j.get("source") == "jev_tool" for j in jev_notes)
        suggested_cat = "tool" if has_tool_block else "prompt"
        fix_layer = "tool_desc" if has_tool_block else "prompt"
        impact = "Jev/Guard gắn cờ cảnh báo hoặc chặn thao tác tool ở lượt này."
        diagnosis = "Chẩn đoán máy đề xuất (chưa xác nhận): Kiểm tra chéo Jev/Guard phát hiện rủi ro hoặc tool call chưa đạt điều kiện."
        proposed_fix_note = "Đối chiếu rule Guard và log Jev để xem do lỗi prompt/tool hay Guard/Jev bắt nhầm (guard_false_positive)."
    elif has_turn_err:
        trigger_source = "turn_error"
        severity = "high"
        suggested_cat = "tool"
        fix_layer = "code_guard"
        impact = f"Khách ĐÃ nhận câu báo lỗi kỹ thuật ({fallback})."
        diagnosis = f"Chẩn đoán máy đề xuất (chưa xác nhận): Lượt xử lý gặp sự cố {fallback}, không phải thiếu tài liệu KB."
        proposed_fix_note = "Kiểm tra log kết nối model/MCP server và timeout ở lượt này."
    elif err_tools:
        trigger_source = "tool_error"
        severity = "high"
        names = ", ".join(dict.fromkeys(t["name"] for t in err_tools))
        suggested_cat = "tool"
        fix_layer = "tool_desc"
        impact = f"Tool lỗi trong lượt trả lời ({names}); dễ làm Agent thiếu dữ liệu hoặc hẹn nhầm."
        diagnosis = f"Chẩn đoán máy đề xuất (chưa xác nhận): Lỗi khi gọi {names} (thường do model truyền sai SKU hoặc thiếu trường bắt buộc)."
        proposed_fix_note = f"Kiểm tra tham số đầu vào của {names} và hướng dẫn/mô tả tool tương ứng."
    elif has_guard_regen:
        trigger_source = "guard_regenerate"
        severity = "medium"
        heard_wrong = False
        if err_tools or empty_tools:
            suggested_cat = "tool"
            fix_layer = "tool_desc"
            diagnosis = "Chẩn đoán máy đề xuất (chưa xác nhận): Tool chưa trả dữ liệu đủ khiến Agent định tự điền số ở bản nháp; Guard đã chặn kịp trước khi khách nghe."
        else:
            suggested_cat = "guard_ok"
            fix_layer = "none"
            diagnosis = "Chẩn đoán máy đề xuất (chưa xác nhận): Guard chặn nháp (regenerate) và lượt sau Agent đã tự sửa trước khi khách nghe."
        kinds_txt = f" ({', '.join(guard_kinds)})" if guard_kinds else ""
        impact = f"Guard chặn kịp ở bản nháp{kinds_txt}; khách KHÔNG nghe câu sai."
        proposed_fix_note = "Nếu Agent tự sửa đúng sau regenerate → Từ chối mở sửa (guard_ok); nếu lặp lại nhiều làm tăng độ trễ → chỉnh prompt/tool."
    elif empty_suspect:
        trigger_source = "tool_empty"
        severity = "high"
        names = ", ".join(dict.fromkeys(t["name"] for t in empty_tools))
        suggested_cat = "tool"
        fix_layer = "tool_desc"
        impact = f"Tool {names} trả về 0 kết quả nhưng câu trả lời cuối vẫn nhắc số/giá."
        diagnosis = f"Chẩn đoán máy đề xuất (chưa xác nhận): {names} trả rỗng khi khách nhắc sản phẩm; cần kiểm tra query tìm kiếm hay nguồn dữ liệu."
        proposed_fix_note = "Kiểm tra lại từ khóa model truyền vào catalog__search / kb__search hoặc cải thiện truy hồi."
    elif has_down_fb:
        trigger_source = "ui_feedback"
        severity = "high"
        reason = (feedback or {}).get("reason") or "khac"
        suggested_cat = {
            "loi_tool": "tool",
            "sai_gia_km": "prompt",
            "thieu_kien_thuc": "knowledge_gap",
            "hoi_lai_hoac_dai": "prompt",
        }.get(reason, "prompt")
        fix_layer = DEFAULT_FIX_BY_CATEGORY[suggested_cat]
        impact = f"Nhân viên đánh dấu 👎 trên Web UI (lý do: {reason})."
        note = (feedback or {}).get("note")
        diagnosis = "Chẩn đoán máy đề xuất (chưa xác nhận): Phản hồi tiêu cực trực tiếp từ nhân viên kiểm tra UI" + (f": {note}" if note else ".")
        proposed_fix_note = "Đối chiếu câu trả lời cuối với tài liệu/tool; nếu là thiếu kiến thức thật có thể đẩy sang M1."

    if trigger_source is None:
        return None

    origin_ref = session_id or f"{run_id}:{scenario}:{call_name}"
    guard_notes = guard_events + jev_notes
    if fallback and not guard_events:
        guard_notes.append({"kinds": [str(fallback)], "action": "fallback", "removed": draft_text or ""})

    return {
        "id": make_ticket_id(source_kind, origin_ref, turn_no, trigger_source),
        "trigger_source": trigger_source,
        "severity": severity,
        "source_kind": source_kind,
        "run_id": run_id,
        "run_dir": run_dir,
        "scenario": scenario,
        "call_name": call_name,
        "session_id": session_id,
        "turn": turn_no,
        "trace_ref": trace_ref,
        "git_revision": git_revision,
        "playbook_version": playbook_version,
        "catalog_version": catalog_version,
        "customer_text": customer_text,
        "draft_agent_text": draft_text,
        "final_agent_text": agent_text,
        "tool_calls": tool_calls,
        "retrieved_docs": retrieved_docs,
        "guard_notes": guard_notes,
        "customer_heard_wrong": heard_wrong,
        "impact_summary": impact,
        "repeat_count": 1,
        "suggested_category": suggested_cat,
        "diagnosis_note": diagnosis,
        "proposed_fix_layer": fix_layer,
        "proposed_fix_note": proposed_fix_note,
        "linked_gap_id": (feedback or {}).get("proposed_case_id") if isinstance(feedback, dict) else None,
    }


def _apply_repeat_counts(tickets: list[dict]) -> list[dict]:
    counts: dict[tuple, int] = {}
    for t in tickets:
        first_tool = t["tool_calls"][0]["name"] if t["tool_calls"] else ""
        key = (t.get("run_id") or "", t["trigger_source"], first_tool)
        counts[key] = counts.get(key, 0) + 1
    for t in tickets:
        first_tool = t["tool_calls"][0]["name"] if t["tool_calls"] else ""
        key = (t.get("run_id") or "", t["trigger_source"], first_tool)
        t["repeat_count"] = counts[key]
    return tickets


def _row_to_dict(r: dict) -> dict:
    return {
        "id": r["id"],
        "trigger_source": r["trigger_source"],
        "severity": r["severity"],
        "status": r["status"],
        "source_kind": r["source_kind"],
        "run_id": r["run_id"],
        "run_dir": r["run_dir"],
        "scenario": r["scenario"],
        "call_name": r["call_name"],
        "session_id": r["session_id"],
        "turn": r["turn"],
        "trace_ref": r["trace_ref"],
        "git_revision": r["git_revision"],
        "playbook_version": r["playbook_version"],
        "catalog_version": r["catalog_version"],
        "customer_text": r["customer_text"],
        "draft_agent_text": r["draft_agent_text"],
        "final_agent_text": r["final_agent_text"],
        "tool_calls": r["tool_calls"] or [],
        "retrieved_docs": r["retrieved_docs"] or [],
        "guard_notes": r["guard_notes"] or [],
        "customer_heard_wrong": bool(r["customer_heard_wrong"]),
        "impact_summary": r["impact_summary"],
        "repeat_count": int(r["repeat_count"] or 1),
        "suggested_category": r["suggested_category"],
        "diagnosis_note": r["diagnosis_note"],
        "proposed_fix_layer": r["proposed_fix_layer"],
        "proposed_fix_note": r["proposed_fix_note"],
        "confirmed_category": r["confirmed_category"],
        "fix_layer": r["fix_layer"],
        "target_files": r["target_files"] or [],
        "risk_note": r["risk_note"],
        "regression_test_ref": r["regression_test_ref"],
        "decision_rationale": r["decision_rationale"],
        "reviewer": r["reviewer"],
        "reviewed_at": r["reviewed_at"].isoformat(timespec="seconds") if r.get("reviewed_at") else None,
        "verification_note": r["verification_note"],
        "verified_golden_set": r["verified_golden_set"],
        "rollback_ref": r["rollback_ref"],
        "linked_gap_id": r["linked_gap_id"],
        "created_at": r["created_at"].isoformat(timespec="seconds") if r.get("created_at") else None,
        "updated_at": r["updated_at"].isoformat(timespec="seconds") if r.get("updated_at") else None,
    }


def _dump(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False)


class QaTicketStore:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def upsert_tickets(self, tickets: list[dict]) -> int:
        if not tickets:
            return 0
        async with self.pool.connection() as conn, conn.transaction():
            for t in tickets:
                await conn.execute(
                    "INSERT INTO qa_tickets ("
                    "id, trigger_source, severity, source_kind, run_id, run_dir, scenario, call_name, session_id, turn, "
                    "trace_ref, git_revision, playbook_version, catalog_version, customer_text, draft_agent_text, "
                    "final_agent_text, tool_calls, retrieved_docs, guard_notes, customer_heard_wrong, impact_summary, "
                    "repeat_count, suggested_category, diagnosis_note, proposed_fix_layer, proposed_fix_note, linked_gap_id, updated_at"
                    ") VALUES ("
                    "%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
                    "%s, %s, %s, %s, %s, %s, "
                    "%s, %s::jsonb, %s::jsonb, %s::jsonb, %s, %s, "
                    "%s, %s, %s, %s, %s, %s, now()"
                    ") ON CONFLICT (id) DO UPDATE SET "
                    "severity=CASE WHEN qa_tickets.status='open' THEN EXCLUDED.severity ELSE qa_tickets.severity END, "
                    "draft_agent_text=COALESCE(EXCLUDED.draft_agent_text, qa_tickets.draft_agent_text), "
                    "final_agent_text=EXCLUDED.final_agent_text, "
                    "tool_calls=EXCLUDED.tool_calls, retrieved_docs=EXCLUDED.retrieved_docs, guard_notes=EXCLUDED.guard_notes, "
                    "customer_heard_wrong=EXCLUDED.customer_heard_wrong, impact_summary=EXCLUDED.impact_summary, "
                    "repeat_count=EXCLUDED.repeat_count, "
                    "linked_gap_id=COALESCE(qa_tickets.linked_gap_id, EXCLUDED.linked_gap_id), "
                    "updated_at=now()",
                    (
                        t["id"],
                        t["trigger_source"],
                        t["severity"],
                        t["source_kind"],
                        t.get("run_id"),
                        t.get("run_dir"),
                        t.get("scenario"),
                        t.get("call_name"),
                        t.get("session_id"),
                        t.get("turn"),
                        t.get("trace_ref"),
                        t.get("git_revision"),
                        t.get("playbook_version"),
                        t.get("catalog_version"),
                        t.get("customer_text") or "",
                        t.get("draft_agent_text"),
                        t.get("final_agent_text") or "",
                        _dump(t.get("tool_calls") or []),
                        _dump(t.get("retrieved_docs") or []),
                        _dump(t.get("guard_notes") or []),
                        bool(t.get("customer_heard_wrong", True)),
                        t.get("impact_summary") or "",
                        int(t.get("repeat_count") or 1),
                        t.get("suggested_category") or "tool",
                        t.get("diagnosis_note") or "",
                        t.get("proposed_fix_layer") or "none",
                        t.get("proposed_fix_note"),
                        t.get("linked_gap_id"),
                    ),
                )
        return len(tickets)

    async def sync_ui_turn(
        self,
        root: Path,
        info: dict,
        turn_row: dict,
        *,
        fb: dict | None = None,
        judge_note: dict | None = None,
    ) -> dict | None:
        if (info.get("result") or {}).get("deleted") or (info.get("c5_summary") or {}).get("status") == "restricted":
            return None
        sid = info["session_id"]
        ticket = evaluate_turn_ticket(
            turn_row,
            source_kind="ui",
            run_id="ui-live",
            run_dir=None,
            scenario=f"ui:{sid[:12]}",
            call_name="call_1",
            session_id=sid,
            trace_ref=f"/trace?session={sid}",
            git_revision=git_revision_short(str(root)),
            playbook_version=PLAYBOOK_VERSION,
            catalog_version=catalog_version_short(str(root)),
            feedback=fb,
            judge_override=judge_note,
        )
        if ticket is not None:
            await self.upsert_tickets([ticket])
        return ticket

    async def sync_from_sources(
        self,
        root: Path,
        ui_calls: dict[str, dict],
        feedback_by_session: dict[str, dict[int, dict]],
        *,
        eval_limit: int = 1,
    ) -> dict:
        tickets: list[dict] = []
        git_rev = git_revision_short(str(root))
        cat_ver = catalog_version_short(str(root))

        for sid, info in ui_calls.items():
            if (info.get("result") or {}).get("deleted") or (info.get("c5_summary") or {}).get("status") == "restricted":
                continue
            fbs = feedback_by_session.get(sid) or {}
            for row in info.get("turns") or []:
                t = evaluate_turn_ticket(
                    row,
                    source_kind="ui",
                    run_id="ui-live",
                    run_dir=None,
                    scenario=f"ui:{sid[:12]}",
                    call_name="call_1",
                    session_id=sid,
                    trace_ref=f"/trace?session={sid}",
                    git_revision=git_rev,
                    playbook_version=PLAYBOOK_VERSION,
                    catalog_version=cat_ver,
                    feedback=fbs.get(row.get("turn")),
                )
                if t is not None:
                    tickets.append(t)

        runs_scanned: list[str] = []
        runs_dir = root / "eval" / "runs"
        if runs_dir.exists():
            dirs = sorted((d for d in runs_dir.iterdir() if d.is_dir() and (d / "full.jsonl").exists()), reverse=True)
            for d in dirs:
                hpath = d / "handoff.json"
                run_id = d.name
                if hpath.exists():
                    try:
                        run_id = json.loads(hpath.read_text(encoding="utf-8")).get("run_id") or d.name
                    except (OSError, ValueError):
                        pass
                if not _is_allowed_qa_eval_run(d.name, run_id):
                    continue
                runs_scanned.append(d.name)
                pb_by_call: dict[tuple[str, str], str] = {}
                for line in (d / "full.jsonl").read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    sc, cl = str(r.get("scenario_id") or ""), str(r.get("call") or "")
                    if r.get("_playbook_version"):
                        pb_by_call[(sc, cl)] = str(r["_playbook_version"])
                    t = evaluate_turn_ticket(
                        r,
                        source_kind="eval_dev",
                        run_id=str(r.get("run_id") or run_id),
                        run_dir=d.name,
                        scenario=sc or None,
                        call_name=cl or None,
                        session_id=None,
                        trace_ref=f"eval/runs/{d.name}/full.jsonl",
                        git_revision=git_rev,
                        playbook_version=pb_by_call.get((sc, cl)) or PLAYBOOK_VERSION,
                        catalog_version=cat_ver,
                    )
                    if t is not None:
                        tickets.append(t)
                if len(runs_scanned) >= eval_limit:
                    break

        _apply_repeat_counts(tickets)
        synced = await self.upsert_tickets(tickets)
        return {"synced": synced, "runs_scanned": runs_scanned}

    async def create_manual_ticket(self, root: Path, body: dict) -> dict:
        sid = body.get("session_id")
        turn = body.get("turn")
        origin = sid or f"manual:{body.get('scenario') or ''}:{body.get('question') or ''}"
        tid = make_ticket_id("manual", origin, turn, "manual")
        ticket = {
            "id": tid,
            "trigger_source": "manual",
            "severity": body.get("severity") or "high",
            "source_kind": "ui" if sid else "eval_dev",
            "run_id": body.get("run_id") or ("ui-live" if sid else "manual"),
            "run_dir": body.get("run_dir"),
            "scenario": body.get("scenario") or (f"ui:{sid[:12]}" if sid else "manual"),
            "call_name": body.get("call_name") or "call_1",
            "session_id": sid,
            "turn": turn,
            "trace_ref": body.get("trace_ref"),
            "git_revision": git_revision_short(str(root)),
            "playbook_version": PLAYBOOK_VERSION,
            "catalog_version": catalog_version_short(str(root)),
            "customer_text": hide(str(body.get("customer_text") or "").strip()),
            "draft_agent_text": hide(str(body["draft_agent_text"]).strip()) if body.get("draft_agent_text") else None,
            "final_agent_text": hide(str(body.get("final_agent_text") or "").strip()),
            "tool_calls": mask_value(body.get("tool_calls") or []),
            "retrieved_docs": mask_value(body.get("retrieved_docs") or []),
            "guard_notes": mask_value(body.get("guard_notes") or []),
            "customer_heard_wrong": bool(body.get("customer_heard_wrong", True)),
            "impact_summary": hide(str(body.get("impact_summary") or "Ticket tạo thủ công để kỹ sư/người duyệt kiểm tra.")),
            "repeat_count": 1,
            "suggested_category": body.get("suggested_category") or "tool",
            "diagnosis_note": hide(str(body.get("diagnosis_note") or "")),
            "proposed_fix_layer": body.get("proposed_fix_layer") or DEFAULT_FIX_BY_CATEGORY.get(body.get("suggested_category") or "tool", "none"),
            "proposed_fix_note": hide(str(body["proposed_fix_note"])) if body.get("proposed_fix_note") else None,
            "linked_gap_id": None,
        }
        await self.upsert_tickets([ticket])
        return (await self.get_ticket(tid)) or ticket

    async def get_ticket(self, tid: str) -> dict | None:
        async with self.pool.connection() as conn:
            row = await (await conn.execute("SELECT * FROM qa_tickets WHERE id=%s", (tid,))).fetchone()
        return _row_to_dict(row) if row is not None else None

    async def list_tickets(
        self,
        *,
        status: str = "all",
        category: str = "all",
        trigger_source: str = "all",
        impact: str = "all",
        severity: str = "all",
        q: str = "",
        limit: int = 200,
    ) -> dict:
        async with self.pool.connection() as conn:
            rows = await (
                await conn.execute(
                    "SELECT * FROM qa_tickets ORDER BY "
                    "CASE status WHEN 'open' THEN 0 WHEN 'triaged' THEN 1 WHEN 'approved' THEN 2 "
                    "WHEN 'applied' THEN 3 WHEN 'verified' THEN 4 ELSE 5 END, "
                    "customer_heard_wrong DESC, repeat_count DESC, updated_at DESC"
                )
            ).fetchall()

        all_items = [_row_to_dict(r) for r in rows]
        summary = {
            "total": len(all_items),
            "open": sum(1 for t in all_items if t["status"] == "open"),
            "triaged": sum(1 for t in all_items if t["status"] == "triaged"),
            "approved": sum(1 for t in all_items if t["status"] == "approved"),
            "rejected": sum(1 for t in all_items if t["status"] == "rejected"),
            "applied": sum(1 for t in all_items if t["status"] == "applied"),
            "verified": sum(1 for t in all_items if t["status"] == "verified"),
            "heard_wrong": sum(1 for t in all_items if t["customer_heard_wrong"]),
            "blocked_draft": sum(1 for t in all_items if not t["customer_heard_wrong"]),
        }

        needle = q.strip().casefold()
        filtered = []
        for t in all_items:
            effective_cat = t["confirmed_category"] or t["suggested_category"]
            if status != "all" and t["status"] != status:
                continue
            if category != "all" and effective_cat != category:
                continue
            if trigger_source != "all" and t["trigger_source"] != trigger_source:
                continue
            if impact == "heard_wrong" and not t["customer_heard_wrong"]:
                continue
            if impact == "blocked_draft" and t["customer_heard_wrong"]:
                continue
            if severity != "all" and t["severity"] != severity:
                continue
            if needle:
                tools_str = " ".join(tc.get("name", "") for tc in t["tool_calls"])
                hay = f"{t['id']} {t['scenario'] or ''} {t['customer_text']} {t['final_agent_text']} {tools_str} {t['diagnosis_note']}".casefold()
                if needle not in hay:
                    continue
            filtered.append(t)
            if len(filtered) >= limit:
                break
        return {"tickets": filtered, "total": len(filtered), "summary": summary}

    async def apply_decision(
        self,
        tid: str,
        *,
        decision: str,
        reviewer: str,
        rationale: str,
        confirmed_category: str | None = None,
        fix_layer: str | None = None,
        target_files: list[str] | None = None,
        risk_note: str | None = None,
        regression_test_ref: str | None = None,
        trace_ref: str | None = None,
        verification_note: str | None = None,
        verified_golden_set: str | None = None,
        rollback_ref: str | None = None,
        linked_gap_id: str | None = None,
    ) -> dict:
        existing = await self.get_ticket(tid)
        if existing is None:
            raise KeyError("Không tìm thấy ticket QA này.")
        status_map = {
            "approve": "approved",
            "request_revision": "triaged",
            "reject": "rejected",
            "mark_applied": "applied",
            "mark_verified": "verified",
        }
        if decision not in status_map:
            raise ValueError("Quyết định không hợp lệ.")
        new_status = status_map[decision]
        cat = confirmed_category or existing["confirmed_category"] or existing["suggested_category"]
        if cat not in QA_CATEGORIES:
            raise ValueError("Phân loại nguyên nhân không hợp lệ.")
        layer = fix_layer or existing["fix_layer"] or DEFAULT_FIX_BY_CATEGORY.get(cat, "none")
        if layer not in FIX_LAYERS:
            raise ValueError("Tầng sửa đề xuất không hợp lệ.")

        files = [f.strip() for f in (target_files if target_files is not None else existing["target_files"]) if isinstance(f, str) and f.strip()]
        async with self.pool.connection() as conn:
            row = await (
                await conn.execute(
                    "UPDATE qa_tickets SET status=%s, confirmed_category=%s, fix_layer=%s, "
                    "target_files=%s::jsonb, risk_note=%s, regression_test_ref=%s, decision_rationale=%s, "
                    "reviewer=%s, reviewed_at=now(), trace_ref=COALESCE(%s, trace_ref), "
                    "verification_note=COALESCE(%s, verification_note), "
                    "verified_golden_set=COALESCE(%s, verified_golden_set), "
                    "rollback_ref=COALESCE(%s, rollback_ref), "
                    "linked_gap_id=COALESCE(%s, linked_gap_id), "
                    "updated_at=now() WHERE id=%s RETURNING *",
                    (
                        new_status,
                        cat,
                        layer,
                        _dump(files),
                        hide(risk_note.strip()) if risk_note and risk_note.strip() else existing["risk_note"],
                        regression_test_ref.strip() if regression_test_ref and regression_test_ref.strip() else existing["regression_test_ref"],
                        hide(rationale.strip()),
                        hide(reviewer.strip()) or "supervisor",
                        trace_ref.strip() if trace_ref and trace_ref.strip() else None,
                        hide(verification_note.strip()) if verification_note and verification_note.strip() else None,
                        verified_golden_set.strip() if verified_golden_set and verified_golden_set.strip() else None,
                        rollback_ref.strip() if rollback_ref and rollback_ref.strip() else None,
                        linked_gap_id,
                        tid,
                    ),
                )
            ).fetchone()
        return _row_to_dict(row)
