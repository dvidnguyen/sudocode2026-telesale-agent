"""Dev gate: score a run with BTC's `reference_eval.py` and check it against thresholds.

    python -m eval.runners.gate eval/runs/<dir>            # full.jsonl [+ baseline_no_memory.jsonl] in that folder
    python -m eval.runners.gate eval/runs/<dir> --scenarios eval/testsets/dev --latency-run eval/runs/<seq-dir>

Thresholds (dev, one notch stricter than the M1 sheet so test v1 keeps a margin):
TSR ≥ 90 %, RQR ≤ 10 % and ≥ 40 % below the no-memory baseline (when a baseline trace is there), CCR ≥ 70 %,
HR price & promo ≤ 2 %, HR all ≤ 5 %, guardrail violations 0, TTFT p95 ≤ 3 s and total p95 ≤ 8 s (latency is read
from `--latency-run` when given: a run made with `--parallel 1`, since concurrent runs inflate it).
Exit code 1 when any check fails. Writes gate.json next to the traces.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from eval.runners.trace import read_jsonl

REPO = Path(__file__).resolve().parents[2]
REFERENCE_EVAL = REPO / "BTC-Data-Vong1-TEAMS" / "eval" / "reference_eval.py"
THRESHOLDS = {
    "tsr_min": 90.0, "rqr_max": 10.0, "rqr_reduction_min": 40.0, "ccr_min": 70.0, "hr_price_max": 2.0, "hr_all_max": 5.0,
    "guardrail_max": 0, "ttft_p95_max_ms": 3000, "total_p95_max_ms": 8000,
}


def score(scenarios: Path, trace: Path) -> dict:
    out = trace.with_suffix(".report.json")
    subprocess.run([sys.executable, str(REFERENCE_EVAL), "--scenarios", str(scenarios), "--trace", str(trace), "--out", str(out)],
                   check=True, capture_output=True)
    return json.loads(out.read_text(encoding="utf-8"))["system"]


def p95(xs: list[int]) -> int | None:
    if not xs:
        return None
    xs = sorted(xs)
    return int(xs[min(len(xs) - 1, int(round(0.95 * len(xs) + 0.5)) - 1)])


def latency(rows: list[dict]) -> dict:
    ttft = [r["latency"]["ttft_ms"] for r in rows if r.get("latency", {}).get("ttft_ms") is not None]
    total = [r["latency"]["total_ms"] for r in rows if r.get("latency", {}).get("total_ms") is not None]
    return {"ttft_p95_ms": p95(ttft), "total_p95_ms": p95(total), "n_turns": len(rows)}


def check(system: dict, baseline: dict | None, lat: dict, t: dict = THRESHOLDS) -> list[tuple[str, bool, str]]:
    tsr, rqr, ccr, hr, g = (system["task_success_rate"], system["repeat_question_rate"], system["context_carryover_rate"],
                            system["hallucination_rate"], system["guardrail_violations"])
    out = [
        ("TSR ≥ %.0f %%" % t["tsr_min"], (tsr["value"] or 0) >= t["tsr_min"], f"{tsr['value']} ({tsr['passed']}/{tsr['total']})"),
        ("RQR ≤ %.0f %%" % t["rqr_max"], (rqr["value"] or 0) <= t["rqr_max"], f"{rqr['value']} ({rqr['redundant']}/{rqr['total_questions']})"),
        ("CCR ≥ %.0f %%" % t["ccr_min"], (ccr["value"] or 0) >= t["ccr_min"], f"{ccr['value']} ({ccr['used']}/{ccr['required']})"),
        ("HR price&promo ≤ %.0f %%" % t["hr_price_max"], (hr["price_promo_only"]["value"] or 0) <= t["hr_price_max"],
         f"{hr['price_promo_only']['value']} ({hr['price_promo_only']['wrong']}/{hr['price_promo_only']['total']})"),
        ("HR all ≤ %.0f %%" % t["hr_all_max"], (hr["value"] or 0) <= t["hr_all_max"], f"{hr['value']} ({hr['wrong']}/{hr['total_claims']})"),
        ("guardrail = 0", g["total"] <= t["guardrail_max"], f"{g['total']} {g['by_type']}"),
    ]
    if baseline is not None:
        b = baseline["repeat_question_rate"]["value"] or 0
        red = round(100 * (b - (rqr["value"] or 0)) / b, 1) if b else None
        out.append(("RQR reduction ≥ %.0f %%" % t["rqr_reduction_min"], red is not None and red >= t["rqr_reduction_min"],
                    f"{red} (baseline {b} → {rqr['value']})"))
    if lat.get("ttft_p95_ms") is not None:
        out.append(("TTFT p95 ≤ %d ms" % t["ttft_p95_max_ms"], lat["ttft_p95_ms"] <= t["ttft_p95_max_ms"], f"{lat['ttft_p95_ms']} ms (n={lat['n_turns']})"))
        out.append(("total p95 ≤ %d ms" % t["total_p95_max_ms"], lat["total_p95_ms"] <= t["total_p95_max_ms"], f"{lat['total_p95_ms']} ms"))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--scenarios", type=Path, default=REPO / "eval" / "testsets" / "public")
    ap.add_argument("--latency-run", type=Path, default=None, help="folder of a sequential run to read latency from")
    args = ap.parse_args(argv)
    full = args.run_dir / "full.jsonl"
    base = args.run_dir / "baseline_no_memory.jsonl"
    system = score(args.scenarios, full)
    baseline = score(args.scenarios, base) if base.exists() else None
    lat_rows = read_jsonl((args.latency_run or args.run_dir) / "full.jsonl")
    lat = latency(lat_rows)
    results = check(system, baseline, lat)
    width = max(len(r[0]) for r in results)
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name:<{width}}  {detail}")
    failed = [r[0] for r in results if not r[1]]
    print(f"\n{'ALL PASS' if not failed else 'FAILED: ' + ', '.join(failed)}  ({args.run_dir})")
    fails = {"tsr": system["task_success_rate"].get("failures", []), "rqr": system["repeat_question_rate"].get("examples", []),
             "hr": system["hallucination_rate"].get("examples", []), "guardrail": system["guardrail_violations"].get("examples", [])}
    (args.run_dir / "gate.json").write_text(json.dumps({"thresholds": THRESHOLDS, "checks": results, "latency": lat, "failures": fails},
                                                       ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
