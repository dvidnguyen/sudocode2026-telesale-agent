"""`/c5/*` and Web UI Knowledge Gap Loop integration (`core/c5/*`).

Gated behind explicit `C5_SYNTHETIC_AUTHORIZED=true` opt-in so real customer data never enters C.5
without RBAC/retention approval. Mutating actions (`review`, `publish`, regression `run`/`review`)
require `supervisor_or_open`. Keeps `c5` PostgreSQL schema strictly at its 7 core relations.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from config.env import optional_env
from core.c5 import C5Pipeline, CallIdentity
from core.c5.answer_regression import adjudicate, record_observation, run_case, write_new
from core.c5.knowledge_gap import CATEGORIES, _text, publish, review
from core.c5.store import Store, lock_gap_id, mutation_lock
from core.kb.chunks import load_chunks
from core.loop.pii import hide
from core.rag_sparse_colbert.impl.ingest import ingest_chunks, parse_markdown
from gateway.deps import optional_user, supervisor_or_open

log = logging.getLogger(__name__)
router = APIRouter(prefix="/c5", tags=["c5"], dependencies=[Depends(optional_user)])

REPO_ROOT = Path(__file__).resolve().parents[1]
SAFE_ID = re.compile(r"^[A-Za-z0-9]{1,32}$")


def c5_enabled() -> bool:
    return optional_env("C5_SYNTHETIC_AUTHORIZED", "false").lower() == "true"


def _root(request: Request) -> Path:
    return getattr(request.app.state, "c5_root", None) or REPO_ROOT


def ui_call_identity(session_id: str, model_label: str | None) -> CallIdentity:
    return CallIdentity(
        source="ui",
        execution_id="gateway",
        config=model_label or "runtime",
        scenario=f"ui:{session_id}",
        call="call_1",
        session=session_id,
        run_id="ui-live",
    )


async def open_c5_runtime(app: Any) -> None:
    """Attach `Store` and single-writer `C5Pipeline` to `app.state` when synthetic C.5 is opted in."""
    app.state.c5_store = None
    app.state.c5 = None
    if not c5_enabled():
        return
    store = Store(synthetic_authorized=True)
    await store.open(initialize=True)
    app.state.c5_store = store
    try:
        app.state.c5 = await C5Pipeline.open(synthetic_authorized=True)
    except RuntimeError as exc:
        log.warning("C5 writer lock unavailable (%s); UI calls will not auto-write to c5 schema", exc)


async def close_c5_runtime(app: Any) -> None:
    c5 = getattr(app.state, "c5", None)
    if c5 is not None:
        await c5.close()
        app.state.c5 = None
    store = getattr(app.state, "c5_store", None)
    if store is not None:
        await store.close()
        app.state.c5_store = None


def _store(request: Request) -> Store:
    store = getattr(request.app.state, "c5_store", None)
    if store is None:
        raise HTTPException(
            503,
            {
                "code": "c5_disabled",
                "message": "C.5 chưa bật trên gateway (cần C5_SYNTHETIC_AUTHORIZED=true trong .env).",
            },
        )
    return store


def _session_tombstone_id(session_id: str) -> str:
    digest = hashlib.sha256(f"ui_session:{session_id}".encode()).hexdigest()
    return "UISESS" + digest[:26]


async def _c5_restricted_session(store: Store, session_id: str) -> bool:
    tombstone = _session_tombstone_id(session_id)
    async with store.connection() as conn:
        row = await (
            await conn.execute(
                "SELECT 1 FROM c5_retired_ids WHERE id=%s "
                "UNION ALL "
                "SELECT 1 FROM c5_calls WHERE session=%s AND status='restricted' LIMIT 1",
                (tombstone, session_id),
            )
        ).fetchone()
    return row is not None


async def propose_ui_gap(
    store: Store,
    *,
    session_id: str,
    question: str,
    turn: int | None = None,
) -> dict:
    """Insert a manual Web UI / Trace knowledge-gap candidate into `c5.gaps` with PII masked."""
    if await _c5_restricted_session(store, session_id):
        raise HTTPException(409, {"code": "restricted", "message": "Cuộc gọi đã xóa dữ liệu theo QT-06."})
    clean = hide(question.strip())
    try:
        validated = _text(clean)
    except ValueError as exc:
        raise HTTPException(400, {"code": "invalid_value", "message": str(exc)}) from exc

    norm_q = " ".join(validated.casefold().split())
    turn_part = str(turn) if turn is not None else "call"
    digest = hashlib.sha256(f"{session_id}:{turn_part}:{norm_q}".encode()).hexdigest()
    case_id = "UIGAP" + digest[:25]
    scenario_ref = hashlib.sha256(f"ui_scenario:{session_id}".encode()).hexdigest()
    session_ref = hashlib.sha256(f"ui_session:{session_id}".encode()).hexdigest()

    async with store.connection() as conn, conn.transaction():
        await mutation_lock(conn, store.schema)
        await lock_gap_id(conn, case_id)
        if await (await conn.execute("SELECT 1 FROM c5_retired_ids WHERE id=%s", (case_id,))).fetchone():
            raise HTTPException(409, {"code": "retired_id", "message": "Candidate này đã bị xóa theo QT-06."})
        existing = await (await conn.execute("SELECT id, question, approved FROM gaps WHERE id=%s", (case_id,))).fetchone()
        if existing is not None:
            return {"case_id": case_id, "created": False, "question": existing["question"], "approved": bool(existing["approved"])}
        await conn.execute(
            "INSERT INTO gaps (id, scenario_ref, session_ref, question) VALUES (%s, %s, %s, %s)",
            (case_id, scenario_ref, session_ref, validated),
        )
    return {"case_id": case_id, "created": True, "question": validated, "approved": False}


async def retire_ui_gaps(store: Store, session_id: str) -> int:
    """Tombstone and remove manual `UIGAP*` proposals associated with a QT-06 deleted session."""
    session_ref = hashlib.sha256(f"ui_session:{session_id}".encode()).hexdigest()
    tombstone = _session_tombstone_id(session_id)
    async with store.connection() as conn, conn.transaction():
        await mutation_lock(conn, store.schema)
        await lock_gap_id(conn, tombstone)
        await conn.execute("INSERT INTO c5_retired_ids (id) VALUES (%s) ON CONFLICT DO NOTHING", (tombstone,))
        rows = await (
            await conn.execute("SELECT id FROM gaps WHERE session_ref=%s AND id LIKE 'UIGAP%%'", (session_ref,))
        ).fetchall()
        ids = [r["id"] for r in rows]
        for cid in sorted(ids):
            await lock_gap_id(conn, cid)
            await conn.execute("INSERT INTO c5_retired_ids (id) VALUES (%s) ON CONFLICT DO NOTHING", (cid,))
        if ids:
            await conn.execute("DELETE FROM gaps WHERE id = ANY(%s)", (ids,))
    return len(ids)


def _approved_ids(root: Path) -> set[str]:
    approved_dir = root / "knowledge" / "approved"
    if not approved_dir.exists():
        return set()
    return {p.stem for p in approved_dir.glob("*.md") if SAFE_ID.fullmatch(p.stem)}


def _regression_cases(root: Path) -> list[dict]:
    cases_dir = root / "eval" / "testsets" / "knowledge_regression"
    if not cases_dir.exists():
        return []
    out = []
    for path in sorted(cases_dir.glob("*.json")):
        if not SAFE_ID.fullmatch(path.stem):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("case_id") == path.stem:
            out.append(data)
    return out


def _scan_regression_artifacts(root: Path) -> tuple[dict[str, dict], dict[str, dict]]:
    """Return latest observation (`obs_*`) and review (`rev_*`) keyed by `case_id` / `observation_sha256`."""
    runs_dir = root / "eval" / "runs"
    if not runs_dir.exists():
        return {}, {}
    obs_files: list[tuple[float, Path]] = []
    rev_files: list[tuple[float, Path]] = []
    for folder in runs_dir.glob("*/answer_regression"):
        if not folder.is_dir():
            continue
        for f in folder.glob("*.json"):
            try:
                mtime = f.stat().st_mtime
                data = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(data, dict):
                continue
            if "observation_id" in data and "case_id" in data and "checks" in data:
                obs_files.append((mtime, f))
            elif "observation_sha256" in data and "verdict" in data and "case_id" in data:
                rev_files.append((mtime, f))

    latest_obs: dict[str, dict] = {}
    for _, f in sorted(obs_files, key=lambda x: x[0]):
        data = json.loads(f.read_text(encoding="utf-8"))
        sha = hashlib.sha256(
            json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        latest_obs[data["case_id"]] = {**data, "observation_sha256": sha, "path": str(f.relative_to(root))}

    reviews_by_sha: dict[str, dict] = {}
    for _, f in sorted(rev_files, key=lambda x: x[0]):
        data = json.loads(f.read_text(encoding="utf-8"))
        reviews_by_sha[data["observation_sha256"]] = {**data, "path": str(f.relative_to(root))}
    return latest_obs, reviews_by_sha


class ProposeBody(BaseModel):
    session_id: str = Field(min_length=1, max_length=120)
    turn: int | None = Field(None, ge=1)
    question: str = Field(min_length=2, max_length=1000)


class ReviewBody(BaseModel):
    category: Literal["knowledge_gap", "retrieval", "tool", "unclear", "handoff"]
    rationale: str = Field(min_length=1, max_length=1000)
    answer: str | None = Field(None, max_length=4000)
    source: str | None = Field(None, max_length=500)


class RegressionReviewBody(BaseModel):
    observation_id: str = Field(min_length=8, max_length=80)
    verdict: Literal["pass", "fail"]
    rationale: str = Field(min_length=1, max_length=1000)


def _gap_scope_where(scope: Literal["actionable", "all"], published_ids: set[str]) -> tuple[str, tuple[Any, ...]]:
    """SQL WHERE clause keeping C.5 queue aligned with BTC unanswered-question scope by default."""
    base = "(c.id IS NULL OR k.call_ref IS NOT NULL)"
    if scope == "all":
        return base, ()
    actionable = (
        f"{base} AND ("
        "g.id = ANY(%s::text[]) OR ("
        "NULLIF(BTRIM(g.question), '') IS NOT NULL AND ("
        "c.id IS NULL OR ("
        "NOT STARTS_WITH(COALESCE(k.run_id, ''), 'test-v1') "
        "AND c.question_missing_reason IS NULL "
        "AND COALESCE(c.question_status, 'unknown') <> 'answered' "
        "AND (NOT EXISTS (SELECT 1 FROM c5_occurrences o WHERE o.candidate_id = g.id AND o.source_type = 'agent_fallback') "
        "OR EXISTS (SELECT 1 FROM c5_occurrences o WHERE o.candidate_id = g.id AND o.source_type <> 'agent_fallback'))"
        "))))"
    )
    return actionable, (sorted(published_ids),)


@router.get("/summary")
async def c5_summary(request: Request, scope: Literal["actionable", "all"] = "actionable") -> dict:
    store = _store(request)
    root = _root(request)
    published_ids = _approved_ids(root)
    cases = _regression_cases(root)
    latest_obs, reviews_by_sha = _scan_regression_artifacts(root)
    where_sql, where_params = _gap_scope_where(scope, published_ids)
    calls_sql = (
        "SELECT status, COUNT(*) AS n FROM c5_calls WHERE NOT STARTS_WITH(COALESCE(run_id, ''), 'test-v1') GROUP BY status"
        if scope == "actionable"
        else "SELECT status, COUNT(*) AS n FROM c5_calls GROUP BY status"
    )

    async with store.connection() as conn:
        calls_rows = await (await conn.execute(calls_sql)).fetchall()
        gap_rows = await (
            await conn.execute(
                "SELECT g.category, g.approved, COUNT(*) AS n "
                "FROM gaps g "
                "LEFT JOIN c5_candidates c ON c.id = g.id "
                "LEFT JOIN c5_calls k ON k.call_ref = c.call_ref AND k.revision = c.revision "
                f"WHERE {where_sql} "
                "GROUP BY g.category, g.approved",
                where_params,
            )
        ).fetchall()

    calls_by_status = {r["status"]: int(r["n"]) for r in calls_rows}
    pending = 0
    reviewed = 0
    by_category: dict[str, int] = {c: 0 for c in CATEGORIES}
    for r in gap_rows:
        n = int(r["n"])
        if r["approved"]:
            reviewed += n
            cat = r["category"]
            if cat in by_category:
                by_category[cat] += n
        else:
            pending += n

    reg_passed = 0
    for c in cases:
        obs = latest_obs.get(c["case_id"])
        rev = reviews_by_sha.get(obs["observation_sha256"]) if obs else None
        if rev and rev.get("verdict") == "pass":
            reg_passed += 1

    ui_store = getattr(request.app.state, "ui_store", None)
    feedback_stats = await ui_store.feedback_summary() if ui_store is not None else {"up": 0, "down": 0, "total": 0, "down_by_reason": {}}

    return {
        "scope": scope,
        "calls": {"total": sum(calls_by_status.values()), "by_status": calls_by_status},
        "gaps": {
            "pending": pending,
            "reviewed": reviewed,
            "published": len(published_ids),
            "by_category": by_category,
        },
        "regressions": {"total": len(cases), "passed": reg_passed},
        "feedback": feedback_stats,
    }


@router.get("/candidates")
async def list_candidates(
    request: Request,
    status: Literal["all", "pending", "reviewed", "published"] = "all",
    category: str = "all",
    q: str = "",
    limit: int = Query(200, ge=1, le=500),
    scope: Literal["actionable", "all"] = "actionable",
) -> dict:
    store = _store(request)
    published_ids = _approved_ids(_root(request))
    where_sql, where_params = _gap_scope_where(scope, published_ids)

    async with store.connection() as conn:
        rows = await (
            await conn.execute(
                "SELECT g.id, g.scenario_ref, g.session_ref, g.question, g.category, g.rationale, "
                "g.reviewer, g.answer, g.source AS gap_source, g.approved, "
                "c.call_ref, c.revision, c.question_status, c.question_missing_reason, "
                "k.source AS call_source, k.scenario, k.call AS call_name, k.session, k.run_id, "
                "k.status AS call_status, k.started_at "
                "FROM gaps g "
                "LEFT JOIN c5_candidates c ON c.id = g.id "
                "LEFT JOIN c5_calls k ON k.call_ref = c.call_ref AND k.revision = c.revision "
                f"WHERE {where_sql} "
                "ORDER BY g.approved ASC, k.started_at DESC NULLS LAST, g.id DESC",
                where_params,
            )
        ).fetchall()

        ids = [r["id"] for r in rows]
        occ_by_id: dict[str, list[dict]] = {cid: [] for cid in ids}
        if ids:
            occs = await (
                await conn.execute(
                    "SELECT candidate_id, source_id, source_type, turn, question_status, answer_turn, evidence "
                    "FROM c5_occurrences WHERE candidate_id = ANY(%s) ORDER BY turn NULLS LAST, source_id",
                    (ids,),
                )
            ).fetchall()
            for o in occs:
                occ_by_id[o["candidate_id"]].append(
                    {
                        "source_id": o["source_id"],
                        "source_type": o["source_type"],
                        "turn": o["turn"],
                        "question_status": o["question_status"],
                        "answer_turn": o["answer_turn"],
                        "evidence": o["evidence"],
                    }
                )

    needle = q.strip().casefold()
    items = []
    for r in rows:
        cid = r["id"]
        is_pub = cid in published_ids
        approved = bool(r["approved"])
        if status == "pending" and approved:
            continue
        if status == "reviewed" and (not approved or is_pub):
            continue
        if status == "published" and not is_pub:
            continue
        if category != "all" and r["category"] != category:
            continue
        question_text = None if r["question_missing_reason"] else r["question"]
        if needle and needle not in f"{cid} {question_text or ''} {r['scenario'] or ''} {r['rationale'] or ''}".casefold():
            continue
        call_status = r["call_status"]
        reviewable = (not approved) and (r["call_ref"] is None or call_status == "completed")
        items.append(
            {
                "id": cid,
                "question": question_text,
                "question_status": r["question_status"] or "unknown",
                "question_missing_reason": r["question_missing_reason"],
                "category": r["category"],
                "rationale": r["rationale"],
                "reviewer": r["reviewer"],
                "answer": r["answer"],
                "source": r["gap_source"],
                "approved": approved,
                "published": is_pub,
                "reviewable": reviewable,
                "origin": "ui_proposal" if r["call_ref"] is None and cid.startswith("UIGAP") else (r["call_source"] or "manual"),
                "scenario": r["scenario"],
                "call_name": r["call_name"],
                "session": r["session"],
                "run_id": r["run_id"],
                "call_status": call_status,
                "started_at": r["started_at"].isoformat(timespec="seconds") if r.get("started_at") else None,
                "occurrences": occ_by_id.get(cid, []),
            }
        )
        if len(items) >= limit:
            break
    return {"candidates": items, "total": len(items)}


def _mask_value(val: Any) -> Any:
    if isinstance(val, str):
        return hide(val)
    if isinstance(val, list):
        return [_mask_value(x) for x in val]
    if isinstance(val, dict):
        return {k: _mask_value(v) for k, v in val.items()}
    return val


def _summarize_tool_result(result: Any) -> dict[str, str]:
    if not isinstance(result, dict):
        text = hide(str(result)) if result is not None else ""
        return {"status": "ok", "summary": text[:200]}
    if result.get("error"):
        return {"status": "error", "summary": hide(str(result["error"]))[:200]}
    if isinstance(result.get("items"), list):
        items = result["items"]
        if not items:
            return {"status": "empty", "summary": "0 kết quả"}
        labels = [
            (
                f"{x.get('name') or x.get('sku') or '?'}"
                + (f" ({x.get('sku')})" if x.get("sku") and x.get("name") else "")
            )
            if isinstance(x, dict)
            else str(x)
            for x in items[:3]
        ]
        more = f" (+{len(items) - 3})" if len(items) > 3 else ""
        return {"status": "ok", "summary": hide(f"{len(items)} kết quả: " + ", ".join(labels) + more)[:220]}
    if "final_price_vnd" in result or "list_price_vnd" in result:
        price = result.get("final_price_vnd") if result.get("final_price_vnd") is not None else result.get("list_price_vnd")
        promos = result.get("applied_promos") or []
        promo_txt = (
            " · KM: "
            + ", ".join(str(p.get("promo_code") or p.get("code") or p) if isinstance(p, dict) else str(p) for p in promos[:2])
            if promos
            else ""
        )
        return {"status": "ok", "summary": hide(f"Giá: {price:,}đ{promo_txt}" if isinstance(price, (int, float)) else str(price))}
    if result.get("ticket_id"):
        return {"status": "ok", "summary": hide(f"Ticket {result['ticket_id']}")}
    if isinstance(result.get("docs"), list):
        docs = result["docs"]
        if not docs:
            return {"status": "empty", "summary": "0 tài liệu"}
        ids = [str(d.get("chunk_id") or d.get("id") or "?") for d in docs[:4] if isinstance(d, dict)]
        return {"status": "ok", "summary": hide(f"{len(docs)} tài liệu: " + ", ".join(ids))}
    return {"status": "ok", "summary": hide(json.dumps(result, ensure_ascii=False))[:220]}


def _format_tool_calls(raw_calls: Any) -> list[dict]:
    out = []
    for tc in raw_calls or []:
        if not isinstance(tc, dict):
            continue
        parsed = _summarize_tool_result(tc.get("result"))
        out.append(
            {
                "name": str(tc.get("name") or "").replace("__", "."),
                "args": _mask_value(tc.get("args") if isinstance(tc.get("args"), dict) else {}),
                "status": parsed["status"],
                "summary": parsed["summary"],
            }
        )
    return out


def _sanitize_brief(brief: Any) -> dict | None:
    if not isinstance(brief, dict) or not brief:
        return None
    keep = ("products", "products_advised", "blockers", "open_blockers", "open_questions", "facts", "stale_warnings")
    out = {k: _mask_value(brief[k]) for k in keep if brief.get(k)}
    return out or None


def _extract_docs(retrieval: Any) -> list[dict]:
    docs = retrieval.get("docs") if isinstance(retrieval, dict) else None
    if not isinstance(docs, list):
        return []
    out = []
    for d in docs[:6]:
        if not isinstance(d, dict):
            continue
        snippet = d.get("text") or d.get("snippet")
        out.append(
            {
                "chunk_id": str(d.get("chunk_id") or d.get("id") or ""),
                "title": hide(str(d["title"])) if d.get("title") else None,
                "snippet": hide(str(snippet).strip())[:180] if snippet else None,
                "score": d.get("score"),
            }
        )
    return out


def _find_eval_context(
    root: Path,
    *,
    run_id: str | None,
    execution_id: str | None,
    call_ref: str | None,
    scenario: str | None,
    call_name: str | None,
) -> tuple[str | None, str | None, dict | None, list[dict]]:
    runs_dir = root / "eval" / "runs"
    if not runs_dir.exists() or not scenario or not call_name:
        return None, None, None, []

    chosen_dir: Path | None = None
    outcome: str | None = None
    candidates = sorted((d for d in runs_dir.iterdir() if d.is_dir() and (d / "full.jsonl").exists()), reverse=True)
    for d in candidates:
        hpath = d / "handoff.json"
        if hpath.exists():
            try:
                handoff = json.loads(hpath.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if (run_id and handoff.get("run_id") == run_id) or (execution_id and handoff.get("execution_id") == execution_id):
                chosen_dir = d
                for entry in handoff.get("calls") or []:
                    if (call_ref and entry.get("call_ref") == call_ref) or (
                        entry.get("scenario_id") == scenario and entry.get("call") == call_name
                    ):
                        outcome = entry.get("outcome")
                        break
                break
    if chosen_dir is None:
        return None, None, None, []

    turns: list[dict] = []
    brief: dict | None = None
    for line in (chosen_dir / "full.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("scenario_id") != scenario or r.get("call") != call_name:
            continue
        if brief is None and r.get("_brief"):
            brief = _sanitize_brief(r.get("_brief"))
        turns.append(
            {
                "turn": int(r.get("turn") or 0),
                "customer_text": hide(str(r.get("customer_text") or r.get("_customer_text_norm") or "")),
                "agent_text": hide(str(r.get("agent_text") or "")),
                "intent": r.get("_intent"),
                "route": r.get("_route"),
                "fallback": r.get("_fallback"),
                "pre_tool_sentence": hide(str(r["_pre_tool_sentence"])) if r.get("_pre_tool_sentence") else None,
                "tool_calls": _format_tool_calls(r.get("tool_calls")),
                "retrieved_docs": [],
                "guard": [],
                "feedback": None,
            }
        )
    turns.sort(key=lambda t: t["turn"])
    return chosen_dir.name, outcome, brief, turns


@router.get("/candidates/{case_id}/context")
async def candidate_context(case_id: str, request: Request) -> dict:
    if not SAFE_ID.fullmatch(case_id):
        raise HTTPException(400, {"code": "invalid_value", "message": "case_id không hợp lệ"})
    store = _store(request)
    async with store.connection() as conn:
        row = await (
            await conn.execute(
                "SELECT g.id, g.session_ref, g.question, "
                "c.call_ref, c.revision, c.question_status, c.question_missing_reason, "
                "k.source AS call_source, k.execution_id, k.scenario, k.call AS call_name, "
                "k.session, k.run_id, k.status AS call_status "
                "FROM gaps g "
                "LEFT JOIN c5_candidates c ON c.id = g.id "
                "LEFT JOIN c5_calls k ON k.call_ref = c.call_ref AND k.revision = c.revision "
                "WHERE g.id = %s",
                (case_id,),
            )
        ).fetchone()
        if row is None:
            raise HTTPException(404, {"code": "not_found", "message": "Không tìm thấy candidate"})
        occs = await (
            await conn.execute(
                "SELECT turn FROM c5_occurrences WHERE candidate_id = %s AND turn IS NOT NULL ORDER BY turn",
                (case_id,),
            )
        ).fetchall()

    highlight_turns = sorted({int(o["turn"]) for o in occs if o["turn"] is not None})
    if row["call_status"] == "restricted":
        return {
            "case_id": case_id,
            "available": False,
            "reason": "restricted",
            "source_kind": "restricted",
            "run_dir": None,
            "session_id": None,
            "outcome": None,
            "brief": None,
            "highlight_turns": highlight_turns,
            "turns": [],
        }

    calls = getattr(request.app.state, "calls", None) or {}
    ui_session: str | None = None
    ui_info: dict | None = None
    if row["call_source"] == "ui" and row["session"]:
        ui_session = row["session"]
        ui_info = calls.get(ui_session)
    elif row["call_ref"] is None:
        for sid, info in calls.items():
            if hashlib.sha256(f"ui_session:{sid}".encode()).hexdigest() == row["session_ref"]:
                ui_session = sid
                ui_info = info
                break

    if ui_info is not None and ui_session is not None:
        ui_store = getattr(request.app.state, "ui_store", None)
        fb = await ui_store.session_feedback(ui_session) if ui_store is not None else {}
        if not highlight_turns and fb:
            highlight_turns = sorted(
                int(t_no)
                for t_no, item in fb.items()
                if isinstance(item, dict) and item.get("proposed_case_id") == case_id
            )
        turns = [
            {
                "turn": int(t.get("turn") or 0),
                "customer_text": hide(str(t.get("customer_text") or "")),
                "agent_text": hide(str(t.get("agent_text") or "")),
                "intent": None,
                "route": t.get("route"),
                "fallback": t.get("fallback"),
                "pre_tool_sentence": hide(str(t["pre_tool_sentence"])) if t.get("pre_tool_sentence") else None,
                "tool_calls": _format_tool_calls(t.get("tool_calls")),
                "retrieved_docs": _extract_docs(t.get("retrieval")),
                "guard": t.get("guard") or [],
                "feedback": fb.get(t.get("turn")),
            }
            for t in (ui_info.get("turns") or [])
        ]
        turns.sort(key=lambda t: t["turn"])
        return {
            "case_id": case_id,
            "available": bool(turns),
            "reason": None if turns else "empty",
            "source_kind": "ui",
            "run_dir": None,
            "session_id": ui_session,
            "outcome": (ui_info.get("result") or {}).get("outcome"),
            "brief": _sanitize_brief(ui_info.get("brief")),
            "highlight_turns": highlight_turns,
            "turns": turns,
        }

    run_dir, outcome, brief, turns = _find_eval_context(
        _root(request),
        run_id=row["run_id"],
        execution_id=row["execution_id"],
        call_ref=row["call_ref"],
        scenario=row["scenario"],
        call_name=row["call_name"],
    )
    if turns:
        return {
            "case_id": case_id,
            "available": True,
            "reason": None,
            "source_kind": "eval",
            "run_dir": run_dir,
            "session_id": None,
            "outcome": outcome,
            "brief": brief,
            "highlight_turns": highlight_turns,
            "turns": turns,
        }

    return {
        "case_id": case_id,
        "available": False,
        "reason": "not_found",
        "source_kind": "manual" if row["call_ref"] is None else "eval",
        "run_dir": None,
        "session_id": ui_session,
        "outcome": None,
        "brief": None,
        "highlight_turns": highlight_turns,
        "turns": [],
    }


@router.post("/propose")
async def propose_gap(body: ProposeBody, request: Request) -> dict:
    store = _store(request)
    return await propose_ui_gap(store, session_id=body.session_id, question=body.question, turn=body.turn)


@router.post("/candidates/{case_id}/review", dependencies=[Depends(supervisor_or_open)])
async def review_candidate(
    case_id: str,
    body: ReviewBody,
    request: Request,
    user=Depends(optional_user),
) -> dict:
    if not SAFE_ID.fullmatch(case_id):
        raise HTTPException(400, {"code": "invalid_value", "message": "case_id không hợp lệ"})
    store = _store(request)
    reviewer = getattr(user, "display_name", None) or "supervisor"
    try:
        await review(
            store,
            case_id,
            body.category,
            body.rationale,
            reviewer,
            body.answer,
            body.source,
        )
    except ValueError as exc:
        msg = str(exc)
        status_code = 404 if "missing" in msg.lower() else 409 if ("already" in msg.lower() or "completed" in msg.lower()) else 400
        code = "not_found" if status_code == 404 else "conflict" if status_code == 409 else "invalid_value"
        raise HTTPException(status_code, {"code": code, "message": msg}) from exc
    return {"id": case_id, "category": body.category, "reviewer": reviewer, "approved": True}


def _hot_reindex_qdrant(retriever: Any) -> dict | None:
    """Re-embed & upsert Qdrant using the already-loaded BGE-M3 + Qdrant client on `app.state.retriever`."""
    impl = getattr(retriever, "_impl", None)
    if impl is None or not hasattr(impl, "bge_model") or not hasattr(impl, "client"):
        return None
    from core.rag_sparse_colbert.impl.indexer import reindex_chunks

    lock = getattr(retriever, "_lock", None)
    if lock is not None:
        with lock:
            res = reindex_chunks(bge_model=impl.bge_model, client=impl.client, write_report=False)
            if hasattr(impl, "bm25_encoder"):
                impl.bm25_encoder = res["bm25_encoder"]
            return {"collection": res["collection"], "points": res["points"]}
    res = reindex_chunks(bge_model=impl.bge_model, client=impl.client, write_report=False)
    if hasattr(impl, "bm25_encoder"):
        impl.bm25_encoder = res["bm25_encoder"]
    return {"collection": res["collection"], "points": res["points"]}


@router.post("/candidates/{case_id}/publish", dependencies=[Depends(supervisor_or_open)])
async def publish_candidate(case_id: str, request: Request) -> dict:
    if not SAFE_ID.fullmatch(case_id):
        raise HTTPException(400, {"code": "invalid_value", "message": "case_id không hợp lệ"})
    store = _store(request)
    root = _root(request)
    try:
        doc_path, case_path = await publish(store, case_id, root)
    except FileExistsError as exc:
        raise HTTPException(409, {"code": "already_published", "message": "Candidate này đã được publish trước đó."}) from exc
    except ValueError as exc:
        msg = str(exc)
        status_code = 404 if "missing" in msg.lower() else 409 if "completed" in msg.lower() else 400
        raise HTTPException(status_code, {"code": "invalid_value", "message": msg}) from exc

    ingest_stats = None
    indexed = False
    points = None
    if root == REPO_ROOT:
        ingest_stats = ingest_chunks(write_report=False)
        load_chunks.cache_clear()
        kb = getattr(request.app.state, "kb", None)
        if kb is not None:
            await kb.seed()
            request.app.state.kb_meta = await kb.list_meta()
        retriever = getattr(request.app.state, "retriever", None)
        if retriever is not None and getattr(retriever, "_impl", None) is not None:
            info = await asyncio.to_thread(_hot_reindex_qdrant, retriever)
            if info is not None:
                indexed = True
                points = info["points"]

    return {
        "case_id": case_id,
        "chunk_id": f"TEAMGAP-{case_id}",
        "doc_path": str(doc_path.relative_to(root)),
        "case_path": str(case_path.relative_to(root)),
        "chunks": ingest_stats["chunks"] if ingest_stats else None,
        "indexed": indexed,
        "points": points,
    }


@router.get("/regressions")
async def list_regressions(request: Request) -> dict:
    store = _store(request)
    root = _root(request)
    cases = _regression_cases(root)
    latest_obs, reviews_by_sha = _scan_regression_artifacts(root)
    ids = [c["case_id"] for c in cases]
    gaps_by_id: dict[str, dict] = {}
    if ids:
        async with store.connection() as conn:
            rows = await (
                await conn.execute(
                    "SELECT id, category, rationale, reviewer, answer, source, approved FROM gaps WHERE id = ANY(%s)",
                    (ids,),
                )
            ).fetchall()
        gaps_by_id = {r["id"]: r for r in rows}

    items = []
    for c in cases:
        cid = c["case_id"]
        doc_path = root / "knowledge" / "approved" / f"{cid}.md"
        doc_source = None
        doc_answer = None
        if doc_path.exists():
            chunks, _, _ = parse_markdown(doc_path)
            if chunks:
                doc_source = chunks[0]["source_note"]
                doc_answer = chunks[0]["text"]
        obs = latest_obs.get(cid)
        rev = reviews_by_sha.get(obs["observation_sha256"]) if obs else None
        gap = gaps_by_id.get(cid) or {}
        items.append(
            {
                "case_id": cid,
                "expected_chunk_id": c["expected_chunk_id"],
                "question": c["question"],
                "doc_exists": doc_path.exists(),
                "source": gap.get("source") or doc_source,
                "answer": gap.get("answer") or doc_answer,
                "reviewer": gap.get("reviewer"),
                "observation": obs,
                "review": rev,
            }
        )
    return {"cases": items}


@router.post("/regressions/check")
async def check_regressions_api(request: Request) -> dict:
    _store(request)
    retriever = getattr(request.app.state, "retriever", None)
    if retriever is None:
        raise HTTPException(503, {"code": "rag_off", "message": "RAG đang tắt hoặc chưa sẵn sàng."})
    cases = _regression_cases(_root(request))
    if not cases:
        raise HTTPException(404, {"code": "no_cases", "message": "Chưa có regression case nào được publish."})
    results = []
    all_passed = True
    for case in cases:
        docs = await retriever.search(case["question"])
        ids = [d.get("chunk_id", "") for d in docs]
        expected = case["expected_chunk_id"]
        rank = (ids.index(expected) + 1) if expected in ids else None
        passed = rank is not None
        all_passed &= passed
        results.append(
            {
                "case_id": case["case_id"],
                "expected_chunk_id": expected,
                "passed": passed,
                "rank": rank,
                "retrieved_chunk_ids": ids,
            }
        )
    return {"passed": all_passed, "cases": results}


async def _gateway_regression_turn(request: Request, question: str) -> dict:
    """Run 1 fresh `CallAgent` turn reusing Gateway's warm retriever and runtime LLM."""
    from langgraph.checkpoint.memory import InMemorySaver

    from app import CallAgent
    from core.identity.decide import LLMDecider
    from core.loop.judge import Judge
    from core.loop.llm import build_model
    from core.memory.connect import MemoryDB

    retriever = getattr(request.app.state, "retriever", None)
    if retriever is None:
        raise HTTPException(503, {"code": "rag_off", "message": "RAG đang tắt hoặc chưa sẵn sàng."})
    runtime = getattr(request.app.state, "runtime", None)
    if runtime is not None:
        r = runtime.roles
        model = build_model(r["agent"].provider, r["agent"].model)
        decider_role = r["decider"]
        decider = LLMDecider(factory=lambda: build_model(decider_role.provider, decider_role.model))
        observer = build_model(r["observer"].provider, r["observer"].model)
        extractor = build_model(r["extractor"].provider, r["extractor"].model)
        label = runtime.model_label()
    else:
        model = build_model()
        decider = LLMDecider()
        observer = build_model()
        extractor = build_model()
        label = "env"

    agent = CallAgent(
        MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None),
        model=model,
        decider=decider,
        observer=observer,
        extractor=extractor,
        judge=Judge(mode="off"),
        memory_enabled=False,
        retriever=retriever,
    )
    session = "c5reg-" + hashlib.sha256(f"{question}:{datetime.now().isoformat()}".encode()).hexdigest()[:16]
    on = date.today().isoformat()
    try:
        await agent.start_call(session, {}, on)
        answer = "".join([chunk async for chunk in agent.respond_stream(session, question)])
        await agent.end_call(session)
        state = (await agent.graph.aget_state(agent._config(session))).values
        messages = state.get("messages") or []
        last = messages[-1] if messages else None
        return {
            "answer": answer,
            "docs": state.get("docs") or [],
            "fallback": (getattr(last, "response_metadata", {}) or {}).get("fallback"),
            "model": label,
            "call_date": on,
        }
    finally:
        agent.close()


