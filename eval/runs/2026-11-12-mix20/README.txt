Check of the fixes E1-E4, E6, E8, E13 on 20 scenarios, both configs (branch fix/order-flow-test-v1 3395dee, includes PR #30).
test_v1 (10): hard J051 J056 J061 J054 J058; normal J040 J044 J047 J049 J003.
dev (10): J023 J038 J045 J013 J031 J041 J018 J006 J004 J042.
Chosen to cover the fixed errors plus a few controls; biased toward earlier failures, not a representative sample.
gpt-4.1-mini, temperature 0, RAG sparse_colbert. full and baseline run at the same time, --parallel 2 each: latency is indicative only.
Before: same scenarios in eval/runs/2026-11-12-test-v1-round0 (test, main 5162141) and eval/runs/2026-11-12-dev-after (dev, 931d1f6).
Scenario files: copies of eval/testsets/test_v1 and eval/testsets/dev (unchanged).
