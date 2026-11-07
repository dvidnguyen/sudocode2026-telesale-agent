# C.3 MCP — tình trạng và kế hoạch

> Tiêu chí 3 (15%): độ phù hợp của kiến trúc với bài toán · chất lượng tích hợp tool (đúng schema, xử lý lỗi) · giải thích thuyết phục lý do chọn · nếu multi-agent: các agent có phối hợp thật không.
> Cập nhật: 2026-11-07. Chốt: **làm MCP, không làm A2A.** Claude làm.

**Đọc nhanh trong một phút**
- Hiện **không có** code MCP nào trong harness đang chạy. Bản MVP cũ `AgentHarness/` từng có MCP server bọc tool BTC nhưng đã bỏ. Tiêu chí 3 hiện 0 điểm.
- M1 yêu cầu ≥ 2 MCP server, **bắt buộc `mcp-memory`** (đọc / ghi bộ nhớ khách), server còn lại `mcp-catalog` hoặc `mcp-crm`.
- Kế hoạch: `mcp-memory` bọc `core/memory` (brief, consolidate, profile, episodes, forget, search); `mcp-catalog` bọc `eval/mock_tools.py` của BTC. Transport stdio, client qua `langchain-mcp-adapters`. Harness giữ phần "chính sách" (điền `on`, SĐT từ vault, lọc kết quả theo khách, chặn SKU chưa báo giá).

---

## Checklist M1 (yêu cầu đề ↔ đã làm)

- [ ] Chọn MCP hoặc A2A và giải thích lý do — chốt MCP (mục 1), chưa viết vào tài liệu kiến trúc
- [ ] ≥ 2 MCP server
- [ ] `mcp-memory` (bắt buộc): đọc / ghi bộ nhớ khách
- [ ] `mcp-catalog` (hoặc `mcp-crm`)
- [x] Tool đúng schema BTC (`tools.schema.json`): tên và tham số bắt buộc — `core/loop/tools.py` (đang gọi trực tiếp, chưa qua MCP)
- [x] Xử lý lỗi tool: exception BTC → `{"error": "tool_failed"}`; `sku_not_quoted`, `out_of_stock`, `cod_limit_exceeded` trả cho LLM
- [ ] Xử lý lỗi ở tầng MCP: server chết / timeout → fallback cho khách
- [ ] Phân quyền theo tool (tool nào được ghi) — M2, nhưng rẻ nếu tách read / write ngay từ đầu
- [ ] `mcp-order`, `mcp-knowledge` (RAG) — M2, không làm

## 1. Vì sao MCP, không A2A

Đồng ý với nhận định của team, nói rõ để viết vào báo cáo:

- **Nghiệp vụ chưa đủ phức tạp để tách agent.** Graph hiện một agent + node `guard` bằng luật đã làm việc của "Policy & Compliance Agent" (chặn bịa giá, lộ nội bộ, nhận là người). "Context & Memory Agent" là `identify` + `build_brief` + `consolidate`, toàn code, không cần LLM riêng. Tách thành agent LLM riêng không thêm năng lực, chỉ thêm chỗ sai.
- **Latency.** A2A nghĩa là ≥ 2 lần gọi LLM nối tiếp mỗi lượt (router → chuyên gia). Mỗi lần gọi DeepSeek đang 0,9–1,4 s p50 *(checklist)*. TTFT p95 ≤ 3 s không còn chỗ.
- **Đề yêu cầu chứng minh "agent chia sẻ trạng thái và chuyển giao nhiệm vụ thật sự", không phải "chuỗi prompt đặt tên cho oai".** Với bài này, thứ chia sẻ thật là **bộ nhớ khách**; MCP là cách đóng gói đúng: bộ nhớ thành server, mọi client (harness, CLI, sau này UI / evaluator) cùng đọc ghi qua một giao kèo.
- Đề cũng nói "mcp-memory là server thú vị nhất của bài này" — đây là chỗ lấy điểm tiêu chí 3.

Điểm đánh đổi phải nói thật: MCP thêm một bước JSON-RPC mỗi lần gọi tool (stdio local, dự kiến vài ms; **phải đo**, mục 4).

## 2. Thiết kế

### 2.1 Hai server

```
harness (LangGraph)                       mcp-memory  (FastMCP, stdio, cùng máy)
  start_call ──► memory.get_brief ───────►  build_brief trên Postgres + freshness check
  LLM tools  ──► memory.search ──────────►  đọc profile / episodes (read-only cho LLM)
  end_call   ──► memory.consolidate ─────►  consolidate v2 (C.1-B)
             ──► memory.forget ──────────►  QT-06
                                           mcp-catalog (FastMCP, stdio)
  LLM tools  ──► catalog.search, inventory.check, pricing.get_quote,
                 order.create / status / update, schedule.callback,
                 handoff.transfer, crm.get_customer  ──► eval/mock_tools.py (không sửa)
```

