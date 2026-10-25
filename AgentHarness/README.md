# AgentHarness — phần của Huy

[Đóng gói và ghép module (25/10/2026)](docs/modules.md): public API, module contracts, state theo LangGraph, cách build/cài và kết quả kiểm chứng mới nhất.

Harness telesale dùng LangChain + LangGraph, hiện cấu hình DeepSeek thật.
Memory/RAG hiện là mock; commerce dùng nguyên tool BTC qua LangChain `StructuredTool`, gọi Python trực tiếp trong process. Không khởi động MCP server.

```text
AgentHarness/
  apps/          API FastAPI, CLI, composition root
  service.py     Session, idempotency, deadline và graph I/O
  graph/         Builder, state, context, routing và create_agent
    nodes/       Mỗi bước xử lý trong một file riêng
  llm/           DeepSeek, Gemini, gateway và fake model cho test
  tools/         BTC tools và kiểm tra nghiệp vụ trước khi gọi
  memory/        models.py: contract; mock.py: ordered/idempotent memory mock
  rag/           models.py: contract; mock.py + fixtures.json: RAG mock có hiệu lực
  normalization.py  Chuẩn hoá teencode, tiền, SĐT và ngày
  guardrails.py  Che PII và kiểm câu trả lời theo evidence
  briefs.py      Dựng Call Brief
  contracts/     Kiểu dữ liệu và schema để ghép module
  tests/         Test pipeline, API, LangChain tools và provider adapter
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

# DeepSeek chính thức; đọc DeepseekKey từ .env ở repo root
.venv/Scripts/python.exe -m AgentHarness --provider deepseek --preflight
.venv/Scripts/python.exe -m AgentHarness --provider deepseek

# API JSON/SSE: localhost:8000, tài liệu /docs
$env:HARNESS_PROVIDER='openai'
.venv/Scripts/python.exe -m AgentHarness.apps.api.main

# Test riêng harness
.venv/Scripts/python.exe -m pytest AgentHarness/tests -q
```

`AgentHarness/.env` ưu tiên hơn `.env` ở repo root; biến môi trường process có ưu tiên cao nhất.
Provider được chọn tường minh; không tự đổi model giữa một lượt hay một lần đánh giá.
Model của gateway là tên định tuyến do nhà cung cấp công bố; không xác minh danh tính model phía sau.

DeepSeek dùng endpoint chính thức `https://api.deepseek.com`, mặc định `deepseek-flash`, tắt thinking.
Đổi model bằng `DEEPSEEK_MODEL`. `DEEPSEEK_API_KEY` được ưu tiên hơn alias `DeepseekKey`.
[Kết quả smoke test DeepSeek thật ngày 25/10/2026](docs/deepseek-live-2026-10-25.md).

BTC data và simulator được giữ ở ngoài folder này. Dependency/package config nằm trong `pyproject.toml` chung.
`run_eval.py` ở repo root chỉ là entry point tương thích BTC, gọi implementation trong folder này.

Đọc từ `graph/builder.py`, tiếp theo `graph/agent.py`, rồi từng file trong `graph/nodes/`.
Source đã bỏ tầng `core/*/interface/impl/mock` và các imports tương thích cũ. Import trực tiếp module cần dùng.

[Runbook chi tiết](docs/harness-mvp.md) · [Kiến trúc](docs/architecture.md) · [Kiểm chứng ban đầu](docs/harness-verification-2026-10-23.md)

[Kiểm chứng gateway và việc gom folder](docs/gateway-verification-2026-10-23.md): 41 test + 128 subtest qua;
gateway đã gọi tool thật thành công, nhưng lượt đo 16,7 giây chưa đạt mục tiêu latency M1.
