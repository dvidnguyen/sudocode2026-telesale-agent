"""`/c5/*` and Web UI Knowledge Gap Loop integration (`core/backoffice/improve/*`).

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
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from config.env import optional_env
from core.backoffice.improve import C5Pipeline, CallIdentity
from core.backoffice.improve.answer_regression import adjudicate, record_observation, run_case, write_new
from core.backoffice.improve.gap_groups import REMOVED, group_queue, same_turn_reports
from core.backoffice.improve.gap_judge import VERDICTS, catalog_refs, review_call, shop_knowledge
from core.backoffice.improve.raise_rules import (NEXT_STEPS, edit_rules, explain, load_rules, miss_cause, recorded_topic,
                                                 validate_topic, write_rules)
from core.backoffice.improve.knowledge_conflict import check_conflicts, conflict_message
from core.backoffice.improve.reflection import HR_PRICE_MAX, LIMITS, MIN_LOST, gate, metrics_of
from core.backoffice.improve.knowledge_gap import AI_REVIEWER, CATEGORIES, OFFICIAL_MARK, REOPEN_SQL, _text, lock_case, publish, review
from core.backoffice.improve.store import Store, lock_gap_id, mutation_lock
from core.knowledge.chunk_meta.chunks import load_chunks
from core.agent.pii import hide
from core.knowledge.sparse_colbert.impl.ingest import ingest_chunks, parse_markdown
from core.backoffice.improve.triage import (CODE_RULES, RULE_CODES, needs_official_fact, publish_blocker, queue_exclusions,
                                            suggest_gap)
from gateway.deps import auth_required, c5_review_login, c5_reviewer, optional_user, supervisor_or_open
from gateway.trace_helpers import find_eval_context, format_ui_turns, sanitize_brief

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
    topic: str | None = None,
) -> dict:
    """Insert a manual Web UI / Trace knowledge-gap candidate into `c5.gaps` with PII masked."""
    if topic is not None and validate_topic(topic, load_rules()) is None:
        raise HTTPException(422, {"code": "invalid_topic", "message": "Chủ đề C.5 không hợp lệ."})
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
        existing = await (await conn.execute("SELECT id, question, approved, topic FROM gaps WHERE id=%s", (case_id,))).fetchone()
        if existing is not None:
            selected = existing["topic"]
            if selected is None and topic is not None and not existing["approved"]:
                await conn.execute("UPDATE gaps SET topic=%s WHERE id=%s", (topic, case_id))
                selected = topic
            return {"case_id": case_id, "created": False, "question": existing["question"],
                    "approved": bool(existing["approved"]), "topic": selected}
        await conn.execute(
            "INSERT INTO gaps (id, scenario_ref, session_ref, question, topic) VALUES (%s, %s, %s, %s, %s)",
            (case_id, scenario_ref, session_ref, validated, topic),
        )
    return {"case_id": case_id, "created": True, "question": validated, "approved": False, "topic": topic}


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
    topic: str | None = Field(None, max_length=32)


class ReviewBody(BaseModel):
    category: Literal["knowledge_gap", "retrieval", "tool", "unclear", "handoff"]
    rationale: str = Field(min_length=1, max_length=1000)
    answer: str | None = Field(None, max_length=4000)
    source: str | None = Field(None, max_length=500)
    official_fact: bool = False  # health questions: "this is the maker's published fact, not advice"
    conflicts_ack: bool = False  # the reviewer saw the duplicate / conflict warning and adds it anyway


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


def _published_at(root: Path, published_ids: set[str]) -> dict[str, datetime]:
    """When each added document was last written."""
    folder = root / "knowledge" / "approved"
    return {i: datetime.fromtimestamp((folder / f"{i}.md").stat().st_mtime, tz=timezone.utc) for i in published_ids}


def _call_outcomes(app: Any, rows: list[dict]) -> dict[str, str]:
    """How the UI call behind each question ended, by candidate id. A question raised with 👎 is not linked to its
    call row, only to a hash of the session, so the calls known here are matched by that hash."""
    calls = getattr(app.state, "calls", None) or {}
    by_ref = {hashlib.sha256(f"ui_session:{sid}".encode()).hexdigest(): sid for sid in calls}
    found = {}
    for r in rows:
        session = r.get("session") or by_ref.get(r.get("session_ref"))
        outcome = ((calls.get(session) or {}).get("result") or {}).get("outcome")
        if outcome:
            found[r["id"]] = outcome
    return found


async def _thumbs_reports(app: Any) -> dict[str, dict]:
    """Questions raised with 👎, each with what the customer said on that turn."""
    ui_store = getattr(app.state, "ui_store", None)
    if ui_store is None:
        return {}
    calls = getattr(app.state, "calls", None) or {}
    reports = await ui_store.gap_reports()
    for report in reports.values():
        turns = (calls.get(report["session"]) or {}).get("turns") or []
        said = next((t.get("customer_text") for t in turns if t.get("turn") == report["turn"]), None)
        report["said"] = hide(str(said)) if said else None
    return reports


async def _queue_state(request: Request, conn: Any, published_ids: set[str]) -> tuple[dict[str, dict], dict[str, dict]]:
    """(excluded, groups). `excluded`: actionable candidates left out of the queue, by the rules (`queue_exclusions`),
    by a stored AI verdict or because they repeat another one; published ones always stay. `groups`: what each
    queued question stands for (`group_queue`)."""
    where_sql, where_params = _gap_scope_where("actionable", published_ids)
    rows = await (
        await conn.execute(
            "SELECT g.id, g.question, g.approved, g.category, g.rationale, g.session_ref, c.call_ref, k.started_at, "
            "k.session "
            "FROM gaps g "
            "LEFT JOIN c5_candidates c ON c.id = g.id "
            "LEFT JOIN c5_calls k ON k.call_ref = c.call_ref AND k.revision = c.revision "
            f"WHERE {where_sql}",
            where_params,
        )
    ).fetchall()
    occurrences: dict[str, list[dict]] = {r["id"]: [] for r in rows}
    if occurrences:
        found = await (
            await conn.execute(
                "SELECT candidate_id, source_type, turn, evidence FROM c5_occurrences WHERE candidate_id = ANY(%s)",
                (list(occurrences),),
            )
        ).fetchall()
        for o in found:
            occurrences[o["candidate_id"]].append(o)
    items = [{**r, "approved": bool(r["approved"]) or r["id"] in published_ids, "occurrences": occurrences[r["id"]]}
             for r in rows]
    excluded = queue_exclusions(items)
    verdicts = await _gap_verdicts(request.app)
    for item in items:
        v = verdicts.get(item["id"])
        if v and v["verdict"] != "knowledge_gap" and not item["approved"] and item["id"] not in excluded:
            excluded[item["id"]] = {"code": f"ai_{v['verdict']}", "reason": _judgement_text(v)}
    outcomes = _call_outcomes(request.app, rows)
    prepared = [{**item, "call": item["call_ref"], "outcome": outcomes.get(item["id"]),
                 "verdict": verdicts.get(item["id"]), "excluded": (excluded.get(item["id"]) or {}).get("code"),
                 "health": needs_official_fact(item["question"], (verdicts.get(item["id"]) or {}).get("tags")),
                 "turns": {o["turn"] for o in item["occurrences"] if o["turn"] is not None}}
                for item in items]
    reported = same_turn_reports(prepared, await _thumbs_reports(request.app))
    grouped = group_queue(prepared, _published_at(_root(request), published_ids), reported)
    for cid in grouped["show"]:
        excluded.pop(cid, None)
    for cid, (code, reason) in grouped["hide"].items():
        excluded[cid] = {"code": code, "reason": reason}
    return excluded, grouped["groups"]


async def _queue_exclusions(request: Request, conn: Any, published_ids: set[str]) -> dict[str, dict]:
    return (await _queue_state(request, conn, published_ids))[0]


def _judgement_text(v: dict) -> str:
    source = f" (nguồn: {v['source_ref']})" if v.get("source_ref") else ""
    return f"AI: {VERDICTS.get(v['verdict'], v['verdict'])}{source}. {v['reason']}".strip()


async def _gap_verdicts(app: Any) -> dict[str, dict]:
    ui_store = getattr(app.state, "ui_store", None)
    return await ui_store.gap_verdicts() if ui_store is not None else {}


def gap_judge_enabled() -> bool:
    return optional_env("C5_GAP_JUDGE", "true").lower() == "true"


def _judge_model(app: Any) -> tuple[Any, str]:
    """The running agent's `extractor` model (it already reads whole calls); tests set `app.state.gap_judge_model`."""
    model = getattr(app.state, "gap_judge_model", None) or getattr(getattr(app.state, "agent", None), "_extractor", None)
    if model is None:
        from core.llm.factory import build_model

        model = build_model()
    return model, str(getattr(model, "model_name", None) or type(model).__name__)


