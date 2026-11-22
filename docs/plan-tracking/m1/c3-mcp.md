# C.3 MCP: tình trạng

Tiêu chí 3 (15%): kiến trúc phù hợp bài toán, tool đúng schema và xử lý lỗi, giải thích lý do chọn. Chốt 2026-11-07: **làm MCP, không làm A2A.** Trạng thái: **xong M1** (2026-11-07); M2 đã thêm `mcp-order` và `mcp-knowledge` (2026-11-18, [../../architecture/mcp/README.md](../../architecture/mcp/README.md)).

## Đã có

Harness gọi tool và bộ nhớ qua hai server MCP (SDK `mcp` 1.30, stdio, client `langchain-mcp-adapters`):

| Server | Bọc | Tool |
|---|---|---|
| `mcp_servers/catalog` | `eval/mock_tools.py` của BTC (không sửa) | 9 tool BTC + `reset_state` (quản trị, LLM không thấy) |
| `mcp_servers/memory` | `core/memory` | `get_brief`, `consolidate`, `profile_get`, `episodes_recent`, `timeline`, `search`, `forget`, `sweep` |

Harness giữ phần chính sách ở `core/agent/tools.py`: điền `on`, SĐT và địa chỉ từ vault, chặn `order__create` cho SKU chưa báo giá, lọc `crm` / `order__status` theo khách đang nói, che SĐT trong kết quả. Tên tool dùng `__` thay dấu chấm vì function name không nhận dấu chấm.

## Checklist M1

- [x] Chọn MCP, giải thích lý do: [../../architecture/mcp/README.md](../../architecture/mcp/README.md) mục 1 và sơ đồ
- [x] ≥ 2 MCP server, bắt buộc `mcp-memory`
- [x] Tool đúng schema BTC (`tools.schema.json`): tên, tham số bắt buộc
- [x] Lỗi nghiệp vụ trả về cho LLM: `sku_not_quoted`, `out_of_stock`, `cod_limit_exceeded`, `tool_failed`
- [x] Lỗi tầng MCP: quá `MCP_TOOL_TIMEOUT` (5 s) → `tool_timeout`; server chết giữa cuộc → reconnect một lần rồi `tool_error`; `mcp-memory` lỗi lúc `end_call` → `logs/pending_consolidate.jsonl`, chạy lại bằng `sweep --pending`
- [x] Phân quyền theo tool: LLM chỉ thấy tool đọc (`memory__search`); tool ghi (`consolidate`, `forget`) ghi log `{tool, session_id, customer_id, at}` vào `logs/memory_writes.log`
- [x] `gateway/cli.py` khởi động và đóng hai server; `.env.example` có `MCP_TOOL_TIMEOUT`, `MCP_SERVERS`
- [x] Test: 160 test harness + 12 test MCP (có một ca stdio thật) xanh, qua transport in-memory
- [x] Đo overhead: stdio p95 0,87 ms (in-memory 0,50 ms), khởi động 345 ms; ngưỡng chấp nhận ≤ 20 ms p95
- [ ] Chạy tay 7 kịch bản mẫu qua MCP (không chặn M1)

## Vì sao MCP, không A2A

- **Nghiệp vụ chưa đủ phức tạp để tách agent.** Node `guard` bằng luật đã làm việc của "Policy & Compliance Agent"; `identify`, `build_brief`, `consolidate` là code, không cần LLM riêng.
- **Latency.** A2A là ≥ 2 lần gọi LLM nối tiếp mỗi lượt, mỗi lần 0,9–1,4 s p50, không còn chỗ cho TTFT p95 ≤ 3 s.
- **Thứ chia sẻ thật là bộ nhớ khách.** Đóng gói thành server MCP để harness, CLI, UI và evaluator cùng đọc ghi qua một giao kèo. Đề gọi `mcp-memory` là server thú vị nhất của bài.
- **Đánh đổi:** MCP thêm một bước JSON-RPC mỗi lần gọi tool; đã đo ở trên.

`crm.get_customer` nằm trong `mcp-catalog` (không phải `mcp-crm`), vì CRM seed của BTC nằm cùng `mock_tools.py`.

## Không làm

A2A / multi-agent / Router agent. MCP server ngoài đời (Google Calendar, Sheets) chỉ là điểm thưởng nếu M1 xong.
