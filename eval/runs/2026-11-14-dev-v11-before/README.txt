Dev (32 scenarios) with BTC label rules v1.1 (eval/testsets/dev: schedule.callback at the stated hour, payment the customer said).
Code: main 7916b2a (git worktree ../cc-before), full config only, openai/gpt-4.1-mini, temperature 0, RAG sparse_colbert, --parallel 4 (latency for reference only).
Score: python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios eval/testsets/dev --trace full.jsonl --out report.json
