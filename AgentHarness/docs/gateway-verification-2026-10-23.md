# Gateway and folder migration verification — 2026-10-23

- Harness implementation, internal contracts, mocks, tests and docs moved under `AgentHarness/`.
- BTC data, simulator and original shared BTC schema copies remain in their original locations.
- Root `run_eval.py` is a compatibility shim; console scripts point into the new package.
- Added `ChatOpenAI` Chat Completions adapter, explicit provider `openai` and isolated `HARNESS_OPENAI_*` settings.
- Local config reads `AgentHarness/.env`, then root `.env`; process environment takes precedence.
- No CLI installation scripts were used. The gateway is called through its configured API endpoint.

## Tests

41 tests passed, including 128 existing simulator subtests. New provider tests use HTTPX MockTransport
to verify endpoint, authentication, model selection, streaming text and function-call parsing without a network call.
The adapter never falls back to the simulator's `OPENAI_API_KEY`.

## Live smoke

Endpoint: `https://api.xah.io/v1`, route `/chat/completions`.
Gateway model alias: `tiemhoahisi/gpt-5.6-terra-cheap` (underlying model identity is not independently verified).

Preflight succeeded. Input `Giá SKU-AP-X bao nhiêu?`:

- Called `pricing.get_quote` and `catalog.search` through local MCP commerce server.
- Quoted 4,890,000 VND and returned status `ok`.
- Guardrail requested one rewrite, then passed; diagnostics contained no errors.
- Buffered TTFT/total: 16,661 ms. This does not meet M1 latency targets and is only one sample.
- Sanitized artifacts: `outputs/xah-harness-smoke/{trace,diagnostics}.jsonl`.

Providers are selected explicitly. No automatic cross-provider fallback is used during evaluation.
