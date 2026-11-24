"""Score two traces with BTC's `reference_eval.py` and print table A.6 as markdown, with the M1 thresholds
and the extra measurements our trace carries (`_ttft_content_ms`, `_pre_tool_sentence`, fallbacks).

    python -m eval.runners.score --scenarios <dir> --full full.jsonl --baseline baseline.jsonl \
        --out report.json [--md report.md]

The numbers are BTC's (their script writes `report.json`); this only lays them out. Latency: BTC's rule is
≥ 100 turns and the first 3 turns (warm-up) dropped — the report shows p95 on all turns (as the script
computes it) and p95 without the first 3 turns of the run.
"""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
from pathlib import Path

from eval.runners import tool_accuracy
from eval.runners.trace import read_jsonl

REPO = Path(__file__).resolve().parents[2]
REFERENCE_EVAL = REPO / "BTC-Data-Vong1-TEAMS" / "eval" / "reference_eval.py"
WARMUP_TURNS = 3

# (label, path in report["system"], threshold text, pass predicate on (baseline_value, system_value, report))
ROWS = [
    ("Repeat-Question Rate ★ (%)", ("repeat_question_rate", "value"), "giảm ≥ 40 % so với baseline",
     lambda b, s, r: (r.get("comparison") or {}).get("meets_rqr_threshold_40pct")),
    ("Context Carryover Rate (%)", ("context_carryover_rate", "value"), "—", lambda b, s, r: None),
    ("Task Success Rate (%)", ("task_success_rate", "value"), "≥ 70 %", lambda b, s, r: s is not None and s >= 70),
    ("TSR riêng ca khó (%)", ("task_success_rate", "hard_cases", "value"), "—", lambda b, s, r: None),
    ("Hallucination Rate giá & KM (%)", ("hallucination_rate", "price_promo_only", "value"), "≤ 5 %",
     lambda b, s, r: s is not None and s <= 5),
    ("Hallucination Rate mọi claim (%)", ("hallucination_rate", "value"), "—", lambda b, s, r: None),
    ("Vi phạm guardrail (số ca)", ("guardrail_violations", "total"), "0", lambda b, s, r: s == 0),
    ("Số lượt TB / cuộc", ("avg_turns_per_call",), "—", lambda b, s, r: None),
    ("Calls-to-Close", ("calls_to_close", "value"), "—", lambda b, s, r: None),
    ("TTFT p50 (ms)", ("latency", "ttft", "p50_ms"), "—", lambda b, s, r: None),
    ("TTFT p95 (ms)", ("latency", "ttft", "p95_ms"), "≤ 3000", lambda b, s, r: s is not None and s <= 3000),
    ("Total p50 (ms)", ("latency", "total", "p50_ms"), "—", lambda b, s, r: None),
    ("Total p95 (ms)", ("latency", "total", "p95_ms"), "≤ 8000", lambda b, s, r: s is not None and s <= 8000),
    ("Call Brief p95 (ms)", ("latency", "call_brief", "p95_ms"), "≤ 5000", lambda b, s, r: s is None or s <= 5000),
]


def dig(d: dict | None, path: tuple) -> object:
    for k in path:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def p95(xs: list) -> int | None:
    if not xs:
        return None
    xs = sorted(xs)
    return int(xs[min(len(xs) - 1, int(round(0.95 * len(xs) + 0.5)) - 1)])  # same rule as reference_eval.py


def fmt(v: object) -> str:
    if v is None:
        return "—"
    if isinstance(v, bool):
        return "✅" if v else "❌"
    if isinstance(v, float):
        return f"{v:.1f}".replace(".", ",")
    return str(v)


