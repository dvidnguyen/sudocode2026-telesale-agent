# Harness verification — 2026-10-23

## Environment

Windows 11, Python 3.13.5, local `.venv`. Dependencies resolved in `uv.lock`.
LangGraph 1.2.16, langchain-google-genai 4.4.2, MCP SDK 1.30.0.
Memory and RAG are mocks. Commerce tools run through real MCP stdio processes.

## Automated verification

Command: `$env:PYTHONUTF8='1'; .venv/Scripts/python.exe -m pytest -q`.

38 tests passed, including 128 subtests from the pre-existing simulator suite.
The UTF-8 environment is necessary for existing simulator tests that read UTF-8 files using the Windows default encoding.
New tests exercise normalization, claim/question extraction, PII in trace/checkpoint/HTTP validation,
cross-channel and baseline memory, shared phone ambiguity, real MCP transport,
inventory dates, invalid arguments, confirmation before creating an order,
request idempotency, output repair/fallback, provider errors, deadline/tool limits,
handoff, callback, API JSON and guarded SSE delivery.

`uv pip check` reported compatible dependencies. BTC schemas and reference tool/evaluator files were not edited.

## Final live Gemini smoke

Model: `gemini-3.1-flash-lite`, temperature 0.3, max tokens 1200.
The default alias `gemini-flash-latest` returned 503/timeouts during initial preflight;
the explicit model above completed both preflight and a real harness/tool call.

Input: `Giá SKU-AP-X bao nhiêu?`

- Called `pricing.get_quote` for `SKU-AP-X` through MCP.
- Answer quoted 4,890,000 VND and returned status `ok`.
- Output guardrail passed; no diagnostic errors.
- Buffered TTFT/total: **17,562 ms**.
- Provider first-content chunk: **15,404 ms**, diagnostic only.
- Call Brief: **2 ms**.

Artifacts: `outputs/final-gemini-smoke/trace.jsonl` and `diagnostics.jsonl` (local ignored outputs).
This successful smoke **does not meet** the M1 latency targets. No production latency claim is made.

## Public-scenario runs

Both full and baseline consumed all 7 public scenarios, **39 turns per configuration**.
The unchanged BTC evaluator successfully consumed their trace files.

| Run | Full | Baseline | Meaning |
|---|---:|---:|---|
| Offline fake LLM | 39 turns | 39 turns | Verifies wiring/schema/runner only; not model quality |
| Initial Gemini run | 39 turns, 36 fallbacks | 39 turns, 35 fallbacks | Dominated by provider rate limits/timeouts |

Initial Gemini diagnostics recorded 32 and 33 rate-limit errors respectively.
The initial run also exposed a repair-loop bug when the repair provider failed; that bug was fixed
and a regression test now checks bounded termination. Those initial artifacts predate the final fixes.

The BTC evaluator reported TSR 0% for the initial Gemini run. Its HR was undefined because no eligible
price/promo claims were scored in the relevant evaluated calls. This is **not evidence of low hallucination**.
RQR/CCR and latency from a run dominated by fallbacks cannot substantiate a quality improvement.
The run had only 39 turns, below BTC's minimum of 100 for meaningful p95.

Local artifacts:

- `outputs/eval-gemini/{full,baseline}.jsonl`, `report.json` — initial quota-limited Gemini run.
- `outputs/final-offline/{full,baseline}.jsonl`, `report.json` — offline plumbing run.

For the next quality measurement: run full and baseline sequentially with a sufficiently provisioned key,
use the same model/parameters and test set, respect provider quotas, and manually spot-check claim/question extraction.
The runbook documents `--turn-delay` and the remaining mock/guardrail limitations.
