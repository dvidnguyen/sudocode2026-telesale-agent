# sudocode2026-telesale-agent

Telesale / call-center agent có memory đa phiên cho SUDO CODE 2026 vòng 1: nhận diện khách, nhớ qua nhiều cuộc gọi, gọi tool BTC, bám policy (RAG), xuất trace đúng schema BTC. Repo gồm hai phần: **agent** (code ở root) và **data simulator** (sinh 120 hội thoại C-A, nằm trong `BTC-Data-Vong1-TEAMS/`).

## Repo map (đọc phần này để hiểu cấu trúc)

```text
app.py              Composition root: lắp DB (`open_db`) + graph + tools thành `CallAgent` (start_call → respond → end_call)
gateway/            Cổng vào (CLI, API, eval runner): adapter mỏng, không có logic AI
config/             Đọc .env, cấu hình LLM provider (dùng chung mọi module)
core/               Logic agent
├── loop/           LangGraph call loop: nodes, graph, prompts, tools (9 tool BTC), state; short-term = Postgres checkpointer
├── identity/       "Khách là ai": resolve lúc start_call + evidence mỗi lượt, decider (LLM/Fake), bench
├── memory/         Long-term memory trên Postgres: profile (fact + TTL) và episodic (1 row/cuộc gọi + event)
└── rag/            Retrieval policy (Qdrant sparse BM25); code ở impl/, interface/ và mock/ còn trống
contracts/schemas/  Schema dùng chung: call_brief, handoff_brief, tools, trace_log
eval/               Harness đánh giá: testsets/ (hard, multi_session), reports/ (kết quả RAG); runners/ chưa có code
tests/              Test cấp app (test_app.py); test của từng module nằm cạnh module (core/*/tests)
scripts/            install.sh (venv + Postgres), run_pilot.sh (ping provider + chạy thử 1 session simulator)
docker-compose.yml  Postgres 17 cho short-term + long-term memory
docs/               Tài liệu (xem bên dưới)
BTC-Data-Vong1-TEAMS/  Gói của BTC + simulator (xem bên dưới)
AgentHarness/       MVP cũ của Huy (LangGraph + MCP mock + FastAPI), vẫn được `run_eval.py` và `harness-api` dùng
run_eval.py         Entry point BTC yêu cầu; chuyển sang AgentHarness.run_eval
```

### `BTC-Data-Vong1-TEAMS/` (nguồn dữ kiện, không tự ý sửa file BTC)

```text
catalog/    CRM seed, sản phẩm, khuyến mãi, tồn kho theo ngày
policy/     Policy, FAQ, playbook telesale (nguồn cho RAG)
schemas/    Schema BTC gốc (bản dùng chung ở contracts/schemas/)
eval/       Mock tools, reference eval, rubric LLM judge
test_set/   public_sample: 7 mẫu để hiểu format hidden test
data/       Journey 120 session (customer_journey_final.csv), persona, KB nhân viên mẫu; dev/ = hội thoại đã sinh theo chunk (S001-S020, ...)
simulator/  Package Python `simulator`: sinh hội thoại C-A (generation/ vòng lặp + batch, llm/ provider OpenAI/DeepSeek, tests/)
```

### `docs/`

```text
architecture/   Thiết kế hiện hành: identity.md (+ sơ đồ, bench), ảnh tổng quan, multi-level memory
simulator/      run_120_conversations.md (cách chạy), injection.md (mỗi phía C/A nhận gì)
data/           Ghi chú chuẩn bị dataset
adr/            Quyết định kiến trúc (0001 monorepo)
phase1/         Thiết kế ban đầu (cũ, có thể lệch code hiện tại)
REPO_GUIDE.md   Mô tả cũ, còn nhắc src/telesale_sim, apps/, mcp-servers/ không còn tồn tại
```

## Trạng thái

- **Đang làm:** `core/identity` (v2 với `LLMDecider`, chưa gắn Jev), `core/loop`, `core/memory`.
- **TODO:** Call Brief ở `start_call`, consolidate memory ở `end_call` (xem docstring `app.py`); RAG chưa nối vào loop.
- **Cũ/trùng:** `AgentHarness/` (mock memory/RAG), `docs/phase1/`, `docs/REPO_GUIDE.md`.

## Chạy nhanh

```bash
bash scripts/install.sh              # venv + Postgres (--no-db bỏ Docker, --test chạy pytest)
.venv/bin/pytest -q                  # test
.venv/bin/harness-chat               # CLI chat với CallAgent (cần Postgres + .env)
```

Simulator sinh dữ liệu:

```bash
.venv/bin/sim-sample --session S001 --dry-run   # xem prompt, không cần API key
.venv/bin/sim-preflight                         # check data + key
.venv/bin/sim-batch --plan-only                 # lập kế hoạch chunk → data/dev/index.json
.venv/bin/sim-batch                             # sinh chunk còn thiếu, chạy lại để resume
```

## Quy ước

- Source facts bám `catalog/`, `policy/`, `simulator/`, `schemas/` của BTC; không đưa answer key/eval label vào journey sheet.
- Không commit `.env`, log, cache, file sinh tạm.
- Cập nhật bảng "Repo map" khi thêm/đổi thư mục cấp 1-2.
