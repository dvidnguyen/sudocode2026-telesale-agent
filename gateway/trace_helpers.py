"""Shared PII-masked trace formatting, tool summarization, and context lookup helpers."""

from __future__ import annotations

import hashlib
import json
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any

from core.agent.pii import hide


def mask_value(val: Any) -> Any:
    if isinstance(val, str):
        return hide(val)
    if isinstance(val, list):
        return [mask_value(x) for x in val]
    if isinstance(val, dict):
        return {k: mask_value(v) for k, v in val.items()}
    return val


def summarize_tool_result(result: Any) -> dict[str, str]:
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


def format_tool_calls(raw_calls: Any) -> list[dict]:
    out = []
    for tc in raw_calls or []:
        if not isinstance(tc, dict):
            continue
        parsed = summarize_tool_result(tc.get("result"))
        out.append(
            {
                "name": str(tc.get("name") or "").replace("__", "."),
                "args": mask_value(tc.get("args") if isinstance(tc.get("args"), dict) else {}),
                "status": parsed["status"],
                "summary": parsed["summary"],
            }
        )
    return out


def sanitize_brief(brief: Any) -> dict | None:
    if not isinstance(brief, dict) or not brief:
        return None
    keep = ("products", "products_advised", "blockers", "open_blockers", "open_questions", "facts", "stale_warnings")
    out = {k: mask_value(brief[k]) for k in keep if brief.get(k)}
    return out or None


def extract_docs(retrieval: Any) -> list[dict]:
    docs = retrieval.get("docs") if isinstance(retrieval, dict) else retrieval if isinstance(retrieval, list) else None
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


def mask_guard_events(events: Any) -> list[dict]:
    out = []
    for ev in events or []:
        if not isinstance(ev, dict):
            continue
        out.append(
            {
                "kinds": [str(k) for k in (ev.get("kinds") or [])],
                "action": str(ev.get("action") or "flag"),
                "removed": hide(str(ev["removed"])) if ev.get("removed") else "",
                "risk": ev.get("risk"),
            }
        )
    return out


def format_ui_turns(ui_info: dict, feedback: dict[int, dict] | None = None) -> list[dict]:
    fb = feedback or {}
    turns = [
        {
            "turn": int(t.get("turn") or 0),
            "customer_text": hide(str(t.get("customer_text") or "")),
            "agent_text": hide(str(t.get("agent_text") or "")),
            "intent": t.get("intent"),
            "route": t.get("route"),
            "fallback": t.get("fallback"),
            "pre_tool_sentence": hide(str(t["pre_tool_sentence"])) if t.get("pre_tool_sentence") else None,
            "tool_calls": format_tool_calls(t.get("tool_calls")),
            "retrieved_docs": extract_docs(t.get("retrieval")),
            "guard": mask_guard_events(t.get("guard")),
            "feedback": fb.get(t.get("turn")),
        }
        for t in (ui_info.get("turns") or [])
    ]
    turns.sort(key=lambda t: t["turn"])
    return turns


