#!/bin/zsh
# Round B only (round A already finished): C5 lessons-set1, score, then the rollback gate.
# Needs the same code as round A (commit 88715b0) and docker services up.
cd /Users/mac/Personal/vibing/sudocode2026/callcenter-agent-data
RUN=eval/runs/2026-11-25-private-v2-all-on
S=eval/testsets/private_v2
export HARNESS_OBSERVER_PROVIDER=openai HARNESS_JUDGE=on HARNESS_JUDGE_VERIFY=on HARNESS_JUDGE_APPROVE=on
PY=.venv/bin/python
rm -f $RUN/full-lessons.jsonl $RUN/full-lessons.jsonl.log $RUN/full-lessons.log
HARNESS_LESSONS=eval/runs/2026-11-25-c5-reflection/lessons-set1.json $PY run_eval.py --scenarios $S --config full --parallel 1 --run-id allon-lessons --out $RUN/full-lessons.jsonl > $RUN/full-lessons.log 2>&1
$PY -m eval.runners.score --scenarios $S --full $RUN/full-lessons.jsonl --baseline $RUN/baseline.jsonl --out $RUN/report-lessons.json --md $RUN/report-lessons.md > $RUN/score-lessons.log 2>&1
$PY -m core.backoffice.improve.reflection gate --before $RUN/report.json --after $RUN/report-lessons.json > $RUN/gate.log 2>&1
echo "ALL done" > $RUN/done