async def _earlier_questions(app: Any, session_id: str, limit: int = 150) -> list[dict]:
    """Questions of other calls a new one may repeat: answered by a document, decided by a person, or still open."""
    published_ids = _approved_ids(getattr(app.state, "c5_root", None) or REPO_ROOT)
    verdicts = await _gap_verdicts(app)
    async with app.state.c5_store.connection() as conn:
        rows = await (
            await conn.execute(
                "SELECT g.id, g.question, g.approved, g.rationale FROM gaps g "
                "LEFT JOIN c5_candidates c ON c.id = g.id "
                "LEFT JOIN c5_calls k ON k.call_ref = c.call_ref AND k.revision = c.revision "
                "WHERE (c.id IS NULL OR k.call_ref IS NOT NULL) AND BTRIM(g.question) <> '' "
                "AND k.session IS DISTINCT FROM %s ORDER BY k.started_at DESC NULLS LAST, g.id",
                (session_id,),
            )
        ).fetchall()
    answered, others = [], []
    for r in rows:
        verdict = (verdicts.get(r["id"]) or {}).get("verdict")
        if r["id"] in published_ids:
            answered.append(r)  # listed first: they must not fall off the end
        elif r["approved"]:
            if not str(r["rationale"] or "").startswith(REMOVED):
                others.append(r)
        elif verdict in (None, "knowledge_gap", "in_data"):
            others.append(r)
    return [{"id": r["id"], "question": r["question"]} for r in (answered + others)[:limit]]


