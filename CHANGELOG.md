# Changelog

## 2026-10-23 — AgentHarness grouping and alternate provider

- Grouped Huy's API/CLI, core modules, contracts, mocks, tests and docs in `AgentHarness/`.
- Added an OpenAI-compatible LangChain provider for a configurable gateway, with isolated `HARNESS_OPENAI_*` settings.
- Preserved BTC data, simulator, shared BTC contract copies and root `run_eval.py` compatibility entry point.

## 2026-10-23

- Added Huy harness MVP: explicit LangGraph workflow, LangChain Gemini adapter, fake model for offline tests.
- Added real local MCP commerce server wrapping unmodified BTC functions and a separate memory mock server.
- Added FastAPI JSON/SSE API, CLI, public-scenario runner, rule-based normalization/guardrails and BTC trace validation.
- Added draft internal integration contracts, runbook and automated integration tests.
- Memory/RAG remain mocks; buffered answers are delivered after output checks. Live Gemini evaluation was quota-limited.

## [Unreleased]

### Added
- `core/identity/`: nhận diện khách (docs/architecture/identity.md). `start_call` tra CRM theo SĐT / Zalo ID / FB ID → `state.customer` (known / ambiguous / unknown, khách mới có ID tạm `N-…`). Node `identify` chạy trước `agent` mỗi lượt: bắt SĐT khách tự nhắn, phân biệt SĐT người nhận hàng (`slots.delivery_phone`), xác nhận tên khi SĐT dùng chung, phát hiện người khác dùng máy (mismatch), hỏi 2 lần không rõ thì coi như khách mới. System prompt có khối "Khách hàng" theo trạng thái. `crm__get_customer` chỉ trả tên + xưng hô khi SĐT dùng chung. CLI thêm `--zalo-id`, `--fb-id`. Chưa có: lưu liên kết đã học vào `customer_identities`, chuyển dữ liệu từ ID tạm.
- `core/loop/`: harness LangGraph tối thiểu, async, vòng `agent ↔ tools`. Chưa có normalize, PII, nhận diện khách, Call Brief, guardrail. Chạy thử bằng `python -m core.loop --on YYYY-MM-DD`.
  - `tools.py` bọc 9 tool trong `mock_tools.py` của BTC (logic giữ nguyên), khai báo kiểu và mô tả cho từng tham số theo `tools.schema.json` (enum `payment`/`action`, `HandoffBrief` theo `handoff_brief.schema.json`). `on` không cho LLM điền mà lấy từ `LoopContext.on` qua `ToolRuntime`. Exception trong hàm BTC (vd `callback_at` không phải ISO) trả `{"error": "tool_failed"}` thay vì làm sập graph.
  - Short-term memory dùng `AsyncPostgresSaver` trên `AsyncConnectionPool` (`HARNESS_POSTGRES_URI`, `HARNESS_POSTGRES_POOL_SIZE`). Long-term memory dùng SQLite của `core/memory`, truyền vào qua `LoopContext.long_term`. Trên Windows, CLI chạy `SelectorEventLoop` vì psycopg async không chạy được trên Proactor.
  - Thêm dependency `langgraph-checkpoint-postgres`, `psycopg[binary,pool]`.
