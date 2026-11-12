Full dev set (eval/testsets/dev, 32 scenarios) after fixes E4, E6, E8, E13 (branch fix/c2-order-flow 931d1f6, playbook 2026-11-12.3).
Both configs: openai/gpt-4.1-mini, reasoning none, temperature 0, RAG sparse_colbert.
baseline_no_memory: --parallel 2 (run first). full: --parallel 1 (latency per BTC rule), run after baseline.
Before (same model): eval/runs/2026-11-12-dev-router/full.jsonl (main 5162141, parallel 2; latency in -seq, 8 scenarios).
Not fixed yet: E1-E3 (router / over-escalation), E5, E7, E9-E12, E14.