async def judge_session(app: Any, session_id: str, candidate_ids: list[str]) -> tuple[int, int]:
    """One model call for a UI call: judge these candidates, and record gaps nothing had picked up. Returns
    (verdicts stored, questions added)."""
    ui_store, store = getattr(app.state, "ui_store", None), getattr(app.state, "c5_store", None)
    info = (getattr(app.state, "calls", None) or {}).get(session_id)
    if ui_store is None or store is None or not info:
        return 0, 0
    async with store.connection() as conn:
        recorded = await (
            await conn.execute(
                "SELECT g.id, g.question FROM gaps g JOIN c5_candidates c ON c.id = g.id "
                "JOIN c5_calls k ON k.call_ref = c.call_ref AND k.revision = c.revision WHERE k.session = %s",
                (session_id,),
            )
        ).fetchall()
        rows = await (
            await conn.execute("SELECT id, question FROM gaps WHERE id = ANY(%s) AND approved=0", (candidate_ids,))
        ).fetchall()
    model, label = _judge_model(app)
    # Everything already recorded for the call goes in, so the scan does not list it again; only `rows` are judged.
    asked = {r["id"]: dict(r) for r in recorded} | {r["id"]: dict(r) for r in rows}
    verdicts, found = await review_call(model, format_ui_turns(info), list(asked.values()), shop_knowledge(),
                                        earlier=await _earlier_questions(app, session_id))
    wanted = {r["id"] for r in rows}
    verdicts = {k: v for k, v in verdicts.items() if k in wanted}
    pipeline = getattr(app.state, "c5", None)
    added: dict[int, str] = {}
    if found and pipeline is not None:
        added = await pipeline.add_found(ui_call_identity(session_id, info.get("model")), found)
    verdicts |= {case_id: found[index] for index, case_id in added.items()}
    if verdicts:
        await ui_store.save_gap_verdicts(session_id, verdicts, label)
    return len(verdicts) - len(added), len(added)


async def judge_after_call(request: Request, session_id: str, candidate_ids: list[str]) -> None:
    """Background step at the end of a UI call: one model call that judges what was recorded and scans for the rest."""
    try:
        store = request.app.state.c5_store
        async with store.connection() as conn:
            excluded = await _queue_exclusions(request, conn, _approved_ids(_root(request)))
        await judge_session(request.app, session_id, [i for i in candidate_ids if i not in excluded])
    except Exception as exc:
        log.warning("C5 gap judge failed: %s", type(exc).__name__)


_RuleID = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
_RuleTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)]
_RuleExample = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
_RuleGuidance = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class RuleCaseEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: _RuleID
    title: _RuleTitle
    example: _RuleExample
    guidance: _RuleGuidance


class RuleTopicEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: _RuleID
    label: _RuleTitle
    guidance: _RuleGuidance
    raise_guidance: _RuleGuidance | None = None
    skip_guidance: _RuleGuidance | None = None
    example: _RuleExample | None = None


class RulesEditBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base_version: int = Field(ge=1)
    cases: list[RuleCaseEdit] = Field(default_factory=list, max_length=40)
    topics: list[RuleTopicEdit] = Field(default_factory=list, max_length=16)
    topic_guidance: list[_RuleGuidance] | None = Field(None, min_length=1, max_length=12)


class RulesTrialBody(BaseModel):
    question: _RuleExample
    answer: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""
    draft: RulesEditBody | None = None


def _rules_view(rules: dict, *, can_edit: bool) -> dict:
    return {**rules, "enabled": gap_judge_enabled(), "can_edit": can_edit, "code_rules": CODE_RULES,
            "actions": [{"id": k, "title": label, "next_step": step} for k, (label, step) in NEXT_STEPS.items()]}