- `docker-compose.yml`: `postgres:17-alpine` cho short-term memory (có healthcheck, volume), `sqlite-web` để xem `data/memory.db` ở http://localhost:8081.
- `scripts/install.sh [--no-db] [--test]`: tạo `.venv` (dùng uv nếu có), cài `-e '.[dev]'`, tạo `.env` từ `.env.example` nếu chưa có (không ghi đè, chỉ cảnh báo biến thiếu), khởi tạo SQLite, `docker compose up -d --wait`, rồi tạo bảng checkpoint Postgres.
- `core/memory/config.py`: `MemoryConfig` (`MEMORY_DB_PATH`, `MEMORY_HISTORY_TURNS`) và `FACT_TTL_DAYS`, whitelist key profile kèm TTL từng key.
- `core/memory/db.py`: một file SQLite, các bảng `customer_identities`, `chat_log` (mỗi lượt một dòng như trace BTC), `profile_facts` (giữ lịch sử qua `superseded_by`, TTL tra từ config), `episodes` (mở đầu cuộc, `summary` điền cuối cuộc) và `episode_events` (từng việc xảy ra trong cuộc, chỉ thêm không sửa); id là UUIDv7 (`new_id()`); `connect()` idempotent. Test ở `core/memory/tests/`.
- `ProfileStore` (`set` / `current` / `history` / `forget`): chỉ nhận key trong whitelist, giá trị mới supersede giá trị cũ, `current` đánh dấu `stale` theo TTL và ẩn fact ghi sau ngày gọi. `EpisodeStore` (`open` / `close` / `add_event` / `recent` / `events` / `session_events` / `open_items` / `forget`): validate channel, outcome, event type, source theo `config.py`; event đóng (`blocker_resolved`, `question_answered`) phải trỏ đúng loại event của cùng khách; tự bỏ field `_...` trong payload.
- `core/memory/db.py`: một file SQLite, 4 bảng `customer_identities`, `chat_log`, `profile_facts` (giữ lịch sử qua `superseded_by`), `episodes`; id của `chat_log` và `profile_facts` là UUIDv7 (`new_id()`, tăng dần theo thời gian); `connect()` idempotent. Test ở `core/memory/tests/`.
- CI (`.github/workflows/ci.yml`): mỗi PR và push lên `main` chạy install + import entry point, `ruff check`, gitleaks. `pr-title.yml` bắt tiêu đề PR theo conventional commits (squash merge dùng tiêu đề làm commit message). Cấu hình `[tool.ruff]` trong `pyproject.toml`, bỏ qua data của BTC trong `BTC-Data-Vong1-TEAMS/`. Chưa chạy `pytest` và `ruff format --check` trong CI.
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
- Đổi tên `core.memory.Memory` → `LongTermMemory`; `LoopContext.memory` / `Stores.memory` → `long_term_memory`.
- `core/loop/state.py`: `CallState` (`messages`, `on`, `identity`) là short-term state, checkpoint theo `thread_id`. `on` chuyển từ `LoopContext` sang state: tool đọc `runtime.state["on"]`; `LoopContext` chỉ còn `long_term_memory`.
- `app.py`: `CallAgent` viết lại thành async, dựng từ `Stores` + `build_graph`. `start_call` ghi `on`/`identity` vào state, `respond` chạy graph, `end_call` để TODO consolidate. Bỏ `CallState` giữ history trong RAM. `memory_enabled=False` = baseline_no_memory. Call Brief và consolidate vẫn là TODO.
- Chat terminal chuyển từ `python -m core.loop` sang `gateway/cli.py` (`python -m gateway.cli`, `harness-chat`), gọi qua `CallAgent`; thêm `--phone`. Bỏ `core/loop/__main__.py`. Chạy lại `pip install -e .` để cập nhật lệnh `harness-chat`.
- Comment và docstring trong code (`core/loop`, `core/memory`, `config`, `gateway`, `app.py`, scripts, `.env.example`, `docker-compose.yml`, `pyproject.toml`) chuyển sang tiếng Anh. Prompt và mô tả tool gửi cho LLM giữ tiếng Việt.
- Tách `core/loop` theo vai trò: `graph.py` chỉ nối node, `nodes.py` (`make_agent`), `prompts.py` (`SYSTEM_PROMPT`), `llm.py` (`build_model`), `context.py` (`LoopContext`), `stores.py` (`open_stores`, thay `memory.py`). Không đổi hành vi. Import đổi: `core.loop.memory` → `core.loop.context` / `core.loop.stores`.
- Long-term memory (`core/memory`) chuyển từ SQLite sang Postgres, dùng chung DB và connection pool với short-term (LangGraph checkpointer). `ProfileStore` / `EpisodeStore` / `Memory` nhận `AsyncConnectionPool` và đổi sang async (`await store.set(...)`); hàm và giá trị trả về giữ như cũ (ngày vẫn là chuỗi `YYYY-MM-DD`). Schema dùng `DATE`, `JSONB`, `BOOLEAN`; `episodes.seq` thay cho `rowid` để sắp các cuộc cùng ngày. `ProfileStore.set` khoá theo (khách, key) bằng `pg_advisory_xact_lock`, nên 2 phiên ghi cùng lúc vẫn chỉ có một giá trị hiện hành. `db.connect()` thay bằng `open_pool()` + `init_schema()`; `MemoryConfig.db_path` / `MEMORY_DB_PATH` thay bằng `postgres_uri` / `pool_size` (`HARNESS_POSTGRES_URI`, `HARNESS_POSTGRES_POOL_SIZE`). Test memory chạy trên Postgres thật, mỗi test một schema riêng, skip khi chưa có DB.
- `core/loop`: `open_stores()` mở một pool cho cả hai tầng, trả checkpointer + `Memory` (thay `short_term_checkpointer()` + `long_term_store()`). `LoopContext.memory` là `None` ở cấu hình baseline_no_memory.
- Setup DB: bỏ service `sqlite-web` khỏi `docker-compose.yml` và `MEMORY_DB_PATH` / `SQLITE_WEB_PORT` khỏi `.env.example`. `scripts/install.sh` còn 4 bước: bỏ bước tạo file SQLite, bước cuối tạo bảng checkpoint + long-term qua `open_stores()`.
- Chuyển package `simulator/` ở root vào `BTC-Data-Vong1-TEAMS/simulator/` (cạnh `personas.json` và spec của BTC). Import vẫn là `simulator.*`, các lệnh `sim-*` giữ nguyên; `pyproject.toml` tìm package ở cả `.` và `BTC-Data-Vong1-TEAMS`. Test chuyển theo, `testpaths` và ruff cập nhật (vẫn lint `BTC-Data-Vong1-TEAMS/simulator/`, bỏ qua phần còn lại của BTC). Sau khi pull: xóa thư mục `simulator/` còn sót ở root (git để lại `__pycache__/`, nó che package mới và làm `pytest` lỗi `No module named simulator.generation...`), rồi chạy lại `pip install -e .`.
- Thay `apps/api/` bằng `gateway/` ở root. Thêm `app.py` (class `CallAgent`): chỗ duy nhất lắp config → db → memory → tools → llm, gateway chỉ gọi `start_call` / `respond` / `end_call`. `memory_enabled=False` dùng cho config `baseline_no_memory`. Phần memory/tools/loop còn để TODO.
- Chuyển `simulator/config/` (`env.py`, `llm_config.py`) ra package `config/` ở root để `simulator` và `core/*` dùng chung; import đổi từ `simulator.config.*` thành `config.*`. Module nào cần config riêng thì tự viết và override. Cần chạy lại `pip install -e .`.
- Đổi package `telesale_sim` (ở `src/`) thành package `simulator` ở thư mục `simulator/`: bỏ tầng `src/telesale_sim/simulator/`, các module (context_loader, prompt_builder, actors…) nằm thẳng trong `simulator/`; import đổi thành `simulator.*`. Test chuyển vào `simulator/tests/` (`pytest` tự tìm qua `testpaths`). Cần chạy lại `pip install -e .`.
- Gộp `provider_rotation.py` vào `generation/batch_run.py` và `source_facts.py` (`load_mock_tools`) vào `simulator/context_loader.py`.
- Bỏ field không dùng: `ConversationTurn.spoken_text`, `SimulationContext.journey_sessions` / `customer` / `source_facts`, tham số `persona` của `build_role_facts`, tham số `sessions` của `build_simulation_context`.

