"""Reviewed `verify:block` tickets → Jev calibration cases (eval/judge/verify_cases.json).

    python -m eval.runners.judge_cases_from_issues [--issues logs/c5_issues.jsonl] [--cases eval/judge/verify_cases.json]

A person reviews each ticket first: `review.decision` = "jev_right" (the block was correct → the case expects the
findings) or "jev_wrong" (→ the case expects no finding). Unreviewed tickets are skipped. Jev is not trained: after
adding cases, change a question or threshold if needed, bump `VERSION` and run `eval/runners/run_judge_cases.py`.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def cases_from(issues: list[dict], existing: set[str]) -> list[dict]:
    """New calibration cases for reviewed tickets whose name is not in `existing`."""
    out = []
    for t in issues:
        decision = (t.get("review") or {}).get("decision")
        state = (t.get("evidence") or {}).get("judge_state")
        name = f"C5 {t.get('id')}"
        if t.get("source") != "verify:block" or decision not in ("jev_right", "jev_wrong") or not state or name in existing:
            continue
        expect = t["evidence"]["findings"] if decision == "jev_right" else []
        out.append({"name": name, "expect": expect, "state": state})
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--issues", type=Path, default=ROOT / "logs" / "c5_issues.jsonl")
    parser.add_argument("--cases", type=Path, default=ROOT / "eval" / "judge" / "verify_cases.json")
    args = parser.parse_args()
    lines = args.issues.read_text(encoding="utf-8").splitlines() if args.issues.exists() else []
    data = json.loads(args.cases.read_text(encoding="utf-8"))
    new = cases_from([json.loads(x) for x in lines if x.strip()], {c["name"] for c in data["cases"]})
    data["cases"] += new
    if new:
        args.cases.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(new)} case(s) added to {args.cases}")


if __name__ == "__main__":
    main()