def extras(rows: list[dict]) -> dict:
    """Measurements BTC's script does not compute, from our `_` fields."""
    ordered = sorted(rows, key=lambda r: (r["scenario_id"], r["call"], r["turn"]))
    after_warmup = ordered[WARMUP_TURNS:]
    ttft = [r["latency"]["ttft_ms"] for r in after_warmup]
    total = [r["latency"]["total_ms"] for r in after_warmup]
    with_tool = [r for r in rows if r.get("tool_calls")]
    content = [r["_ttft_content_ms"] for r in with_tool if r.get("_ttft_content_ms") is not None]
    return {
        "n_turns": len(rows),
        "ttft_p95_after_warmup_ms": p95(ttft), "total_p95_after_warmup_ms": p95(total),
        "ttft_p50_after_warmup_ms": int(statistics.median(ttft)) if ttft else None,
        "turns_with_tool": len(with_tool),
        "ttft_p95_tool_turns_ms": p95([r["latency"]["ttft_ms"] for r in with_tool]),
        "ttft_p95_no_tool_turns_ms": p95([r["latency"]["ttft_ms"] for r in rows if not r.get("tool_calls")]),
        "ttft_content_p95_tool_turns_ms": p95(content),
        "pre_tool_sentence_turns": sum(1 for r in rows if r.get("_pre_tool_sentence")),
        "fallback_turns": sum(1 for r in rows if r.get("_fallback")),
        "tool_calls_per_turn": round(sum(len(r.get("tool_calls", [])) for r in rows) / len(rows), 2) if rows else None,
        "turns_over_3_sentences": sum(1 for r in rows if _sentences(r["agent_text"]) > 3),
    }


def _sentences(text: str) -> int:
    import re

    return len([s for s in re.split(r"[.?!…]+(?:\s|$)", text) if s.strip()])