### Removed
- Gộp tài liệu simulator thành 2 file trong `docs/simulator/`: `run_120_conversations.md` (đầu vào, setup, chạy, output, review) và `injection.md` (mỗi phía nhận gì). Xóa `docs/run_simulation.md`, `docs/simulator_injection.md`, `docs/generation_simulator_scaffold.md`, `docs/data/conversation_output_format.md`, `docs/data/120_conversation_simulation_plan.md`.
- Gemini provider (`gemini_provider.py`, config `GEMINI_*`, dependency `google-genai`).
- `scripts/.gitkeep`, `simulator/.gitkeep`.

### Fixed
- `pyproject.toml` có 2 key `testpaths` sau khi merge #5 (TOML không hợp lệ, `pip install -e .` lỗi, CI trên `main` fail ở bước Install). Giữ một key.

### Changed (prompt)
- C nói đúng vai người mua: không "ạ/dạ/vâng" với nhân viên, không tự giới thiệu tên, không dùng từ của người bán ("sp"); bỏ "ạ/vâng/dạ" khỏi giọng vùng. Sau tool chốt việc C chỉ còn 1 lượt chào (trước đó chào lặp).
- `customer_goal`: phiên 1 của 5 journey cần chuyển máy không hỏi câu y tế (A chuyển máy ngay theo PB-06, lệch plan); bỏ điều kiện "phí lắp đặt" vì tài liệu BTC không có thông tin này; session `chua_mua` có câu kết "hỏi xong thì để xem thêm" (trước đó hỏi tới timeout).
- HD-01: đã nói "chưa có thông tin" mà khách hỏi lại thì không lặp nguyên câu, hẹn thời điểm cụ thể bằng `schedule.callback`.
- A như agent thật khi đang serve: prompt A bỏ `session_plan` (journey_name, beats) và `target_product`/variant (giá, thông số, tồn kho của sản phẩm khách sắp hỏi); thay CRM lấy theo `customer_id` bằng Call Brief = `crm.get_customer` tra theo định danh kênh (SĐT / fb_id / zalo_id), nên số dùng chung trả `ambiguous` và A phải tự xác nhận danh tính. `target_product` vẫn giữ trong code để soát. Bộ soát số tiền chỉ coi số trong Call Brief, memory, tài liệu và tool result là có nguồn.
- `huong-dan-agent.md` thêm HD-00 (tình huống → tool), HD-05 (nhận diện khách, Call Brief, số dùng chung), HD-06 (mua nhiều món, tổng kết giỏ), HD-07 (sau bán); sửa HD-02: địa chỉ đã có trong lịch sử thì hỏi xác nhận, không hỏi mở.
- Sửa lỗi đầu vào: `agent_facts.target_product.attributes` lấy đủ thuộc tính catalog (trước đó chỉ giữ key có trong `generation_facts_json`, mất `features`/`child_safe_lock`, nên A đoán Mini dùng HEPA H13 thay vì H11).
- Thêm `BTC-Data-Vong1-TEAMS/data/huong-dan-agent.md` (team soạn, trích nguồn BTC): HD-01 nguồn sự thật cho giá/tồn kho/thông số, HD-02 quy trình chốt đơn (đủ địa chỉ + đọc lại rồi mới `order.create`), HD-03 khách xin để sau, HD-04 khi nào chuyển máy. Nạp đầu tiên trong KB của A; các luật playbook viết cứng trong `prompt_builder.py` được bỏ, thay bằng một dòng trỏ sang KB.
- Warning `PB-09: order.create without address` khi A tạo đơn thiếu địa chỉ.
- A: khách đã xác nhận đơn thì lượt sau phải gọi `order.create` (pilot có lượt A hứa "em lên đơn ngay" 4 lần mà không gọi tool). Bộ soát số tiền coi số trong tài liệu shop là hợp lệ.
- C báo `decision` ngay khi đã quyết (không đợi `end_call`) và nói "để sau" thì chờ A đáp một lượt, để A kịp hẹn lịch theo PB-03; từ lúc có `decision`, C được nói thêm tối đa `CLOSING_CUSTOMER_TURNS` lượt rồi session kết thúc. Persona `khach_hoi_nhieu_khong_mua` hỏi khoảng 4–6 điều rồi thôi (trước đó hỏi tới timeout).
- A nhận nguyên văn tài liệu shop BTC (playbook, đổi trả 10/2026, bảo hành, vận chuyển, khuyến mãi, COD, lịch nghỉ, FAQ, spec; ~8,6K token, đặt cố định trước context để cache) và luật playbook: hẹn gọi lại phải `schedule.callback` (PB-03), câu hỏi chính sách tự trả lời không chuyển máy, chỉ handoff khi y tế/an toàn (PB-06), đọc lại đơn trước `order.create` (PB-09). Không đưa tài liệu NỘI BỘ, bản đổi trả hết hiệu lực, nội quy nhân viên.
- Nhãn outcome: `chot_don` / `chuyen_may` / `doi_size` phải có tool thành công; `hen_goi_lai` từ `schedule.callback` hoặc khách xin để sau (`decision = hen_lai`, như public sample BTC SAMPLE-01/04 có `success_if = null`). Khách xin để sau mà A không `schedule.callback` thì ghi warning PB-03.
- Mô tả tool cho A ghi rõ `basket_skus` là các SKU khác trong cùng đơn (theo docstring BTC `mock_tools`). Trước đó A truyền chính SKU đang báo giá, nên bị áp nhầm AIR-2ND-50 (giảm 50%) rồi `order.create` báo `price_mismatch`.
- Thêm cột `customer_goal` vào `data/customer_journey_final.csv` cho cả 120 session: hoàn cảnh, thông tin riêng của khách (diện tích phòng, số người, địa chỉ giao giả, cách trả tiền) và ý định hôm nay viết bằng lời, không dùng nhãn outcome. Prompt C điền `{goal}` của persona BTC bằng cột này; A không thấy cột này.
- Customer simulator không còn biết trước đích đến: prompt C bỏ `expected_outcome`, `customer_state`, `session_count`, con số patience và beat của agent/kết cục (chỉ giữ beat của khách, viết lại ngôi thứ nhất qua `CUSTOMER_BEATS`). `session_outcome` chỉ còn dùng ở code để đối chiếu sau session. Có test quét cả 120 session để chặn rò rỉ.
- C nhập vai người thật: thêm `BTC-Data-Vong1-TEAMS/data/persona_profiles.json` (tính cách, cách nói, câu mẫu theo persona, giọng theo vùng; câu mẫu ghi rõ nguồn public_sample hay team soạn), nạp kèm prompt persona gốc của BTC. Facts và lịch sử CRM viết thành câu thay cho JSON, patience đổi thành `tam_trang` bằng lời.
- C báo `decision` (mua / hen_lai / xem_them / khong_mua) thay cho nhãn outcome. `chot_don` chỉ tính khi có `order.create` thành công; khách nói mua mà không có đơn thì ghi warning.
- Agent prompt thêm luật giọng nói: câu ngắn, không gạch đầu dòng, mỗi lượt hỏi tối đa 1 câu. Agent xưng "em", gọi khách theo honorific CRM; chưa chắc người nói (số dùng chung) thì gọi "anh/chị"/"mình".
- Câu mẫu và ràng buộc của C dùng `{xung}` thay cho "chị"/"anh" cứng; câu gắn giới tính ("ông xã", "chị là con gái") viết lại trung tính.
- Sau khi A gọi tool chốt việc thành công (order.create, handoff.transfer, schedule.callback, order.update đổi hàng), C được nói thêm tối đa `CLOSING_CUSTOMER_TURNS = 2` lượt rồi session kết thúc, tránh chào qua chào lại tới timeout.
- `batch_run` ghi thẳng vào `BTC-Data-Vong1-TEAMS/data/dev/`, chia chunk ~20 session theo journey (không cắt journey, phần dư dồn vào chunk trước): `index.json` + `S001-S020.jsonl` … `S103-S120.jsonl`. Mỗi dòng gộp transcript và `simulator_log` (field BTC); bỏ `--run-id`, `--limit`, `transcripts.jsonl`, `simulator_log.jsonl`, `manifest.json`; thêm `--chunks`, `--plan-only`.
- Mỗi session một file `data/dev/<chunk>/<session_id>.json`; `<chunk>.jsonl` chỉ còn danh sách tóm tắt (outcome, n_turns, n_warnings, đường dẫn file).
- Sinh lại toàn bộ 120 session bằng `gpt-5.4-mini` + DeepSeek, temperature 0.3 (bỏ chunk S001-S020 cũ sinh bằng `gpt-6-luna`).
- Bỏ field `providers` khỏi file session và `index.json`; provider/model từng session ghi ở `data/dev/logs/run_log.jsonl` (proof), lỗi ở `data/dev/logs/errors.jsonl`.
- Provider xoay theo thứ tự session trong journey file (`provider_for_session`) thay cho `RoleProviderRotator`, để chạy từng chunk hay cả lượt đều ra cùng provider.
- `scripts/run_pilot.sh` chỉ còn preflight + 1 session, ghi ra thư mục tạm.
- 20 session đã sinh của J001–J010 (run `v1`) chuyển sang `data/dev/S001-S020.jsonl`; xóa `outputs/`.
- Bỏ `apps/console` và `apps/worker` (chưa dùng); job nền tạm để ở `core/memory`, `core/rag`, `eval/runners/`.
- OpenAI đổi `gpt-6-luna` → `gpt-5.4-mini` để đặt được temperature (dòng GPT-6 trả 400 với mọi giá trị). Cả OpenAI và DeepSeek dùng temperature 0.3 theo khuyến nghị BTC (`simulator/customer_simulator_spec.md:3`). `logs/run_log.jsonl` ghi thêm temperature từng vai.
- `.gitignore` bỏ qua `outputs/`; README trỏ sang runbook và dùng `.venv/bin/sim-*` thay cho `PYTHONPATH=src`.
- Default providers are OpenAI (`gpt-6-luna`) + DeepSeek (`deepseek-v4-flash`, new `DeepSeekProvider`); Gemini stays optional. Temperature 0.1 for all providers.
- OpenAI adapter sends assistant turns as `output_text` (needed for the JSON retry turn).
- Rename package `src/telesale_agent` → `src/telesale_sim`: package này chỉ mô phỏng hội thoại C-A để sinh dataset; tên `telesale_agent` để dành cho agent thật được chấm.
- Simulator loads `data/customer_journey_final.csv` (configurable via `SIM_JOURNEY_FILE`) instead of `customer_journey.csv`.
- Provider temperature is optional (`OPENAI_TEMPERATURE=` empty → not sent, for reasoning models); max output tokens 2000; install docs use `pip install -e .`.
- C and A now reply in JSON (`say` + events / tool_calls); `sample_run` runs the full loop for one session.
- Customer prompt only receives customer-side facts (no price, stock, catalog specs); agent prompt no longer receives the customer persona.
