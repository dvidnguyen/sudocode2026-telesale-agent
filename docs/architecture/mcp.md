# MCP: hệ thống nghiệp vụ và bộ nhớ khách thành hai server

> Trạng thái: đã chạy trên nhánh `feat/c1-pii-observe-dataset-quality` (PR #19) · Cập nhật: 2026-11-07
> Tài liệu cho cả team. Phần 1 trả lời "để làm gì", phần 2 là sơ đồ, phần 3–4 liệt kê đúng những gì được đóng gói, phần 5 là chỗ harness giữ lại, phần 6 lỗi, phần 7 số đo, phần 8 cách chạy và sửa.

**Đọc nhanh trong một phút**
- Đề C.3 cho chọn: **MCP** (đóng gói hệ thống nghiệp vụ thành server) hoặc **A2A** (nhiều agent phối hợp). Chọn MCP vì thứ cần chia sẻ trong bài này là *dữ liệu và hành động* (CRM, giá, kho, đơn, bộ nhớ khách), không phải *quyết định* giữa nhiều bộ não.
- Hai server, cùng SDK chính thức `mcp` 1.30 (FastMCP), chạy stdio: `mcp-catalog` bọc `eval/mock_tools.py` của BTC không sửa; `mcp-memory` bọc `core/memory` trên Postgres (server bắt buộc của đề).
- Agent, graph, prompt, guard không đổi. Đổi duy nhất: hàm được gọi ở đâu. Lớp chính sách (điền ngày / SĐT, chặn SKU chưa báo giá, lọc theo khách, che SĐT) **vẫn ở harness**.
- Overhead đo được: mỗi lần gọi tool qua stdio p95 **0,87 ms** (ngưỡng đặt 20 ms); khởi động server 345 ms.

---

## 1. MCP để làm gì ở đây

MCP (Model Context Protocol) là giao kèo giữa *client* (agent) và *những thứ nó được gọi*: server khai báo danh sách tool + schema (`tools/list`), client gọi (`tools/call`) qua JSON-RPC. Server bị động, không tự gọi gì.

Trong project, "bên ngoài" của agent là **hệ thống nghiệp vụ của shop** và **kho bộ nhớ khách**. Trước C.3 chúng là `import mock_tools` và `import core.memory` trong cùng process. Sau C.3:

| Được gì | Cụ thể |
|---|---|
| Đổi backend không đụng agent | Hôm nay mock BTC; ngày chấm BTC cắm mock của họ; sau này CRM / ERP thật. Agent chỉ biết tên tool và schema |
| Bộ nhớ là dịch vụ dùng chung | Runner eval (C.4), UI timeline (C.6), evaluator (C.5), MCP Inspector / Claude Desktop cùng gọi `mcp-memory` với cùng luật và log |
| Phân quyền + log | LLM chỉ được bind tool đọc (`memory__search`, `catalog__search`…); tool ghi có log mỗi lần gọi (`memory.write`, `MCP_MEMORY_WRITE_LOG`) |
| Điểm tiêu chí 3 | ≥ 2 server, có `mcp-memory` bắt buộc |

Không được gì: RQR / TSR / HR không đổi. MCP là kiến trúc và điểm chấm, không phải năng lực agent.

**Vì sao không A2A.** A2A là nhiều agent tự chủ (mỗi cái một LLM, mục tiêu riêng) giao việc cho nhau. Bài này có một agent; các "vai" đề gợi ý (Router, Memory agent, Policy agent) ở đây là **code tất định** (`identify`, `build_brief`, `guard`) — nhanh, đo được. Biến chúng thành agent LLM nghĩa là thêm ≥ 1 lần gọi LLM nối tiếp mỗi lượt (TTFT ≤ 3 s không chịu nổi) và phải chứng minh "chia sẻ trạng thái thật" — thứ một graph với state chung đã có. A2A chỉ đáng khi có tác nhân độc lập thật (M2: QA / Evaluator agent chấm cuộc gọi offline).

## 2. Sơ đồ

![MCP](mcp/mcp-architecture.svg)

Sinh lại: `python docs/architecture/mcp/diagrams.py docs/architecture/mcp`.

## 3. `mcp-catalog` — `mcp_servers/catalog/server.py`

Bọc 9 hàm trong `BTC-Data-Vong1-TEAMS/eval/mock_tools.py`, logic BTC không sửa. Tên tool theo `schemas/tools.schema.json`, `__` thay `.` (MCP khuyến nghị tên `[A-Za-z0-9_-]`; trace writer map lại `catalog.search`). Tham số là của BTC, kể cả `on` và `customer_phone`: server không biết "cuộc gọi" là gì.

| Tool | Loại | Ghi chú |
|---|---|---|
| `crm__get_customer(phone, zalo_id, fb_id)` | đọc | trả cả `ambiguous` khi SĐT chung |
| `catalog__search(query, category, sku, max_price_vnd, min_room_area_m2, include_discontinued)` | đọc | giá niêm yết |
| `inventory__check(sku, on)` | đọc | theo ngày |
| `pricing__get_quote(sku, on, qty, customer_phone, address, basket_skus)` | đọc | KM có lợi nhất; field `_internal_*` bị bỏ |
| `order__status(order_id, customer_phone)` | đọc | |
| `order__create(customer_phone, sku, on, qty, price_vnd, promo_code, payment, address, basket_skus)` | ghi | lỗi nghiệp vụ trả trong kết quả: `out_of_stock`, `price_mismatch`, `cod_limit_exceeded` |
| `order__update(order_id, action, on, new_variant_sku, reason)` | ghi | |
| `schedule__callback(customer_phone, callback_at, note)` | ghi | `moved_from` khi rơi ngày nghỉ |
| `handoff__transfer(brief)` | ghi | brief theo `handoff_brief.schema.json` |
| `reset_state()` | admin | xoá đơn / lịch / ticket / KM 1 lần; đầu mỗi lần chạy eval; không bind cho LLM |

Lỗi: exception trong hàm BTC → `{"error": "tool_failed", "detail": …}` **trong kết quả** (không phải MCP error) để agent đọc được. Trạng thái mock (`_ORDERS`…) nằm trong process server: baseline và full chạy hai server riêng là tách biệt tự nhiên.

## 4. `mcp-memory` — `mcp_servers/memory/server.py`

Bọc `core/memory` (profile, episodes, events, QT-06, consolidate). Lifespan mở một pool Postgres (`HARNESS_POSTGRES_URI`), tạo bảng nếu thiếu. Extractor LLM (DeepSeek) chạy **trong process server**, nên subprocess cần `DEEPSEEK_API_KEY` (`core/mcp/servers.py` truyền đúng các biến cần).

| Tool | Loại | Dùng bởi |
|---|---|---|
| `memory__profile(customer_id, on)` | đọc | `build_brief` qua proxy |
| `memory__profile_history(customer_id, key)` | đọc | debug, UI |
| `memory__episodes(customer_id, limit)` · `memory__episode(session_id)` | đọc | brief, UI |
| `memory__events(customer_id, types)` · `memory__open_items(customer_id)` | đọc | brief |
| `memory__timeline(session_id)` | đọc | UI dòng thời gian (C.6) |
| `memory__forgotten_on(customer_id)` | đọc | brief (QT-06) |
| `memory__brief(customer_id, on, name, honorific)` | đọc | Call Brief **tính sẵn** từ bộ nhớ (`precomputed_parts`): cuộc trước, fact, sản phẩm đã báo, rào cản, `must_not_ask`; `freshness_checked: false`. UI / client khác dùng thẳng; harness dùng `build_brief` = phần này + CRM seed + giá / tồn kho hôm nay qua catalog |
| `memory__search(customer_id, query, limit)` | đọc | **LLM** (tool duy nhất của memory mà agent được bind) |
| `memory__consolidate(session_id, customer, channel, on, messages, turn_notes, address_map)` | ghi, có log | `end_call` |
| `memory__forget(customer_id, on)` | ghi, có log | QT-06 |

`messages` đi dưới dạng `messages_to_dict` của LangChain. `address_map` chỉ gồm token `[ADDRESS_n]` → chuỗi thật (để `profile_facts.address` lưu địa chỉ thật trong kho nội bộ, còn mọi text giữ token). Server chạy local cùng máy; nếu sau này tách máy thì đây là chỗ cần cân nhắc lại.

## 5. Harness giữ gì — `core/loop/tools.py`, `core/mcp/`

| Giữ ở harness | Vì sao |
|---|---|
| Điền `on`, `customer_phone` (từ `state.customer` hoặc `phone_ref` → vault), địa chỉ thật từ vault | server không biết cuộc gọi, không được giữ PII của cuộc |
| `order__create` chỉ với SKU đã báo giá trong cuộc hoặc trong brief | luật "giá phải từ tool" là của agent |
| Lọc `crm__get_customer` / `order__status` theo khách đang nói | luật PB-08 không lộ dữ liệu người khác |
| Che SĐT trong kết quả tool bằng token | LLM không được thấy số thật |
| LLM chỉ bind tool đọc của memory | phân quyền |

`core/mcp/client.py` (`MCPClient`): session theo tên server, chạy trên thread + event loop riêng, nên gọi được từ code async (`await client.call`) lẫn code sync đang nằm trong graph (`client.call_sync`: tra CRM lúc nhận diện, kiểm tra tính mới cho brief). `core/mcp/proxies.py`: `catalog_tools()` trả dict kiểu `TOOLS` của BTC; `MemoryProxy` có đúng dáng `LongTermMemory` nên `build_brief` không đổi cách gọi. `core/memory/brief.py` tách thành `read_memory()` (phần tính sẵn, server trả qua `memory__brief`) và phần kiểm tra tính mới (harness, cần catalog). `CallAgent(mcp=…)`: có server `memory` → `MemoryProxy`, không thì long-term memory trực tiếp (test); không truyền `mcp` → catalog in-process.

## 6. Lỗi

| Tình huống | Hành vi |
|---|---|
| Tool quá `MCP_TOOL_TIMEOUT` (mặc định 5 s) | `{"error": "tool_timeout"}` → prompt dặn agent nói sẽ kiểm tra lại, không bịa |
| Lỗi nghiệp vụ BTC | `{"error": "out_of_stock" …}` như trước |
| Server chết giữa cuộc (transport đóng) | `MCPClient.call` khởi động lại **đúng server đó** một lần (mỗi server một task riêng) rồi gọi lại; vẫn lỗi → `ToolError` → wrapper trả `{"error": "tool_error"}` |
| Server trả `isError` (tool không tồn tại, lỗi ngoài hàm BTC) | `ToolError` → `{"error": "tool_error"}` |
| `mcp-memory` không khởi động được | `MCPClient.start()` ném lỗi ngay lúc mở (không chạy mù); CLI báo và dừng |
| `end_call` không ghi được (memory down / timeout) | cuộc gọi được xếp vào `logs/pending_consolidate.jsonl` (message chỉ chứa token, kèm map địa chỉ của cuộc); `python -m core.memory.sweep --pending` ghi lại qua server, xoá dòng đã xong |
| Khách hỏi lịch sử khi chưa nhận diện | `memory__search` trả `hits: []` kèm lý do, không tra |

Test: `test_call_reconnects_once_after_the_server_went_away`, `test_end_call_queues_the_write_when_memory_is_down_and_sweep_replays_it`.

## 7. Số đo (máy dev, 2026-11-07, `pricing__get_quote`, 100 lần sau 3 lần warm-up)

| Cách gọi | p50 | p95 |
|---|---|---|
| Gọi hàm trực tiếp | 0,01 ms | 0,01 ms |
| MCP in-memory (test) | 0,43 ms | 0,50 ms |
| MCP stdio subprocess | 0,82 ms | 0,87 ms |

Khởi động `mcp-catalog` stdio: 345 ms (một lần mỗi process). So với một lượt agent 1,2–4,5 s thì overhead không đo được ở phía khách.

## 8. Chạy, xem, sửa

```bash
.venv/bin/harness-chat --phone 0984726714 --rag none   # CLI tự spawn hai server stdio
uv run --with "mcp[cli]" mcp dev mcp_servers/catalog/server.py   # MCP Inspector: xem tool, gọi thử
python -m mcp_servers.memory.server                     # chạy tay (cần HARNESS_POSTGRES_URI)
LANGSMITH_TRACING=false .venv/bin/pytest -q mcp_servers # 12 test: in-memory + 1 ca stdio thật (cần DEEPSEEK_API_KEY)
```

| Muốn | Mở |
|---|---|
| Thêm tool nghiệp vụ | `mcp_servers/catalog/server.py` (bọc hàm) + wrapper chính sách trong `core/loop/tools.py` |
| Cho LLM thêm tool đọc của memory | `core/loop/tools.py: build_tools(memory=True)` |
| Đổi backend memory | `mcp_servers/memory/server.py` lifespan; proxy phía harness không đổi |
| Timeout, env truyền cho server | `.env` `MCP_TOOL_TIMEOUT`; `core/mcp/servers.py: PASS_ENV` |
| SDK v2 (`MCPServer`, `mcp.Client`) | đổi import theo https://py.sdk.modelcontextprotocol.io/migration; pin hiện tại `mcp>=1.30,<2` |

Không dùng `langchain-mcp-adapters` (đã ngừng bảo trì) hay `langchain[mcp]` (beta, kéo thêm gói `fastmcp` khác): wrapper tự gọi `ClientSession.call_tool` của SDK chính thức, vì lớp chính sách phải ở harness nên adapter tự động không bớt được gì.
