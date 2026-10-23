# AgentHarness — phần của Huy

[Báo cáo test full mới nhất (23/10/2026)](docs/full-test-report-2026-10-23.md): 41 test + 128 subtest qua;
đã chạy đủ public scenarios offline/live cho full và baseline, kèm số liệu và lỗi còn lại.

Harness telesale dùng LangChain + LangGraph, Gemini hoặc gateway tương thích OpenAI.
Memory/RAG hiện là mock; commerce dùng nguyên tool BTC qua MCP stdio.

```text
AgentHarness/
  apps/          API FastAPI, CLI, composition root
  core/          Graph, guardrails, briefs, LLM adapters, tools, memory/RAG mocks
  contracts/     Kiểu dữ liệu và schema để ghép module
  tests/         Test pipeline, API, MCP và provider adapter
  docs/          Kiến trúc, hướng dẫn chạy, kết quả kiểm chứng
  run_eval.py    Runner scenario BTC
  .env.example   Cấu hình riêng cho harness
```

Chạy các lệnh dưới đây từ **repo root**:

```powershell
uv pip install --python .venv/Scripts/python.exe -e '.[dev]'
$env:PYTHONUTF8='1'

# Demo offline
.venv/Scripts/python.exe -m AgentHarness --provider fake --text 'Giá SKU-AP-X bao nhiêu?'

# Gateway api.xah.io, cấu hình HARNESS_OPENAI_* trong AgentHarness/.env
.venv/Scripts/python.exe -m AgentHarness --provider openai --preflight
.venv/Scripts/python.exe -m AgentHarness --provider openai

# Gemini
.venv/Scripts/python.exe -m AgentHarness --provider gemini

# API JSON/SSE: localhost:8000, tài liệu /docs
$env:HARNESS_PROVIDER='openai'
.venv/Scripts/python.exe -m AgentHarness.apps.api.main

# Test riêng harness
.venv/Scripts/python.exe -m pytest AgentHarness/tests -q
```

`AgentHarness/.env` ưu tiên hơn `.env` ở repo root; biến môi trường process có ưu tiên cao nhất.
Provider được chọn tường minh; không tự đổi model giữa một lượt hay một lần đánh giá.
Model của gateway là tên định tuyến do nhà cung cấp công bố; không xác minh danh tính model phía sau.

BTC data và simulator được giữ ở ngoài folder này. Dependency/package config nằm trong `pyproject.toml` chung.
`run_eval.py` ở repo root chỉ là entry point tương thích BTC, gọi implementation trong folder này.

[Runbook chi tiết](docs/harness-mvp.md) · [Kiến trúc](docs/architecture.md) · [Kiểm chứng ban đầu](docs/harness-verification-2026-10-23.md)

[Kiểm chứng gateway và việc gom folder](docs/gateway-verification-2026-10-23.md): 41 test + 128 subtest qua;
gateway đã gọi tool thật thành công, nhưng lượt đo 16,7 giây chưa đạt mục tiêu latency M1.
