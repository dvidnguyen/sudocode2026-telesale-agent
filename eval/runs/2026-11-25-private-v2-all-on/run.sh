#!/bin/zsh
# Final all-on check on private_v2: Jev verify+approve on, OpenAI observer, RAG via MCP, memory on.
# Round A = no lessons, round B = C5 lessons-set1, then the C5 rollback gate.
cd /Users/mac/Personal/vibing/sudocode2026/callcenter-agent-data
RUN=eval/runs/2026-11-25-private-v2-all-on
S=eval/testsets/private_v2
export HARNESS_OBSERVER_PROVIDER=openai HARNESS_JUDGE=on HARNESS_JUDGE_VERIFY=on HARNESS_JUDGE_APPROVE=on
PY=.venv/bin/python
$PY run_eval.py --scenarios $S --config full --parallel 1 --run-id allon --out $RUN/full.jsonl > $RUN/full.log 2>&1
$PY run_eval.py --scenarios $S --config baseline_no_memory --parallel 1 --run-id allon --out $RUN/baseline.jsonl > $RUN/baseline.log 2>&1
$PY -m eval.runners.score --scenarios $S --full $RUN/full.jsonl --baseline $RUN/baseline.jsonl --out $RUN/report.json --md $RUN/report.md > $RUN/score.log 2>&1
echo "A done" > $RUN/done
HARNESS_LESSONS=eval/runs/2026-11-25-c5-reflection/lessons-set1.json $PY run_eval.py --scenarios $S --config full --parallel 1 --run-id allon-lessons --out $RUN/full-lessons.jsonl > $RUN/full-lessons.log 2>&1
$PY -m eval.runners.score --scenarios $S --full $RUN/full-lessons.jsonl --baseline $RUN/baseline.jsonl --out $RUN/report-lessons.json --md $RUN/report-lessons.md > $RUN/score-lessons.log 2>&1
$PY -m core.backoffice.improve.reflection gate --before $RUN/report.json --after $RUN/report-lessons.json > $RUN/gate.log 2>&1
echo "ALL done" > $RUN/done
