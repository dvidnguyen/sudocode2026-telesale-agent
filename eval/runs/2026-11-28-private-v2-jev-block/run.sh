#!/usr/bin/env bash
# private_v2, Jev verify "on" (blocking): full + baseline_no_memory, --parallel 1, then score.
# Usage: run.sh [pid of an already running "full" run to wait for]
set -uo pipefail
cd "$(dirname "$0")/../../.."
R=eval/runs/2026-11-28-private-v2-jev-block
S=eval/testsets/private_v2
one() {  # <config> <name>
  echo "== $2 $(date)"
  HARNESS_RUNTIME=config/runtime.json .venv/bin/python -X faulthandler run_eval.py --scenarios $S --config $1 --parallel 1 \
    --run-id 20261128-jevon --out $R/$2.jsonl > $R/$2.stdout 2>&1 || echo "FAILED $2"
}
if [ $# -gt 0 ]; then
  while kill -0 "$1" 2>/dev/null; do sleep 15; done
else
  one full full-on
fi
one baseline_no_memory baseline-on
.venv/bin/python -m eval.runners.score --scenarios $S --full $R/full-on.jsonl --baseline $R/baseline-on.jsonl \
  --out $R/report-on.json --md $R/report-on.md > $R/score-on.log 2>&1 || echo "FAILED score"
.venv/bin/python -m eval.runners.cost $R/full-on.jsonl --price-in 0.40 --price-out 1.60 --price-cached 0.10 \
  --role-price decider=0.15,0.60,0.075 --role-price observer=0.15,0.60,0.075 --role-price extractor=0.15,0.60,0.075 \
  --md $R/cost.md > $R/cost.log 2>&1 || echo "FAILED cost"
echo "== done $(date)"
