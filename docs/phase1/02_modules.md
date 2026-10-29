# Phase 1: Module

Vai trò, owner, input/output của từng folder.

## core/harness

**Owner:** Huy

Điều phối một cuộc gọi: nhận `call_event`, route, gọi memory/RAG/tools/guardrails, sinh câu trả lời, ghi `trace_log`.

- **Input:** `call_event`, `session_context`
- **Output:** câu trả lời của agent, `trace_log`, các tool call đã chạy
- **Phụ thuộc (qua interface):** memory, rag, tools, guardrails, briefs, llm
- **Mock:** harness giả trả câu cố định, để api dev trước

## core/memory

**Owner:** _(điền tên)_

Memory 3 layer cho multi-session: working (trong cuộc gọi), episodic (các session trước), semantic (fact bền về khách) + consolidation sau mỗi cuộc gọi.

- **Input:** `memory_read`, `memory_write`, transcript cuối cuộc gọi (cho consolidation)
- **Output:** fact theo layer, có `source_session_id`
- **Expose ra ngoài:** qua `mcp-servers/mcp-memory`
- **Mock:** trả fact cố định theo customer, để harness dev trước

## core/rag

**Owner:** Thy

Ingest policy/catalog, chunk, index, retrieve, abstain khi không có hoặc là thông tin restricted.

- **Input:** `retrieve_request`
- **Output:** `retrieve_result` (chunk `[XX-nn]`, version, flags, `abstained`)
- **Đo:** `eval/` chạy `reference_eval.py --rag` trên `rag/qa_labeled.json`
- **Mock:** trả chunk cố định theo từ khoá

## core/guardrails

**Owner:** chung

Kiểm tra trước khi agent nói: giá/promo phải khớp tool result, chặn thông tin restricted, che PII.

- **Input:** câu trả lời nháp + tool result + retrieve result
- **Output:** `guardrail_verdict`
- **Mock:** luôn pass

## core/tools

**Owner:** Huy

Registry và adapter cho tool: mock_tools BTC (crm, catalog, inventory, pricing, order, callback, handoff, mask_pii) và MCP client.

- **Input:** `tool_call`
- **Output:** `tool_result` (đã bỏ field nội bộ `_...`)
- **Ghi chú:** `on=<call_date>` do harness truyền, không để LLM tự điền

## core/briefs

**Owner:** Huy

Sinh call brief (đầu cuộc gọi, ≤5s) và handoff brief (khi chuyển máy).

- **Input:** `session_context` + memory
- **Output:** `call_brief`, `handoff_brief` theo schema BTC

## core/llm

**Owner:** chung

Lớp chung cho các LLM provider: gọi, retry, timeout, đo TTFT/latency. Baseline và bản có memory phải dùng cùng model/params.

- **Input:** `llm_request`
- **Output:** `llm_result` (text/stream, usage, latency)
- **Mock:** trả text cố định, không gọi mạng

## gateway

**Owner:** Huy

Cửa vào: nhận event/call, quản lý session, stream câu trả lời, chỉ gọi `app.CallAgent` (`start_call` → `respond` → `end_call`). Không chứa logic AI.

Chưa có folder UI và worker: thêm khi cần. Job nền tạm để ở module sở hữu: consolidation ở `core/memory`, ingest/re-index ở `core/rag`, batch eval ở `eval/runners/`.

## mcp-servers

Bọc module core thành MCP server (đề yêu cầu ≥2 server, có `mcp-memory`).

- `mcp-memory/`: expose `core/memory`
- `mcp-commerce/`: expose `core/tools` (crm, catalog, inventory, pricing, order...)

## eval

Đo theo đề: RQR (giảm ≥40% so với baseline), TSR ≥70%, HR giá/promo ≤5%, Call Brief ≤5s, TTFT p95 ≤3s, Total p95 ≤8s, chỉ số RAG.

- `testsets/multi_session/`: ≥20 kịch bản multi-session
- `testsets/hard/`: ≥5 kịch bản khó
- `baselines/`: `baseline_no_memory` (cùng model/params)
- `runners/`: script chạy, gọi `reference_eval.py` của BTC
- `reports/`: kết quả theo ngày

## simulator

**Owner:** _(điền tên)_

Sinh hội thoại C-A để làm dataset/test set. Code ở `BTC-Data-Vong1-TEAMS/simulator/` (tests ở `BTC-Data-Vong1-TEAMS/simulator/tests/`), import vẫn là `simulator.*`.

## data

- `btc/`: data BTC, **read-only**, không sửa tay (hiện vẫn ở `BTC-Data-Vong1-TEAMS/`)
- `fixtures/`: data nhỏ cho test/mock

## infra

Container, env template, cấu hình deploy. Điền khi chốt tech stack.

## docs

- `architecture/`: sơ đồ hệ thống
- `adr/`: quyết định kiến trúc, mỗi file một quyết định
- `runbook/`: cách chạy, debug, eval