- **`mcp-memory`** (`mcp_servers/memory/server.py`): tool `get_brief(customer, on)`, `consolidate(session_id, customer, channel, on, transcript, tool_events, turn_notes)`, `profile_get(customer_id, on)`, `profile_set(customer_id, key, value, on, session_id)`, `episodes_recent(customer_id, limit)`, `search(customer_id, query)`, `forget(customer_id, on)`. Server mở pool Postgres của `core/memory`. Logic không chuyển đi đâu, chỉ bọc.
- **`mcp-catalog`** (`mcp_servers/catalog/server.py`): 9 tool BTC đúng tên có dấu chấm trong `tools.schema.json` (`catalog.search`…). Trạng thái mock (`_ORDERS`, `_ONCE_USED`) nằm trong process server → một server cho một lần chạy eval; baseline và full chạy server riêng.
- Đề cho hai lựa chọn tên: `mcp-catalog` hoặc `mcp-crm`. Chọn `mcp-catalog` và đặt `crm.get_customer` trong đó, vì CRM seed của BTC nằm cùng `mock_tools.py`; ghi rõ trong tài liệu.

### 2.2 Harness giữ gì

Những thứ hiện nằm trong `core/loop/tools.py` là **chính sách của harness**, không phải của server, nên giữ ở lớp wrapper mỏng phía client:
- điền `on` từ `CallState`; điền `customer_phone` / `address` từ vault (C.1-A);
- `_offered`: `order.create` chỉ với SKU đã báo giá trong cuộc hoặc trong brief;
- lọc `crm.get_customer` / `order.status` theo khách đang nói (không lộ dữ liệu người khác);
- bỏ field `_…` nội bộ khỏi kết quả (server cũng bỏ, hai lớp);
- đổi tên `.` ↔ `__` vì OpenAI-style function name không nhận dấu chấm.

Cách nối: `langchain-mcp-adapters` `MultiServerMCPClient` giữ session stdio mở suốt tiến trình (không spawn mỗi lần gọi). `build_tools()` lấy tool từ client rồi bọc chính sách trên. `CallAgent` nhận `memory_client` thay cho `db.long_term_memory`; `memory_enabled=False` = không có client.

### 2.3 Phân quyền đọc / ghi (rẻ, làm luôn)

LLM chỉ thấy `memory.search` (đọc). `get_brief`, `consolidate`, `profile_set`, `forget` chỉ harness gọi. Trong `mcp-catalog`, `order.*`, `schedule.callback`, `handoff.transfer` là tool ghi; log mỗi lần ghi kèm `session_id`. Đây là điểm M2 "phân quyền theo tool" nhưng chi phí gần bằng 0 khi đã tách server.

### 2.4 Lỗi

- Server không trả lời trong `MCP_TOOL_TIMEOUT` (mặc định 5 s): wrapper trả `{"error": "tool_timeout"}` — LLM đã có luật "tool lỗi: nói em kiểm tra lại, không bịa".
- `mcp-memory` chết lúc `start_call`: brief `{}`, cuộc gọi chạy như khách mới, log cảnh báo. Lúc `end_call`: ghi `episodes.summary NULL`? Không được vì không có server → ghi vào file `pending_consolidate.jsonl` để sweep (C.1-B) chạy lại.
- Client tự reconnect một lần rồi mới báo lỗi.

## 3. Việc cần làm

1. `mcp_servers/catalog/server.py` (FastMCP) + test gọi in-process (`fastmcp.Client(server)`): cùng input cho cùng output với `btc.TOOLS` — tái dùng test có sẵn trong `core/loop/tests`.
2. `mcp_servers/memory/server.py` + test: `get_brief` ra cùng dict với `build_brief`; `consolidate` ra cùng `ConsolidateResult` (sau C.1-B).
3. `core/loop/tools.py` → wrapper trên MCP client; `app.CallAgent` dùng `memory_client`; `gateway/cli.py` khởi động hai server (stdio) và đóng khi thoát; `.env` thêm `MCP_TOOL_TIMEOUT`.
4. Chạy lại toàn bộ test + 7 kịch bản mẫu tay; kết quả phải như trước MCP.
5. **Đo**: 100 lần `pricing.get_quote` trực tiếp vs qua MCP, p50 / p95; 20 lần `get_brief`; ghi vào `docs/architecture/mcp.md`.
6. `docs/architecture/mcp.md`: sơ đồ, lý do chọn MCP thay A2A (mục 1), bảng tool read / write, cách xử lý lỗi, số đo. README cập nhật cách chạy.

Tiêu chí xong: 2 server chạy được từ README; `harness-chat` đi qua MCP; test xanh; overhead đo được và ≤ 20 ms p95 mỗi lần gọi (nếu lớn hơn thì xem lại transport trước khi chấp nhận).

## 4. Không làm

- A2A / multi-agent, Router agent.
- `mcp-order`, `mcp-knowledge` (M2). RAG vẫn là node `retrieve` trong graph.
- MCP server ngoài đời (Google Calendar, Sheets) — điểm thưởng, chỉ khi M1 xong.