def find_eval_context(
    root: Path,
    *,
    run_id: str | None = None,
    execution_id: str | None = None,
    call_ref: str | None = None,
    scenario: str | None = None,
    call_name: str | None = None,
    dir_name: str | None = None,
) -> tuple[str | None, str | None, dict | None, list[dict]]:
    runs_dir = root / "eval" / "runs"
    if not runs_dir.exists() or not scenario or not call_name:
        return None, None, None, []

    chosen_dir: Path | None = None
    outcome: str | None = None
    candidates = (
        [runs_dir / dir_name]
        if dir_name and (runs_dir / dir_name / "full.jsonl").exists()
        else sorted((d for d in runs_dir.iterdir() if d.is_dir() and (d / "full.jsonl").exists()), reverse=True)
    )
    for d in candidates:
        hpath = d / "handoff.json"
        handoff: dict | None = None
        if hpath.exists():
            try:
                handoff = json.loads(hpath.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                handoff = None
        matched = bool(dir_name and d.name == dir_name) or bool(
            handoff
            and (
                (run_id and handoff.get("run_id") == run_id)
                or (execution_id and handoff.get("execution_id") == execution_id)
            )
        )
        if not matched:
            continue
        chosen_dir = d
        if handoff:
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
            brief = sanitize_brief(r.get("_brief"))
        turns.append(
            {
                "turn": int(r.get("turn") or 0),
                "customer_text": hide(str(r.get("customer_text") or r.get("_customer_text_norm") or "")),
                "agent_text": hide(str(r.get("agent_text") or "")),
                "intent": r.get("_intent"),
                "route": r.get("_route"),
                "fallback": r.get("_fallback"),
                "pre_tool_sentence": hide(str(r["_pre_tool_sentence"])) if r.get("_pre_tool_sentence") else None,
                "tool_calls": format_tool_calls(r.get("tool_calls")),
                "retrieved_docs": extract_docs(r.get("_retrieval")),
                "guard": mask_guard_events(r.get("_guard") or r.get("guard")),
                "feedback": None,
            }
        )
    turns.sort(key=lambda t: t["turn"])
    return chosen_dir.name, outcome, brief, turns


@lru_cache(maxsize=8)
def git_revision_short(root_str: str) -> str | None:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=root_str,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2,
        ).strip()
        return out or None
    except Exception:
        return None


@lru_cache(maxsize=8)
def catalog_version_short(root_str: str) -> str | None:
    root = Path(root_str)
    digest = hashlib.sha256()
    found = False
    for p in sorted((root / "BTC-Data-Vong1-TEAMS" / "catalog").glob("*.json")) if (root / "BTC-Data-Vong1-TEAMS" / "catalog").exists() else []:
        found = True
        digest.update(p.name.encode())
        digest.update(p.read_bytes())
    for p in sorted((root / "knowledge" / "approved").glob("*.md")) if (root / "knowledge" / "approved").exists() else []:
        found = True
        digest.update(p.name.encode())
        digest.update(p.read_bytes())
    return ("cat-" + digest.hexdigest()[:8]) if found else None


def step_view(node: str, update: dict) -> dict:
    """Short, PII-masked summary of one graph step's state update, for the test console's live step list."""
    out: dict[str, Any] = {}
    if node == "perceive":
        out["pii_masked"] = len(update.get("pii") or {})
    elif node == "retrieve":
        r = update.get("retrieval") or {}
        out = {"query": r.get("query"), "chunks": r.get("chunk_ids") or [], "ms": r.get("ms"),
               "version_note": update.get("version_note") or None}
    elif node == "route":
        r = update.get("route") or {}
        out = {"intent": r.get("intent"), "tools": r.get("tools"), "hint": r.get("hint")}
    elif node in ("turn", "agent"):
        msgs = update.get("messages") or []
        last = msgs[-1] if msgs else None
        calls = getattr(last, "tool_calls", None) or []
        out = {"tool_calls": [{"name": c["name"], "args": mask_value(c.get("args"))} for c in calls],
               "text": hide(getattr(last, "text", "") or "")[:300]}
        if update.get("customer"):
            out["customer"] = {k: update["customer"].get(k) for k in ("status", "customer_id", "name")}
    elif node == "tools":
        out = {"results": [{"name": getattr(m, "name", None), **summarize_tool_result(_loads(getattr(m, "content", "")))}
                           for m in update.get("messages") or []]}
    elif node == "guard":
        out = {"events": update.get("guard_events") or [], "note": update.get("guard_note") or None}
    elif node == "approve":
        out = {"events": [{"tool": e.get("tool"), "decision": e.get("decision")} for e in update.get("judge_events") or []]}
    return {k: v for k, v in out.items() if v not in (None, [], {})}


def _loads(content: Any) -> Any:
    if isinstance(content, str):
        try:
            return json.loads(content)
        except ValueError:
            return content
    return content
