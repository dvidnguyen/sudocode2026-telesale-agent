"""Run the judge calibration cases through Jev and compare with the expected decision.

    .venv/bin/python eval/runners/run_judge_cases.py [--cases path] [--json out]

Default: both files in eval/judge/ (`verify_cases.json`: expected findings; `approve_cases.json`, `"checkpoint":
"approve"`: expected approved / refused per tool). Needs TYPESAFE_API_KEY. Prints one line per case with the
probabilities that matter and PASS / FAIL on the decision table; exits 1 when any case fails. Re-run after any
change to core/agent/judge/questions.py.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from config.env import load_env_file  # noqa: E402

load_env_file(ROOT / ".env")

from core.agent.judge import Judge  # noqa: E402
from core.agent.judge.questions import VERSION  # noqa: E402

KEYS = ("claims_availability", "availability_in_evidence", "compat_claim", "compat_in_evidence", "medical_opinion", "promise", "contradicts",
        "policy_number_claim", "policy_number_in_evidence")
DEFAULT_FILES = (ROOT / "eval" / "judge" / "verify_cases.json", ROOT / "eval" / "judge" / "approve_cases.json")


async def run_file(path: Path, judge: Judge, rows: list) -> tuple[int, int]:
    """(cases, failed) of one file; appends a result row per case."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    cases, checkpoint, failed = doc["cases"], doc.get("checkpoint", "verify"), 0
    print(f"-- {path.name} ({checkpoint}) · questions {VERSION} · model {judge.model} · {len(cases)} cases")
    for c in cases:
        if checkpoint == "approve":
            out = await judge.approve(c["state"], c["tool"])
        else:
            out = await judge.verify(c["state"])
        if out.get("error"):
            print(f"ERROR {c['name']}: {out['error']}")
            failed += 1
            continue
        a = out["answers"]
        if checkpoint == "approve":
            found = "approved" if out["decision"]["approved"] else "refused"
            ok = found == c["expect"]
            probs = " ".join(f"{k}={v:.2f}" for k, v in a.items() if isinstance(v, (int, float)))
            print(f"{'PASS' if ok else 'FAIL'} {c['name'][:52]:<52} {probs} → {found} (expect {c['expect']}) {out['ms']} ms")
        else:
            found = out["decision"]["findings"]
            ok = sorted(found) == sorted(c["expect"])
            probs = " ".join(f"{k.split('_')[0][:5]}{'E' if k.endswith('evidence') else ''}={a.get(k, 0):.2f}" for k in KEYS)
            print(f"{'PASS' if ok else 'FAIL'} {c['name'][:52]:<52} {probs} risk={out['decision']['risk']} → {found or '-'} (expect {c['expect'] or '-'}) {out['ms']} ms")
        failed += not ok
        rows.append({"file": path.name, "name": c["name"], "expect": c["expect"], "found": found, "answers": a, "ms": out["ms"], "ok": ok})
    return len(cases), failed


async def amain(args: argparse.Namespace) -> int:
    judge = Judge(mode="shadow")
    rows, total, failed = [], 0, 0
    for path in ([Path(args.cases)] if args.cases else DEFAULT_FILES):
        n, f = await run_file(path, judge, rows)
        total, failed = total + n, failed + f
    if args.json:
        Path(args.json).write_text(json.dumps({"version": VERSION, "model": judge.model, "cases": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"== {total - failed}/{total} pass")
    return 1 if failed else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cases", default="", help="one cases file; default: verify_cases.json then approve_cases.json")
    ap.add_argument("--json", default="", help="write results here")
    return asyncio.run(amain(ap.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
