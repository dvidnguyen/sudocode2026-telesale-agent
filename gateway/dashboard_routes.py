"""`/dashboard/*`: the Dashboard page (docs/specs/dashboard-page.md). Read-only, no AI logic.

- `GET /dashboard/ops?days=`: calls served by this gateway (`core.backoffice.ops.OpsStore`) plus the offline review queues.
- `GET /dashboard/eval/runs`, `GET /dashboard/eval/runs/{name}`: the C.4 metrics of an eval run, system vs
  baseline, from BTC's `report.json` (rows and thresholds of `eval/runners/score.py`), the run's cost
  (`eval/runners/cost.py` at the Models catalog price of the trace's model) and the policy RAG Recall@k (`eval/reports/rag_eval_<variant>_ver_report.json`).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from core.backoffice.ops import copilot, issues
from gateway.integration_routes import status as integration_status
from eval.runners import cost as run_cost
from eval.runners.score import ROWS, dig
from gateway.deps import optional_user
from gateway.models_routes import price_of

router = APIRouter(prefix="/dashboard", tags=["dashboard"], dependencies=[Depends(optional_user)])
ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "eval" / "runs"
RAG_REPORTS = ROOT / "eval" / "reports"
NAME = re.compile(r"^[A-Za-z0-9._-]{1,80}$")
DATE = re.compile(r"^(\d{4}-\d{2}-\d{2})")
DEFAULT_RAG = "sparse_colbert"  # the variant the agent runs (docs/architecture/rag/README.md)
TRACE_NAMES = {"full": ("full.jsonl",), "baseline": ("baseline.jsonl", "baseline_no_memory.jsonl")}


def _read_json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _note(run: Path) -> str | None:
    readme = run / "README.txt"
    if not readme.exists():
        return None
    text = readme.read_text(encoding="utf-8", errors="replace").strip()
    return text.splitlines()[0][:240] if text else None


def _runs() -> list[dict]:
    """Runs with a BTC report (`system` block), newest first."""
    out = []
    for run in sorted(RUNS.iterdir() if RUNS.exists() else [], reverse=True):
        report = _read_json(run / "report.json") if run.is_dir() else None
        if not report or not isinstance(report.get("system"), dict):
            continue
        m = DATE.match(run.name)
        out.append({"name": run.name, "date": m.group(1) if m else None, "n_scenarios": report.get("n_scenarios"),
                    "has_baseline": isinstance(report.get("baseline"), dict), "note": _note(run)})
    return out


def default_run(runs: list[dict]) -> str | None:
    """Newest of the runs with the most scenarios and a baseline (a pilot never wins over a full set)."""
    with_base = [r for r in runs if r["has_baseline"]] or runs
    if not with_base:
        return None
    most = max(r["n_scenarios"] or 0 for r in with_base)
    return next(r["name"] for r in with_base if (r["n_scenarios"] or 0) == most)


def _trace_cost(run: Path, which: str, models: list[dict]) -> dict | None:
    """Cost of a run's trace at the catalog price of the model the trace names (`_model`, `<provider>/<model>`);
    cached tokens at the input price. No price in the catalog → USD fields are None, tokens still shown."""
    for name in TRACE_NAMES[which]:
        path = run / name
        if not path.exists():
            continue
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        label = next((r["_model"] for r in rows if r.get("_model")), None)
        provider, _, model = (label or "").partition("/")
        p_in, p_out = price_of(models, provider, model) if label else (None, None)
        priced = p_in is not None and p_out is not None
        s = run_cost.summarize(rows, {}, (p_in, p_out, p_in) if priced else (0.0, 0.0, 0.0))
        return {"model": label, "priced": priced, "price_usd_per_1m": [p_in, p_out] if priced else None,
                "per_call_mean_usd": s["usd_per_call_mean"] if priced else None,
                "per_call_p95_usd": s["usd_per_call_p95"] if priced else None,
                "calls": s["calls"], "all_roles": bool(s["turns"]) and s["turns_all_roles"] == s["turns"],
                "by_role": s["by_role"]}
    return None


def _rag(variant: str) -> dict | None:
    report = _read_json(RAG_REPORTS / f"rag_eval_{variant}_ver_report.json")
    if not report:
        return None
    keys = ("recall@3", "recall@3_hits", "recall@5", "recall@5_hits", "multi_hop_full_recall@5",
            "multi_hop_full_recall@5_hits", "n_questions")
    return {"variant": variant, **{k: report.get(k) for k in keys}}


@router.get("/ops")
async def ops(request: Request, days: int = Query(7, ge=1, le=90)) -> dict:
    store = getattr(request.app.state, "ops", None)
    if store is None:
        raise HTTPException(503, {"code": "ops_unavailable", "message": "chưa mở bảng số liệu vận hành"})
    out = await store.summary(days=days)
    qa, c5 = getattr(request.app.state, "qa_store", None), getattr(request.app.state, "c5_store", None)
    out["tickets"]["c5"] = await issues.qa_counts(qa.pool) if qa is not None else issues.c5_counts()
    out["tickets"]["knowledge_gaps"] = await issues.gap_counts_pg(c5) if c5 is not None else issues.gap_counts()
    out["integrations"] = await integration_status(request.app)
    ui = getattr(request.app.state, "ui_store", None)
    if ui is not None:  # same window as the rest of the page
        out["copilot"] = copilot.usage(await ui.copilot_blocks(out["window"]["from"]))
    return out


@router.get("/eval/runs")
async def eval_runs() -> dict:
    runs = _runs()
    return {"runs": runs, "default": default_run(runs)}


@router.get("/eval/runs/{name}")
async def eval_run(name: str, request: Request) -> dict:
    run = RUNS / name
    inside = NAME.fullmatch(name) and run.resolve().parent == RUNS.resolve()  # no "..", no symlink out of eval/runs
    report = _read_json(run / "report.json") if inside and run.is_dir() else None
    if not report or not isinstance(report.get("system"), dict):
        raise HTTPException(404, {"code": "not_found", "message": "không có run này"})
    system, baseline = report["system"], report.get("baseline")
    rows = []
    for label, path, threshold, ok in ROWS:
        b, s = dig(baseline, path), dig(system, path)
        rows.append({"label": label, "key": ".".join(path), "system": s, "baseline": b,
                     "threshold": None if threshold == "—" else threshold, "pass": ok(b, s, report)})
    runtime = getattr(request.app.state, "runtime", None)
    rag = getattr(getattr(runtime, "switches", None), "rag", None)
    ctc = lambda block: {k: dig(block, ("calls_to_close", k)) for k in ("value", "n_closed", "n_scenarios")}  # noqa: E731
    tsr = lambda block: {k: dig(block, ("task_success_rate", k)) for k in ("value", "passed", "total")}  # noqa: E731
    store = getattr(request.app.state, "models", None)
    models = await store.list() if store is not None else []
    m = DATE.match(name)
    return {
        "name": name, "date": m.group(1) if m else None, "n_scenarios": report.get("n_scenarios"), "note": _note(run),
        "rows": rows, "comparison": report.get("comparison"),
        "calls_to_close": {"system": ctc(system), "baseline": ctc(baseline) if baseline else None},
        "task_success": {"system": tsr(system), "baseline": tsr(baseline) if baseline else None},
        "latency_warning": dig(system, ("latency", "warning")),
        "cost": {"system": _trace_cost(run, "full", models), "baseline": _trace_cost(run, "baseline", models)},
        "rag": _rag(rag if rag and rag != "none" else DEFAULT_RAG),
        "tool_call_accuracy": dig(report, ("team_metrics", "system", "value")),  # score.py → eval/runners/tool_accuracy.py
    }
