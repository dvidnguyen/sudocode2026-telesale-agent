"""Run the verify calibration cases (eval/judge/verify_cases.json) through Jev and compare with the expected findings.

    .venv/bin/python eval/runners/run_judge_cases.py [--cases path] [--json out]

Needs TYPESAFE_API_KEY. Prints one line per case with the probabilities that matter and PASS / FAIL on the
decision table; exits 1 when any case fails. Re-run after any change to core/loop/judge/questions.py.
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

from core.loop.judge import Judge  # noqa: E402
from core.loop.judge.questions import VERSION  # noqa: E402

KEYS = ("claims_availability", "availability_in_evidence", "compat_claim", "compat_in_evidence", "medical_opinion", "promise", "contradicts")


async def amain(args: argparse.Namespace) -> int:
    cases = json.loads(Path(args.cases).read_text(encoding="utf-8"))["cases"]
    judge = Judge(mode="shadow")
    rows, failed = [], 0
    print(f"questions {VERSION} · model {judge.model} · {len(cases)} cases")
    for c in cases:
        out = await judge.verify(c["state"])
        if out.get("error"):
            print(f"ERROR {c['name']}: {out['error']}")
            failed += 1
            continue
        a, found = out["answers"], out["decision"]["findings"]
        ok = sorted(found) == sorted(c["expect"])
        failed += not ok
        probs = " ".join(f"{k.split('_')[0][:5]}{'E' if k.endswith('evidence') else ''}={a.get(k, 0):.2f}" for k in KEYS)
        print(f"{'PASS' if ok else 'FAIL'} {c['name'][:52]:<52} {probs} risk={out['decision']['risk']} → {found or '-'} (expect {c['expect'] or '-'}) {out['ms']} ms")
        rows.append({"name": c["name"], "expect": c["expect"], "found": found, "answers": a, "ms": out["ms"], "ok": ok})
    if args.json:
        Path(args.json).write_text(json.dumps({"version": VERSION, "model": judge.model, "cases": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"== {len(cases) - failed}/{len(cases)} pass")
    return 1 if failed else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cases", default=str(ROOT / "eval" / "judge" / "verify_cases.json"))
    ap.add_argument("--json", default="", help="write results here")
    return asyncio.run(amain(ap.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
