Official round 0 on the frozen test set v1 (30 scenarios, approved 30/30 on 2026-11-11, build_from_dev --check OK).
Code: main 5162141. Model: openai/gpt-4.1-mini, reasoning none, HARNESS_AGENT_TEMPERATURE 0 (default), for both configs.
RAG: sparse_colbert. Both configs --parallel 1 (latency per BTC rule). Customer turns are scripted from the scenario files (no simulator).
Commands:
  python run_eval.py --scenarios eval/testsets/test_v1 --config full --out eval/runs/2026-11-12-test-v1-round0/full.jsonl --run-id test-v1-round0 --parallel 1
  python run_eval.py --scenarios eval/testsets/test_v1 --config baseline_no_memory --out eval/runs/2026-11-12-test-v1-round0/baseline_no_memory.jsonl --run-id test-v1-round0 --parallel 1
  python -m eval.runners.score --scenarios eval/testsets/test_v1 --full eval/runs/2026-11-12-test-v1-round0/full.jsonl --baseline eval/runs/2026-11-12-test-v1-round0/baseline_no_memory.jsonl
  python -m eval.runners.gate eval/runs/2026-11-12-test-v1-round0 --scenarios eval/testsets/test_v1
Note: status.txt line 'full exit 127' is a first attempt that never started (pg_isready not installed, the chain stopped before run_eval). Baseline ran first, then full (second 'full exit 0'). Both: 455 turns, 0 crashes, RAG on.
