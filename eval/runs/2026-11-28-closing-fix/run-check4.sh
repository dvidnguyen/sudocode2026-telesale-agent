#!/bin/zsh
# Check the fixes F1–F8 on the 9 scenarios they target, full system config (same as the 02:04 full run).
cd /Users/mac/Personal/vibing/sudocode2026/closing-fix-wt
export PYTHONPATH=. HARNESS_RUNTIME=config/runtime.json
unset HARNESS_LESSONS HARNESS_JUDGE HARNESS_OBSERVER_PROVIDER HARNESS_OBSERVER_MODEL
date
/Users/mac/Personal/vibing/sudocode2026/callcenter-agent-data/.venv/bin/python run_eval.py --scenarios eval/testsets/private_v2 \
  --only J049,J062,J136,J140 --config full --parallel 1 --run-id 20261128-check4 \
  --out eval/runs/2026-11-28-closing-fix/check4.jsonl > eval/runs/2026-11-28-closing-fix/check4.stdout 2>&1
date; echo CHECK4_DONE
