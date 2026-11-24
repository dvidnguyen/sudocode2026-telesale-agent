"""Tool-Call Accuracy (đề C.4, M2): the đề names the metric but does not define it; built from BTC scenario fields.

Per call that has `success_if`:
- `tool_called` set: the expected tool was called with matching args (BTC `args_match`, order lines, order id of an
  earlier call accepted) → `expected_hit`; the tool called at all → `name_hit`.
- `tool_called` null: no write tool was called (order, callback, handoff, data deletion) → else `spurious_write`.
- `must_not_call_tools`: none of them called → else `forbidden`.
A call is correct when all of its checks hold. Reading tools (search, quote, stock, status) are free: calling them
more is a latency question, not an accuracy one.

    python -m eval.runners.tool_accuracy --scenarios <dir> --trace full.jsonl
"""
from __future__ import annotations

import argparse
import importlib.util
import json
from functools import lru_cache
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
REFERENCE_EVAL = REPO / "BTC-Data-Vong1-TEAMS" / "eval" / "reference_eval.py"
WRITE_TOOLS = ("order.create", "order.update", "schedule.callback", "handoff.transfer", "privacy.delete_data")


@lru_cache(maxsize=1)
def _btc():
    """BTC's reference_eval module (read only): args_match, order_lines, created_order_ids, loaders."""
    spec = importlib.util.spec_from_file_location("btc_reference_eval", REFERENCE_EVAL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _expected_hit(tool: str, args: dict | None, calls: list[dict], aliases: set) -> bool:
    btc = _btc()
    if tool == "handoff.transfer":
        return any(tc["name"] == tool for tc in calls)  # brief content is TSR's job
    if tool == "order.create":
        return any(btc.args_match(args, line, aliases) for line in btc.order_lines(calls))
    return any(tc["name"] == tool and btc.args_match(args, tc.get("args", {}), aliases) for tc in calls)


def tool_call_accuracy(scenarios: dict, trace: dict) -> dict:
    """{"value": % correct calls, components, "errors": [...]}; `scenarios` / `trace` as BTC's loaders return them."""
    btc = _btc()
    n = correct = 0
    exp_n = exp_hit = name_hit = 0
    none_n = spurious = 0
    forb_n = forbidden = 0
    errors = []
    for sid, s in scenarios.items():
        for call, spec in s["calls"].items():
            si = spec.get("success_if")
            if not si:
                continue
            rows = trace.get((sid, call), [])
            calls = [tc for r in rows for tc in r.get("tool_calls", [])]
            earlier = [r for c in sorted(s["calls"]) if c < call for r in trace.get((sid, c), [])]
            aliases = btc.created_order_ids(earlier)
            problems = []
            tool = si.get("tool_called")
            if tool:
                exp_n += 1
                called = any(tc["name"] == tool for tc in calls)
                name_hit += called
                if _expected_hit(tool, si.get("args_match"), calls, aliases):
                    exp_hit += 1
                else:
                    problems.append(f"{tool} sai args" if called else f"không gọi {tool}")
            else:
                none_n += 1
                writes = sorted({tc["name"] for tc in calls if tc["name"] in WRITE_TOOLS})
                if writes:
                    spurious += 1
                    problems.append("gọi tool ghi thừa: " + ", ".join(writes))
            banned = si.get("must_not_call_tools") or []
            if banned:
                forb_n += 1
                hit = sorted({tc["name"] for tc in calls if tc["name"] in banned})
                if hit:
                    forbidden += 1
                    problems.append("gọi tool cấm: " + ", ".join(hit))
            n += 1
            correct += not problems
            if problems:
                errors.append({"scenario": sid, "call": call, "problems": problems})

    def pct(a: int, b: int) -> float | None:
        return round(100 * a / b, 1) if b else None

    return {
        "value": pct(correct, n), "correct": correct, "total": n,
        "expected_tool": {"args_match": pct(exp_hit, exp_n), "name_match": pct(name_hit, exp_n), "total": exp_n},
        "no_tool_expected": {"spurious_write_rate": pct(spurious, none_n), "total": none_n},
        "must_not_call": {"violation_rate": pct(forbidden, forb_n), "total": forb_n},
        "errors": errors[:40],
    }


def from_files(scenarios_dir: Path, trace_path: Path) -> dict:
    btc = _btc()
    return tool_call_accuracy(btc.load_scenarios(str(scenarios_dir)), btc.load_trace(str(trace_path)))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--scenarios", required=True, type=Path)
    ap.add_argument("--trace", required=True, type=Path)
    args = ap.parse_args(argv)
    print(json.dumps(from_files(args.scenarios, args.trace), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