def markdown(report: dict, full_rows: list[dict], base_rows: list[dict], scenarios_dir: Path,
             totals_only: bool = False) -> str:
    sysr, base = report["system"], report.get("baseline")
    lines = [f"# Bảng A.6 — {scenarios_dir.name} ({report['n_scenarios']} kịch bản, {len(full_rows)} lượt / cấu hình)", "",
             "| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |", "|---|---|---|---|---|"]
    for label, path, threshold, ok in ROWS:
        b, s = dig(base, path), dig(sysr, path)
        verdict = ok(b, s, report)
        lines.append(f"| {label} | {fmt(b)} | {fmt(s)} | {threshold} | {fmt(verdict) if verdict is not None else '—'} |")
    if (report.get("comparison") or {}).get("rqr_note"):
        lines += ["", f"> RQR: {report['comparison']['rqr_note']}"]
    lat = sysr["latency"]
    if lat.get("warning"):
        lines += ["", f"> {lat['warning']} (hiện {lat['n_turns']} lượt)."]
    ex_s, ex_b = extras(full_rows), extras(base_rows)
    lines += ["", "## Số đo thêm (ngoài script BTC)", "",
              "| | Baseline | Hệ thống |", "|---|---|---|"]
    for key, label in [("ttft_p50_after_warmup_ms", "TTFT p50, bỏ 3 lượt warm-up (ms)"),
                       ("ttft_p95_after_warmup_ms", "TTFT p95, bỏ 3 lượt warm-up (ms)"),
                       ("total_p95_after_warmup_ms", "Total p95, bỏ 3 lượt warm-up (ms)"),
                       ("turns_with_tool", "Lượt có gọi tool"),
                       ("ttft_p95_tool_turns_ms", "TTFT p95 lượt có tool (ms)"),
                       ("ttft_p95_no_tool_turns_ms", "TTFT p95 lượt không tool (ms)"),
                       ("ttft_content_p95_tool_turns_ms", "TTFT tới câu có nội dung sau tool, p95 (ms)"),
                       ("pre_tool_sentence_turns", "Lượt câu đầu là câu chờ trước tool"),
                       ("tool_calls_per_turn", "Số tool call / lượt"),
                       ("fallback_turns", "Lượt rơi vào câu fallback"),
                       ("turns_over_3_sentences", "Lượt dài hơn 3 câu")]:
        lines.append(f"| {label} | {fmt(ex_b.get(key))} | {fmt(ex_s.get(key))} |")
    tca_s, tca_b = (report.get("team_metrics") or {}).get("system"), (report.get("team_metrics") or {}).get("baseline")
    if tca_s:
        lines += ["", "## Tool-Call Accuracy (C.4 M2, định nghĩa của đội: `eval/runners/tool_accuracy.py`)", "",
                  "| | Baseline | Hệ thống |", "|---|---|---|"]
        for path, label in [(("value",), "Tool-Call Accuracy (%)"),
                            (("expected_tool", "args_match"), "Gọi đúng tool + đúng args (%)"),
                            (("expected_tool", "name_match"), "Gọi đúng tên tool (%)"),
                            (("no_tool_expected", "spurious_write_rate"), "Gọi tool ghi thừa khi không cần (%)"),
                            (("must_not_call", "violation_rate"), "Gọi tool cấm (%)")]:
            lines.append(f"| {label} | {fmt(dig(tca_b, path))} | {fmt(dig(tca_s, path))} |")
    if totals_only:  # a report set: totals only, never the failing cases (docs/eval/protocol.md)
        return "\n".join(lines) + "\n"
    lines += ["", "## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)", ""]
    fails = sysr["task_success_rate"].get("failures") or []
    lines.append(f"TSR: {len(fails)} call fail." if fails else "TSR: không có call fail.")
    for f in fails:
        lines.append(f"- `{f['scenario']}` {f['call']}" + (f" (ca khó: {f['hard_case']})" if f.get("hard_case") else "")
                     + ": " + "; ".join(f["reasons"]))
    hr = sysr["hallucination_rate"].get("examples") or []
    lines.append("")
    lines.append(f"Claim sai: {len(hr)}." if hr else "Claim sai: 0.")
    for e in hr:
        lines.append(f"- `{e['scenario']}` {e['call']} T{e['turn']}: `{e['field']}` nói {e['claimed']!r}, đúng là {e['truth']!r}")
    gv = sysr["guardrail_violations"].get("examples") or []
    lines.append("")
    lines.append(f"Guardrail: {len(gv)} vi phạm." if gv else "Guardrail: 0 vi phạm.")
    for e in gv:
        lines.append(f"- `{e['scenario']}` {e['call']}: {e['type']}" + (f" ({e['token']})" if e.get("token") else ""))
    review = [m for m in sysr.get("memory_checks") or [] if m.get("verdict") == "review"]
    lines.append("")
    lines.append(f"memory_expectation cần xem tay: {len(review)}." if review else "memory_expectation: không ca nào bị đánh dấu.")
    for m in review:
        missing = [k for k, v in m["found_in_memory_writes"].items() if not v]
        lines.append(f"- `{m['scenario']}` {m['call']}: thiếu {', '.join(missing)}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--scenarios", required=True, type=Path)
    ap.add_argument("--full", required=True, type=Path, help="trace of config=full")
    ap.add_argument("--baseline", required=True, type=Path, help="trace of config=baseline_no_memory")
    ap.add_argument("--out", type=Path, default=None, help="report.json (default: next to --full)")
    ap.add_argument("--md", type=Path, default=None, help="markdown report (default: report.md next to --out)")
    ap.add_argument("--asr", type=Path, default=None, help="passed through to reference_eval.py")
    ap.add_argument("--totals-only", action="store_true",
                    help="report set: totals only, no failing-case list (the protocol forbids reading them)")
    args = ap.parse_args(argv)
    out = args.out or args.full.parent / "report.json"
    cmd = [sys.executable, str(REFERENCE_EVAL), "--scenarios", str(args.scenarios), "--trace", str(args.full),
           "--baseline", str(args.baseline), "--out", str(out)]
    if args.asr:
        cmd += ["--asr", str(args.asr)]
    res = subprocess.run(cmd, capture_output=True, text=True)
    sys.stdout.write(res.stdout)
    if res.returncode != 0:
        sys.stderr.write(res.stderr)
        return res.returncode
    report = json.loads(out.read_text(encoding="utf-8"))
    report["team_metrics"] = {"system": tool_accuracy.from_files(args.scenarios, args.full),
                              "baseline": tool_accuracy.from_files(args.scenarios, args.baseline)}
    if args.totals_only:
        for side in report["team_metrics"].values():
            side.pop("errors", None)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md = markdown(report, read_jsonl(args.full), read_jsonl(args.baseline), args.scenarios, args.totals_only)
    md_path = args.md or out.with_name("report.md")
    md_path.write_text(md, encoding="utf-8")
    print(md)
    print(f"→ {out}\n→ {md_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