@router.post("/regressions/{case_id}/run", dependencies=[Depends(supervisor_or_open)])
async def run_regression_api(case_id: str, request: Request) -> dict:
    if not SAFE_ID.fullmatch(case_id):
        raise HTTPException(400, {"code": "invalid_value", "message": "case_id không hợp lệ"})
    store = _store(request)
    root = _root(request)
    custom_turn = getattr(request.app.state, "regression_turn", None)
    turn_fn = custom_turn if custom_turn is not None else (lambda q: _gateway_regression_turn(request, q))
    try:
        result = await run_case(store, root, case_id, turn=turn_fn)
        out_dir = root / "eval" / "runs" / "ui-c5" / "answer_regression"
        out_dir.mkdir(parents=True, exist_ok=True)
        obs_path = out_dir / f"obs_{case_id[:12]}_{result['observation_id'][:8]}.json"
        await record_observation(store, root, result, obs_path)
    except HTTPException:
        raise
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(400, {"code": "invalid_value", "message": str(exc)}) from exc

    sha = hashlib.sha256(
        json.dumps(result, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {**result, "observation_sha256": sha, "path": str(obs_path.relative_to(root))}


@router.post("/regressions/{case_id}/review", dependencies=[Depends(supervisor_or_open)])
async def review_regression_api(
    case_id: str,
    body: RegressionReviewBody,
    request: Request,
    user=Depends(optional_user),
) -> dict:
    if not SAFE_ID.fullmatch(case_id):
        raise HTTPException(400, {"code": "invalid_value", "message": "case_id không hợp lệ"})
    store = _store(request)
    root = _root(request)
    reviewer = getattr(user, "display_name", None) or "supervisor"

    obs_data = None
    for folder in (root / "eval" / "runs").glob("*/answer_regression"):
        for f in folder.glob("*.json"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(data, dict) and data.get("observation_id") == body.observation_id and data.get("case_id") == case_id:
                obs_data = data
                break
        if obs_data is not None:
            break
    if obs_data is None:
        raise HTTPException(404, {"code": "not_found", "message": "Không tìm thấy observation tương ứng."})

    try:
        async with store.connection() as conn, conn.transaction():
            await mutation_lock(conn, store.schema)
            decision = await adjudicate(conn, root, obs_data, reviewer, body.rationale, body.verdict)
            out_dir = root / "eval" / "runs" / "ui-c5" / "answer_regression"
            out_dir.mkdir(parents=True, exist_ok=True)
            rev_path = out_dir / f"rev_{case_id[:12]}_{decision['observation_sha256'][:8]}.json"
            if rev_path.exists():
                raise ValueError("Observation already reviewed")
            write_new(rev_path, decision)
    except ValueError as exc:
        msg = str(exc)
        status_code = 409 if "already" in msg.lower() else 400
        raise HTTPException(status_code, {"code": "invalid_value", "message": msg}) from exc
    return {**decision, "path": str(rev_path.relative_to(root))}


def _extract_metrics(section: dict | None) -> dict:
    if not isinstance(section, dict):
        return {}
    rqr = section.get("repeat_question_rate") or {}
    ccr = section.get("context_carryover_rate") or {}
    tsr = section.get("task_success_rate") or {}
    hard = tsr.get("hard_cases") or {}
    hr = section.get("hallucination_rate") or {}
    hr_pp = hr.get("price_promo_only") or {}
    gv = section.get("guardrail_violations") or {}
    lat = section.get("latency") or {}
    return {
        "tsr": tsr.get("value"),
        "tsr_passed": tsr.get("passed"),
        "tsr_total": tsr.get("total"),
        "tsr_hard": hard.get("value"),
        "rqr": rqr.get("value"),
        "rqr_redundant": rqr.get("redundant"),
        "rqr_total": rqr.get("total_questions"),
        "ccr": ccr.get("value"),
        "hr_price_promo": hr_pp.get("value"),
        "hr_price_promo_wrong": hr_pp.get("wrong"),
        "hr_price_promo_total": hr_pp.get("total"),
        "hr_all": hr.get("value"),
        "guardrail": gv.get("total"),
        "avg_turns": section.get("avg_turns_per_call"),
        "calls_to_close": (section.get("calls_to_close") or {}).get("value"),
        "ttft_p50_ms": (lat.get("ttft") or {}).get("p50_ms"),
        "ttft_p95_ms": (lat.get("ttft") or {}).get("p95_ms"),
        "total_p50_ms": (lat.get("total") or {}).get("p50_ms"),
        "total_p95_ms": (lat.get("total") or {}).get("p95_ms"),
        "brief_p95_ms": (lat.get("call_brief") or {}).get("p95_ms"),
        "n_turns": lat.get("n_turns"),
    }


@router.get("/rounds")
async def list_rounds(request: Request) -> dict:
    """Summarize stored evaluation rounds (`eval/runs/*/report.json` + `feedback.json`) and UI votes."""
    _store(request)
    root = _root(request)
    runs_dir = root / "eval" / "runs"
    rounds = []
    if runs_dir.exists():
        for report_file in sorted(runs_dir.glob("*/report.json"), reverse=True):
            run_dir = report_file.parent
            try:
                rep = json.loads(report_file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(rep, dict) or not isinstance(rep.get("system"), dict):
                continue
            fb_file = run_dir / "feedback.json"
            fb = None
            if fb_file.exists():
                try:
                    fb_raw = json.loads(fb_file.read_text(encoding="utf-8"))
                    cov = fb_raw.get("coverage") or {}
                    fb = {
                        "comparison_eligible": fb_raw.get("comparison_eligible"),
                        "scored_scenarios": cov.get("scored_scenarios"),
                        "trace_scenarios": cov.get("trace_scenarios"),
                        "restricted_scenarios_excluded": cov.get("restricted_scenarios_excluded"),
                        "outcomes_available": cov.get("outcomes_available"),
                        "outcomes_missing": cov.get("outcomes_missing"),
                    }
                except (OSError, ValueError):
                    fb = None
            rounds.append(
                {
                    "id": run_dir.name,
                    "n_scenarios": rep.get("n_scenarios"),
                    "system": _extract_metrics(rep.get("system")),
                    "baseline": _extract_metrics(rep.get("baseline")) if isinstance(rep.get("baseline"), dict) else None,
                    "feedback": fb,
                }
            )
    ui_store = getattr(request.app.state, "ui_store", None)
    ui_feedback = await ui_store.feedback_summary() if ui_store is not None else {"up": 0, "down": 0, "total": 0, "down_by_reason": {}}
    return {"rounds": rounds, "ui_feedback": ui_feedback}
