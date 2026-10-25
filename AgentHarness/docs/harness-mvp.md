# Harness MVP — Huy

All harness code, mocks, contracts, tests and documentation now live under `AgentHarness/`.
See [README](../README.md) for the folder map and the OpenAI-compatible gateway setup.

## Setup (PowerShell)

Run from the repository root. Python 3.13 is the verified environment.

```powershell
uv venv --python 3.13 .venv
uv pip install --python .venv/Scripts/python.exe -e '.[dev]'
$env:PYTHONUTF8='1'
.venv/Scripts/python.exe -m pytest -q
```

Keep a Gemini key in local `AgentHarness/.env` as `GEMINI_API_KEY` or `GeminiKey`. Never print it.
The existing root `.env` remains a fallback. Process environment takes precedence over both files.
`GEMINI_API_KEY` takes precedence. Model is configurable with `GEMINI_MODEL`;
default is `gemini-flash-latest`. On 2026-10-23 that alias returned 503/timeouts;
`gemini-3.1-flash-lite` succeeded in a smoke test. Use a model available to your key.

```powershell
$env:GEMINI_MODEL='gemini-3.1-flash-lite'
.venv/Scripts/python.exe -m AgentHarness.apps.cli --provider gemini --preflight
.venv/Scripts/python.exe -m AgentHarness.apps.cli --provider fake --text 'Giá SKU-AP-X bao nhiêu?'
.venv/Scripts/python.exe -m AgentHarness.apps.cli --provider gemini
```

The CLI calls BTC functions through local LangChain StructuredTools and uses a service-scoped memory mock. No MCP subprocess is started. Fake mode makes no provider request.
Default customer for the CLI is a public BTC fixture. Use `--identity`, `--channel`, `--date`,
`--session`, `--config`, `--out-dir` to change context. `/quit` closes an interactive session.

## HTTP

```powershell
$env:HARNESS_PROVIDER='gemini'  # fake works without a key
.venv/Scripts/python.exe -m AgentHarness.apps.api.main
```

Backend binds localhost:8000. OpenAPI: `/docs`. API has no auth and is intended only for local MVP use.

```powershell
$body = @{
  request_id='demo-1'; session_id='demo-session'; channel='hotline'
  channel_identity='0984726714'; call_date='2026-10-15'
  text='Phòng 25m2, ngân sách 5tr. Giá SKU-AP-X bao nhiêu?'; config='full'
} | ConvertTo-Json
Invoke-RestMethod http://127.0.0.1:8000/v1/chat -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body))
```

`POST /v1/chat/stream` accepts the same body and emits SSE `stage`, `brief`, `answer`, `done` or `error`.
`POST /v1/sessions/{id}/end` closes a session. `/health` never calls Gemini.
Keep session identity and config fixed. A new channel uses a new session and the same CRM customer.
Replay the same request ID and body to receive the cached result; conflicting reuse returns 409.
Session binding, locks, checkpoints, idempotency and memory all reset at process restart.

## Evaluate

```powershell
.venv/Scripts/python.exe run_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --config full --provider fake --out outputs/offline/full.jsonl
.venv/Scripts/python.exe run_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --config baseline_no_memory --provider fake --out outputs/offline/baseline.jsonl
.venv/Scripts/python.exe BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --trace outputs/offline/full.jsonl --baseline outputs/offline/baseline.jsonl --out outputs/offline/report.json
```

Change provider to `gemini` for live evaluation; run configurations **sequentially** with a quota-limited key.
Use `--provider openai` for the gateway configured by `HARNESS_OPENAI_BASE_URL`,
`HARNESS_OPENAI_MODEL` and `HARNESS_OPENAI_API_KEY`. No Codex/CLI installer is required.
Use `--turn-delay 15` (or longer for your quota) and `--limit 1` for a small smoke test.
Runner refuses to overwrite existing output. Pick a new output path for every run.
It feeds customer turns, channel/date and explicit seed history; evaluator labels are never fed to the agent.
If ASR turns exist, they take precedence. Dates accumulate `days_later` as required by BTC.
Full and baseline use identical model parameters; baseline disables cross-session memory/CRM session history.

For each run, trace JSONL is accompanied by `*_artifacts/diagnostics.jsonl` and `run_metadata.json`.
The runner does not evaluate success from its own labels: use the unchanged reference evaluator.
Some public samples skip address/readback turns needed for safe order creation; a TSR failure is reported,
not bypassed by inventing missing information.

## Observability and limitations

- Graph checkpoint is workflow state, separate from customer memory. No durable storage in this MVP.
- Call Brief uses mock facts; refreshes relevant inventory/pricing. Address TTL: 180 days.
- LLM function names use `__` in place of `.`, mapped back to BTC names in execution and trace.
- Orchestrator has at most 3 tool rounds and a 30-second turn deadline. No automatic retry of side effects.
- An uncertain side-effect result prevents another side effect in that session; inspect tool state/reset the local demo.
- A provider rate-limit error opens a 60-second in-process cooldown. Fallback traces remain visible.
- Answers are buffered until guardrail approval. SSE stage events are not answer tokens.
  BTC `ttft_ms == total_ms` for this mode. Provider first-chunk latency is diagnostic only.
- Call Brief time includes identity lookup, memory and freshness. Total includes harness work through memory write;
  file logging and response transport add small overhead beyond the recorded generation time.
- PII is tokenized in prompts/checkpoints/traces. Raw contact identifiers and address-token mapping are ephemeral
  runtime data. Address confirmation uses a masked reference; a full address verification UI is future work.
- Redaction/ITN/extractors are bounded rules, not full Vietnamese NLP. Model paraphrases can escape claim extraction.
- Guardrail checks supported prices, promo codes, stock and warranty claims; it does not prove semantic correctness
  of every sentence or fully bind multiple product claims to subjects. Restricted terms use an explicit denylist.
- `questions` and `claims` are extracted from approved output; extractor coverage must be spot-checked before reporting metrics.
- RAG is a hand-written fixture; its results are not a Recall@k benchmark. Memory has no real consolidation/TTL engine.
- No web UI, audio pipeline, distributed persistence, authentication or production deployment is included.
- Official latency measurements need at least 100 turns, minus 3 warm-up turns; current public run has 39.

Draft integration schemas are generated by `python -m AgentHarness.contracts.export_schemas`.
Do not modify BTC schemas. Review drafts with the memory/RAG owners before replacing mocks.