def _edited_rules(body: RulesEditBody, current: dict) -> dict:
    if body.base_version != current["version"]:
        raise HTTPException(409, {"code": "stale_rules", "message": "Bộ luật đã được cập nhật. Hãy tải lại phiên bản mới."})
    try:
        return edit_rules(current, body.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(422, {"code": "invalid_rules", "message": str(exc)}) from exc


@router.get("/rules")
async def raise_rules(request: Request, user=Depends(optional_user)) -> dict:
    """The rules the gap judge is given, and who can edit them."""
    can_edit = (not auth_required() or getattr(user, "role", None) == "supervisor")
    return _rules_view(load_rules(), can_edit=can_edit and getattr(request.app.state, "c5_store", None) is not None)


@router.put("/rules", dependencies=[Depends(supervisor_or_open)])
async def save_raise_rules(body: RulesEditBody, request: Request) -> dict:
    store = _store(request)
    async with store.connection() as conn, conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", ("c5-raise-rules",))
        current = load_rules()
        updated = _edited_rules(body, current)
        if updated != current:
            try:
                write_rules(updated)
            except OSError as exc:
                log.warning("C5 rules save failed: %s", type(exc).__name__)
                raise HTTPException(503, {"code": "rules_unwritable", "message": "Gateway chưa ghi được tệp bộ luật C.5."}) from exc
    return _rules_view(updated, can_edit=True)


@router.post("/rules/trial", dependencies=[Depends(supervisor_or_open)])
async def trial_raise_rules(body: RulesTrialBody, request: Request) -> dict:
    _store(request)
    rules = load_rules()
    if body.draft is not None:
        rules = _edited_rules(body.draft, rules)
    question, answer = hide(body.question), hide(body.answer)
    empty_result = {"rule_id": None, "rule_title": None, "topic": None, "missing": None, "source_ref": None}
    excluded = queue_exclusions([{"id": "sample", "question": question, "occurrences": [{"source_type": "trial"}]}])
    if "sample" in excluded:
        exclusion = excluded["sample"]
        code_id = {"noise": "CODE-NOISE", "not_understood": "CODE-HEARD", "internal": "CODE-INTERNAL"}.get(exclusion["code"])
        code_rule = next((rule for rule in CODE_RULES if rule["id"] == code_id), None)
        return {**empty_result, "raise": False, "reason": exclusion["reason"], "rules_version": rules["version"],
                "rule_id": code_id, "rule_title": code_rule["title"] if code_rule else None}

    turn = {"turn": 1, "customer_text": question, "agent_text": answer}
    model, _ = _judge_model(request.app)
    try:
        verdicts, _ = await asyncio.wait_for(
            review_call(model, [turn], [{"id": "sample", "question": question}], shop_knowledge(), rules=rules),
            timeout=30,
        )
        verdict = verdicts["sample"]
    except Exception as exc:
        log.warning("C5 trial failed: %s", type(exc).__name__)
        if getattr(exc, "status_code", None) in (401, 403):
            raise HTTPException(502, {
                "code": "rules_model_auth",
                "message": "Model xét C.5 chưa xác thực được. Kiểm tra cấu hình nhà cung cấp trong trang Models.",
            }) from exc
        raise HTTPException(502, {"code": "rules_trial_failed", "message": "Chưa nhận được kết quả xét mẫu. Hãy thử lại."}) from exc
    rule = next((case for case in rules["cases"] if case["id"] == verdict["rule"]), None)
    return {"raise": verdict["verdict"] == "knowledge_gap", "reason": _judgement_text(verdict),
            "rules_version": verdict["rules_version"], "rule_id": verdict["rule"],
            "rule_title": rule["title"] if rule else None, "topic": verdict["topic"],
            "missing": verdict["missing"], "source_ref": verdict["source_ref"]}


@router.post("/calls/{session_id}/scan", dependencies=[Depends(supervisor_or_open)])
async def scan_call_api(session_id: str, request: Request) -> dict:
    """Run the judge and the whole-call scan on one finished UI call (one model call)."""
    _store(request)
    try:
        judged, added = await judge_session(request.app, session_id, [])
    except Exception as exc:
        log.warning("C5 scan failed: %s", type(exc).__name__)
        raise HTTPException(502, {"code": "scan_failed", "message": f"Không rà được ({type(exc).__name__})."}) from exc
    return {"judged": judged, "added": added}


@router.post("/candidates/{case_id}/reopen", dependencies=[Depends(c5_reviewer)])
async def reopen_candidate(case_id: str, request: Request) -> dict:
    """Take back a "no document needed" decision, so the question is waiting again."""
    if not SAFE_ID.fullmatch(case_id):
        raise HTTPException(400, {"code": "invalid_value", "message": "case_id không hợp lệ"})
    store = _store(request)
    if case_id in _approved_ids(_root(request)):
        raise HTTPException(409, {"code": "conflict", "message": "Câu này đang có tài liệu: hãy gỡ tài liệu trước."})
    try:
        async with store.connection() as conn, conn.transaction():
            await mutation_lock(conn, store.schema)
            row = await lock_case(conn, case_id)
            if not row["approved"]:
                raise ValueError("Câu này đang chờ xử lý rồi.")
            await conn.execute(REOPEN_SQL, (case_id,))
    except ValueError as exc:
        raise HTTPException(409, {"code": "conflict", "message": str(exc)}) from exc
    return {"case_id": case_id, "approved": False}


@router.post("/candidates/{case_id}/split", dependencies=[Depends(supervisor_or_open)])
async def split_candidate(case_id: str, request: Request) -> dict:
    """The AI grouped wrongly: show this question on its own again."""
    if not SAFE_ID.fullmatch(case_id):
        raise HTTPException(400, {"code": "invalid_value", "message": "case_id không hợp lệ"})
    ui_store = getattr(request.app.state, "ui_store", None)
    if ui_store is None:
        raise HTTPException(503, {"code": "unavailable", "message": "Chưa có kho dữ liệu giao diện."})
    await ui_store.split_gap(case_id)
    return {"case_id": case_id}


class JudgeBody(BaseModel):
    redo: bool = False  # also judge the candidates that already have a verdict


@router.post("/judge", dependencies=[Depends(supervisor_or_open)])
async def judge_queue(body: JudgeBody, request: Request) -> dict:
    """Run the gap judge on the queued candidates, one model call per phone call. Candidates the rules already leave
    out cost nothing; a failed call leaves its candidates queued."""
    store = _store(request)
    published_ids = _approved_ids(_root(request))
    where_sql, where_params = _gap_scope_where("actionable", published_ids)
    async with store.connection() as conn:
        excluded = await _queue_exclusions(request, conn, published_ids)
        rows = await (
            await conn.execute(
                "SELECT g.id, k.source AS call_source, k.session FROM gaps g "
                "LEFT JOIN c5_candidates c ON c.id = g.id "
                "LEFT JOIN c5_calls k ON k.call_ref = c.call_ref AND k.revision = c.revision "
                f"WHERE {where_sql} AND g.approved=0",
                where_params,
            )
        ).fetchall()
    judged_before = await _gap_verdicts(request.app)
    calls = getattr(request.app.state, "calls", None) or {}
    by_session: dict[str, list[str]] = {}
    without_trace = 0
    for r in rows:
        by_rules = r["id"] in excluded and excluded[r["id"]]["code"] in RULE_CODES
        if r["id"] in published_ids or by_rules or (r["id"] in judged_before and not body.redo):
            continue
        if r["call_source"] != "ui" or r["session"] not in calls:
            without_trace += 1
            continue
        by_session.setdefault(r["session"], []).append(r["id"])
    judged, failed = 0, 0
    for session_id, ids in by_session.items():
        try:
            done, new = await judge_session(request.app, session_id, ids)
            judged += done + new
        except Exception as exc:
            failed += 1
            log.warning("C5 gap judge failed: %s", type(exc).__name__)
    return {"model_calls": len(by_session), "failed_calls": failed, "judged": judged,
            "skipped_without_trace": without_trace}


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
        excluded = await _queue_exclusions(request, conn, published_ids)
        gap_rows = await (
            await conn.execute(
                "SELECT g.id, g.category, g.approved "
                "FROM gaps g "
                "LEFT JOIN c5_candidates c ON c.id = g.id "
                "LEFT JOIN c5_calls k ON k.call_ref = c.call_ref AND k.revision = c.revision "
                f"WHERE {where_sql}",
                where_params,
            )
        ).fetchall()

    calls_by_status = {r["status"]: int(r["n"]) for r in calls_rows}
    pending = 0
    reviewed = 0
    by_category: dict[str, int] = {c: 0 for c in CATEGORIES}
    for r in gap_rows:
        if scope == "actionable" and r["id"] in excluded:
            continue
        if r["approved"]:
            reviewed += 1
            cat = r["category"]
            if cat in by_category:
                by_category[cat] += 1
        else:
            pending += 1
    excluded_by_code: dict[str, int] = {}
    for x in excluded.values():
        excluded_by_code[x["code"]] = excluded_by_code.get(x["code"], 0) + 1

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
            "excluded": excluded_by_code,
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
        excluded, groups = await _queue_state(request, conn, published_ids)
        verdicts = await _gap_verdicts(request.app)
        rules = load_rules()
        rows = await (
            await conn.execute(
                "SELECT g.id, g.scenario_ref, g.session_ref, g.question, g.category, g.rationale, g.topic, "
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

    asked = {r["id"]: r for r in rows}
    outcomes = _call_outcomes(request.app, rows)
    documents = {c["case_id"]: c.get("question") for c in _regression_cases(_root(request))}

    def group_of(cid: str) -> dict | None:
        group = groups.get(cid)
        if group is None:
            return None
        answered = group["recurrence_of"]
        return {
            "priority": group["priority"],
            "reasons": group["reasons"],
            "outcomes": group["outcomes"],
            "ask_count": group["ask_count"],
            "staff_reported": bool(group.get("reported")),
            "recurrence_of": None if answered is None else {
                "case_id": answered,
                "question": documents.get(answered) or (asked.get(answered) or {}).get("question") or ""},
            "members": [{"id": m, "question": asked[m]["question"],
                         "started_at": asked[m]["started_at"].isoformat(timespec="seconds")
                         if asked[m].get("started_at") else None}
                        for m in group["members"] if m in asked],
        }

    def topic_of(cid: str) -> str | None:
        topic = validate_topic(asked[cid]["topic"], rules) or recorded_topic(verdicts.get(cid) or {}, rules)
        if topic is not None:
            return topic
        staff_topics = {
            selected
            for member in (groups.get(cid) or {}).get("reported", [])
            if (selected := validate_topic((asked.get(member) or {}).get("topic"), rules)) is not None
        }
        return next(iter(staff_topics)) if len(staff_topics) == 1 else None

    calls_in_memory = getattr(request.app.state, "calls", None) or {}
    refs = catalog_refs() if any((v or {}).get("verdict") == "in_data" for v in verdicts.values()) else set()

    def cause_of(cid: str, session: str | None) -> str | None:
        """Only for `in_data`: did the search miss the cited chunk, or did the agent skip it (`miss_cause`)."""
        v = verdicts.get(cid) or {}
        if v.get("verdict") != "in_data":
            return None
        turns = (calls_in_memory.get(session) or {}).get("turns") or []
        asked = min((o["turn"] for o in occ_by_id.get(cid, []) if o["turn"] is not None), default=None)
        record = next((t for t in turns if t.get("turn") == asked), None)
        return miss_cause(v.get("source_ref"), (record or {}).get("retrieval"), refs, turn_known=record is not None)

    needle = q.strip().casefold()
    items = []
    for r in rows:
        cid = r["id"]
        if scope == "actionable" and cid in excluded:
            continue
        is_pub = cid in published_ids
        approved = bool(r["approved"])
        if status == "pending" and approved:
            continue
        if status == "reviewed" and (not approved or is_pub):
            continue
        if status == "published" and not is_pub:
            continue
        if category != "all":
            if category == "knowledge_gap":
                if r["category"] not in ("knowledge_gap", "handoff"):
                    continue
            elif r["category"] != category:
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
                "queue_exclusion": excluded.get(cid),
                "topic": topic_of(cid),
                "ai_judgement": _judgement_text(verdicts[cid]) if cid in verdicts else None,
                "ai_tags": (verdicts.get(cid) or {}).get("tags") or [],
                "ai_rule": (verdicts.get(cid) or {}).get("rule"),
                "why": explain(verdicts[cid], rules,
                               recurred=bool((groups.get(cid) or {}).get("recurrence_of")),
                               cause=cause_of(cid, r["session"]))
                if cid in verdicts else None,
                "group": group_of(cid),
                "call_outcome": outcomes.get(cid),
                "needs_official_fact": needs_official_fact(question_text, (verdicts.get(cid) or {}).get("tags")),
            }
        )
        if len(items) >= limit:
            break
    return {"candidates": items, "total": len(items)}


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
    question = None if row["question_missing_reason"] else row["question"]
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
        turns = format_ui_turns(ui_info, fb)
        return {
            "suggestion": suggest_gap(question, turns, highlight_turns),
            "case_id": case_id,
            "available": bool(turns),
            "reason": None if turns else "empty",
            "source_kind": "ui",
            "run_dir": None,
            "session_id": ui_session,
            "outcome": (ui_info.get("result") or {}).get("outcome"),
            "brief": sanitize_brief(ui_info.get("brief")),
            "highlight_turns": highlight_turns,
            "turns": turns,
        }

    run_dir, outcome, brief, turns = find_eval_context(
        _root(request),
        run_id=row["run_id"],
        execution_id=row["execution_id"],
        call_ref=row["call_ref"],
        scenario=row["scenario"],
        call_name=row["call_name"],
    )
    if turns:
        return {
            "suggestion": suggest_gap(question, turns, highlight_turns),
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
        "suggestion": suggest_gap(question),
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
    return await propose_ui_gap(store, session_id=body.session_id, question=body.question, turn=body.turn, topic=body.topic)


async def ensure_publishable(request: Request, case_id: str, answer: str, official_fact: bool) -> str | None:
    """Checks every path into the knowledge base runs: no internal pricing, and a health question only as the maker's
    published fact, confirmed by the reviewer."""
    async with _store(request).connection() as conn:
        row = await (await conn.execute("SELECT question FROM gaps WHERE id=%s", (case_id,))).fetchone()
    question = row["question"] if row else None
    if blocker := publish_blocker(question, answer):
        raise HTTPException(400, {"code": "not_publishable", "message": blocker})
    tags = ((await _gap_verdicts(request.app)).get(case_id) or {}).get("tags")
    if not official_fact and needs_official_fact(question, tags):
        raise HTTPException(400, {"code": "needs_official_fact",
                                  "message": "Câu y tế: hãy xác nhận đây là thông tin hãng công bố, không phải lời tư vấn."})
    return question


def conflict_check_enabled() -> bool:
    return optional_env("C5_CONFLICT_CHECK", "true").lower() == "true"


async def ensure_consistent(request: Request, case_id: str, question: str | None, answer: str, acknowledged: bool,
                            *, editing: bool = False) -> dict | None:
    """One model call: refuse (409 `knowledge_conflict`) a new answer that repeats or contradicts a shop document,
    until the reviewer confirms having seen it. A model that cannot answer never blocks the reviewer."""
    if acknowledged or not conflict_check_enabled() or not question:
        return None
    model = getattr(request.app.state, "conflict_model", None) or _judge_model(request.app)[0]
    try:
        result = await check_conflicts(model, question, answer, list(load_chunks.__wrapped__()),
                                       skip=f"TEAMGAP-{case_id}" if editing else None)
    except Exception as exc:
        log.warning("C5 conflict check failed: %s", type(exc).__name__)
        return None
    if result["status"] in ("conflict", "duplicate"):
        raise HTTPException(409, {"code": "knowledge_conflict", "message": conflict_message(result),
                                  "findings": result["findings"]})
    return result


def reviewer_name(user: Any) -> str:
    """The logged-in reviewer; "supervisor" only when C.5 approvals are open (`C5_REVIEW_LOGIN=false`)."""
    return getattr(user, "display_name", None) or "supervisor"


@router.post("/candidates/{case_id}/review")
async def review_candidate(
    case_id: str,
    body: ReviewBody,
    request: Request,
    user=Depends(c5_reviewer),
) -> dict:
    if not SAFE_ID.fullmatch(case_id):
        raise HTTPException(400, {"code": "invalid_value", "message": "case_id không hợp lệ"})
    store = _store(request)
    reviewer = reviewer_name(user)
    rationale = body.rationale
    if body.category == "knowledge_gap":
        question = await ensure_publishable(request, case_id, body.answer or "", body.official_fact)
        await ensure_consistent(request, case_id, question, body.answer or "", body.conflicts_ack)
        if body.official_fact:
            rationale = f"{rationale} {OFFICIAL_MARK}"
    try:
        await review(
            store,
            case_id,
            body.category,
            rationale,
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
    from core.knowledge.sparse_colbert.impl.indexer import reindex_chunks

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


@router.post("/candidates/{case_id}/publish", dependencies=[Depends(c5_reviewer)])
async def publish_candidate(case_id: str, request: Request) -> dict:
    if not SAFE_ID.fullmatch(case_id):
        raise HTTPException(400, {"code": "invalid_value", "message": "case_id không hợp lệ"})
    store = _store(request)
    root = _root(request)
    async with store.connection() as conn:
        row = await (await conn.execute("SELECT question, answer, rationale FROM gaps WHERE id=%s", (case_id,))).fetchone()
    if row is not None and row["answer"]:
        # Reviewed elsewhere (CLI, older screen): the same gate as the review, the health confirmation read back.
        await ensure_publishable(request, case_id, row["answer"], OFFICIAL_MARK in (row["rationale"] or ""))
    try:
        doc_path, case_path = await publish(store, case_id, root)
    except FileExistsError as exc:
        raise HTTPException(409, {"code": "already_published", "message": "Candidate này đã được publish trước đó."}) from exc
    except ValueError as exc:
        msg = str(exc)
        status_code = 404 if "missing" in msg.lower() else 409 if "completed" in msg.lower() else 400
        raise HTTPException(status_code, {"code": "invalid_value", "message": msg}) from exc

    return {
        "case_id": case_id,
        "chunk_id": f"TEAMGAP-{case_id}",
        "doc_path": str(doc_path.relative_to(root)),
        "case_path": str(case_path.relative_to(root)),
        **await refresh_search_index(request),
    }


async def refresh_search_index(request: Request) -> dict:
    """Re-chunk the approved documents and rebuild the search collection, so additions, edits and removals apply."""
    if _root(request) != REPO_ROOT:
        return {"chunks": None, "indexed": False, "points": None}
    ingest_stats = ingest_chunks(write_report=False)
    load_chunks.cache_clear()
    kb = getattr(request.app.state, "kb", None)
    if kb is not None:
        await kb.seed()
        request.app.state.kb_meta = await kb.list_meta()
    retriever = getattr(request.app.state, "retriever", None)
    info = None
    if retriever is not None and callable(getattr(retriever, "reindex", None)):  # RAG in mcp-knowledge
        info = await retriever.reindex()
    elif retriever is not None and getattr(retriever, "_impl", None) is not None:
        info = await asyncio.to_thread(_hot_reindex_qdrant, retriever)
    return {"chunks": ingest_stats["chunks"], "indexed": info is not None,
            "points": info["points"] if info else None}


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


async def _gateway_regression_turn(request: Request, question: str, *, history: list[dict] | None = None,
                                   brief: dict | None = None, on: str | None = None, channel: str | None = None) -> dict:
    """Run 1 fresh `CallAgent` turn reusing Gateway's warm retriever and runtime LLM."""
    from langgraph.checkpoint.memory import InMemorySaver

    from app import CallAgent
    from core.identity.decide import LLMDecider
    from core.agent.judge import Judge
    from core.llm.factory import build_model, build_observer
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
        observer = build_observer()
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
    on = on or date.today().isoformat()
    try:
        await agent.start_call(session, {}, on, channel=channel)
        if history or brief:
            from langchain_core.messages import AIMessage, HumanMessage
            from core.agent.pii import hide

            messages = []
            for original in history or []:
                messages.append(HumanMessage(hide(original["question"])))
                if original.get("answer"):
                    messages.append(AIMessage(hide(original["answer"])))
            await agent.graph.aupdate_state(agent._config(session),
                                           {"messages": messages, "brief": brief or {}}, as_node="guard")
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


@router.post("/regressions/{case_id}/review")
async def review_regression_api(
    case_id: str,
    body: RegressionReviewBody,
    request: Request,
    user=Depends(c5_reviewer),
) -> dict:
    if not SAFE_ID.fullmatch(case_id):
        raise HTTPException(400, {"code": "invalid_value", "message": "case_id không hợp lệ"})
    store = _store(request)
    root = _root(request)
    reviewer = reviewer_name(user)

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
    comparison = _round_comparison(runs_dir)
    if comparison is not None:
        comparison.update(_stale_against_knowledge(root, runs_dir / comparison["after"]))
    return {"rounds": rounds, "ui_feedback": ui_feedback, "comparison": comparison,
            "status": await _c5_status(request, rounds, ui_feedback)}


def _stale_against_knowledge(root: Path, after_dir: Path) -> dict:
    """A round pair measured before the knowledge base last changed says nothing about the current one."""
    try:
        measured = (after_dir / "report.json").stat().st_mtime
    except OSError:
        return {"stale": True, "stale_reason": "Không đọc được báo cáo vòng 1."}
    newer = [f.stem for f in (root / "knowledge" / "approved").glob("*.md") if f.stat().st_mtime > measured]
    if newer:
        return {"stale": True, "stale_reason": f"Kho tri thức đã đổi sau lần đo này: {len(newer)} tài liệu có ngày sửa muộn hơn."}
    return {"stale": False, "stale_reason": None}


# The agent saying it does not know (`core.agent.observe.ABSTAIN_RX` plus the other ways it says so in these calls).
SAYS_NO_INFO = re.compile(r"chưa có thông tin|không có thông tin|chưa có trong tài liệu|chưa nắm|chưa rõ|chưa biết|"
                          r"không chắc|chưa thể xác nhận|chưa dám", re.I)


def _staff_run(runs_dir: Path) -> dict | None:
    """The newest KG20 run with all three stages (`scripts/c5_knowledge_gap_20.py`): queue before / after, what the
    simulated staff decided, which gate answered, and the answers of the questions that got a document."""
    runs = sorted((d for d in (runs_dir / "knowledge-gap-20").glob("*")
                   if (d / "rerun" / "report.json").exists() and (d / "baseline" / "report.json").exists()),
                  reverse=True) if (runs_dir / "knowledge-gap-20").exists() else []
    if not runs:
        return None
    run = runs[0]
    try:
        before, after = (json.loads((run / s / "report.json").read_text(encoding="utf-8")) for s in ("baseline", "rerun"))
        applied = json.loads((run / "feedback_applied.json").read_text(encoding="utf-8"))
        plan = json.loads((run / "feedback_ready.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    decisions = applied.get("decisions") or {}
    planned = {i["case_id"]: i for i in plan.get("items") or []}

    def turns(stage: str, case_id: str) -> list[dict]:
        try:
            data = json.loads((run / stage / f"{case_id}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [{"customer": t.get("customer_text") or "", "agent": t.get("agent_text") or "",
                 "chunks": (t.get("retrieval") or {}).get("chunk_ids") or []} for t in data.get("turns") or []]

    cases = []
    for a, b in zip(before["calls"], after["calls"]):
        cid = a["case_id"]
        d = decisions.get(cid) or {}
        item = planned.get(cid) or {}
        published = str(d.get("action", "")).startswith("published")
        cases.append({
            "case_id": cid, "title": a["title"], "decision": item.get("decision"), "action": d.get("action"),
            "vote": (item.get("feedback") or {}).get("vote"),
            "expected_queue_after": b["expected_raise"], "queue_before": a["observed_in_queue"],
            "queue_after": b["observed_in_queue"], "gate": d.get("gate"), "gate_expected": d.get("gate_expected"),
            "gate_matches": d.get("gate_matches"), "published": published,
            "expected_effect": item.get("expected_effect") or "",
            "answer_before": a["answer"], "answer_after": b["answer"],
            "changed": " ".join(a["answer"].split()) != " ".join(b["answer"].split()),
            "turns_before": turns("baseline", cid) if published else [],
            "turns_after": turns("rerun", cid) if published else [],
        })
    gated = [c for c in cases if c["gate"] is not None]
    added_before = [t["agent"] for c in cases if c["published"] for t in c["turns_before"]]
    added_after = [t["agent"] for c in cases if c["published"] for t in c["turns_after"]]
    waiting = [c for c in cases if c["decision"] == "wait_source"]
    summary = {
        # turns of questions that got a document where the agent said it had no information
        "added_no_info": {"before": sum(bool(SAYS_NO_INFO.search(a)) for a in added_before),
                          "after": sum(bool(SAYS_NO_INFO.search(a)) for a in added_after), "total": len(added_after)},
        # questions left waiting for a source where the agent still says it has no information (does not make it up)
        "waiting_abstains": {"before": sum(bool(SAYS_NO_INFO.search(c["answer_before"])) for c in waiting),
                             "after": sum(bool(SAYS_NO_INFO.search(c["answer_after"])) for c in waiting),
                             "total": len(waiting)},
    }
    return {"run": run.name, "kind": "illustration", "runs_per_stage": 1, "summary": summary,
            "queue_matches": {"before": before["detection_matches"], "after": after["detection_matches"], "total": len(cases)},
            "false_positive": after["false_positive_calls"], "missed": after["missed_gap_calls"],
            "gates": {"matched": sum(1 for c in gated if c["gate_matches"]), "total": len(gated)},
            "drift": bool(before.get("configuration_drift") or after.get("configuration_drift")),
            "cases": cases}


def _round_comparison(runs_dir: Path) -> dict | None:
    """The newest round 0 / round 1 pair of one batch, judged by the rollback gate (`reflection.gate`): a change is
    called worse only past the gate's limit, which on a small set is about two scenarios."""
    pairs = sorted((p for p in runs_dir.glob("*-round0/report.json") if (p.parent.parent /
                   p.parent.name.replace("-round0", "-round1") / "report.json").exists()), reverse=True)         if runs_dir.exists() else []
    if not pairs:
        return None
    before_file = pairs[0]
    after_file = before_file.parent.parent / before_file.parent.name.replace("-round0", "-round1") / "report.json"
    try:
        before, after = (metrics_of(json.loads(f.read_text(encoding="utf-8"))) for f in (before_file, after_file))
    except (OSError, ValueError):
        return None
    verdict = gate(before, after)
    limits = {name: (max(limit, 100 * MIN_LOST / after["n"] - 0.01) if name == "tsr" and after.get("n") else limit)
              for name, (_, limit) in LIMITS.items()}
    return {"before": before_file.parent.name, "after": after_file.parent.name, "runs_per_round": 1,
            "harmful": verdict["harmful"], "reasons": verdict["reasons"], "deltas": verdict["deltas"],
            "limits": {k: round(v, 1) for k, v in limits.items()}, "hr_price_max": HR_PRICE_MAX}


async def _c5_status(request: Request, rounds: list[dict], ui_feedback: dict) -> dict:
    """Where C.5 stands against the brief: feedback sources, the loop, human approval, proof by numbers."""
    root = _root(request)
    calls = getattr(request.app.state, "calls", None) or {}
    outcomes = sum(1 for info in calls.values() if ((info or {}).get("result") or {}).get("outcome"))
    reviewers: list[str] = []
    current = _approved_ids(root)  # reviews of documents taken out since no longer count
    for f in (root / "eval" / "runs").glob("*/answer_regression/*rev*.json"):
        try:
            review = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if str(review.get("case_id") or f.name.split(".")[0]) in current:
            reviewers.append(str(review.get("reviewer") or ""))
    async with _store(request).connection() as conn:
        rows = await (await conn.execute("SELECT reviewer FROM gaps WHERE approved=1 AND reviewer IS NOT NULL")).fetchall()
    reviewers += [str(r["reviewer"]) for r in rows]
    return {
        "feedback": {"call_outcomes": outcomes, "thumbs": ui_feedback.get("total", 0),
                     "auto_eval_rounds": sum(1 for r in rounds if r.get("feedback"))},
        "loop": {"documents": len(_approved_ids(root)), "regression_cases": len(_regression_cases(root))},
        "review": {"login_required": auth_required() or c5_review_login(), "decisions": len(reviewers),
                   "by_ai": sum(1 for name in reviewers if AI_REVIEWER.search(name))},
        # Answer-level C.5 measurement (`eval/runners/c5_round.py`) is not built yet: nothing to show.
        "gap_measurement": None,
        "staff_run": _staff_run(root / "eval" / "runs"),
    }
