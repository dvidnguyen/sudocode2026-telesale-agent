# Changelog

## [Unreleased]

### Added
- Khung monorepo: `apps/`, `core/` (harness, memory, rag, guardrails, tools, briefs, llm), `contracts/`, `mcp-servers/`, `eval/`, `simulator/`, `data/`, `infra/`.
- `docs/phase1/`: cấu trúc dự án, vai trò từng module, danh sách contract v0.1 draft.
- Copy schema BTC vào `contracts/schemas/`.
- `docs/adr/0001-monorepo-structure.md`: chọn monorepo chia theo module.
- `simulator/role_facts.py`: validate `generation_facts_json` against catalog, inventory timeline (theo `call_date`) and CRM via BTC `eval/mock_tools.py`, then split facts into `customer_facts` / `agent_facts`.
- `simulator/validate_facts.py` CLI and `tests/test_role_facts.py`.
- Multi-turn C-A loop (`generation/conversation_loop.py`), customer patience state (`simulator/customer_state.py`), agent tool runner over BTC `mock_tools` (`simulator/agent_tools.py`).
- `generation/batch_run.py`: per-journey batch generation with session memory, resumable, writes `transcripts.jsonl`, `simulator_log.jsonl`, `errors.jsonl`, `manifest.json`. Format in `docs/data/conversation_output_format.md`.
- `docs/simulator_injection.md`: cơ chế inject facts, memory, tool và state vào prompt C/A.
- `generation/preflight.py` (`sim-preflight`): kiểm tra data, provider sequence, key có/không (không in giá trị key); `--ping` gọi thử từng provider và giải thích lỗi 401/402/404/429/temperature.
- `scripts/run_pilot.sh`: preflight → 1 session → 1 journey có memory. Thêm console script `sim-batch`.
- `docs/run_simulation.md`: runbook từ setup môi trường đến pilot, checklist review và full run 120 session.

### Changed
- Bỏ `apps/console` và `apps/worker` (chưa dùng); job nền tạm để ở `core/memory`, `core/rag`, `eval/runners/`.
- Không gửi temperature cho OpenAI và DeepSeek (`*_TEMPERATURE=` để trống): `gpt-6-luna` trả 400 khi nhận tham số này.
- `.gitignore` bỏ qua `outputs/`; README trỏ sang runbook và dùng `.venv/bin/sim-*` thay cho `PYTHONPATH=src`.
- Default providers are OpenAI (`gpt-6-luna`) + DeepSeek (`deepseek-v4-flash`, new `DeepSeekProvider`); Gemini stays optional. Temperature 0.1 for all providers.
- OpenAI adapter sends assistant turns as `output_text` (needed for the JSON retry turn).
- Rename package `src/telesale_agent` → `src/telesale_sim`: package này chỉ mô phỏng hội thoại C-A để sinh dataset; tên `telesale_agent` để dành cho agent thật được chấm.
- Simulator loads `data/customer_journey_final.csv` (configurable via `SIM_JOURNEY_FILE`) instead of `customer_journey.csv`.
- Provider temperature is optional (`OPENAI_TEMPERATURE=` empty → not sent, for reasoning models); max output tokens 2000; install docs use `pip install -e .`.
- C and A now reply in JSON (`say` + events / tool_calls); `sample_run` runs the full loop for one session.
- Customer prompt only receives customer-side facts (no price, stock, catalog specs); agent prompt no longer receives the customer persona.
