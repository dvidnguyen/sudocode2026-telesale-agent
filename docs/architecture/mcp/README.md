# MCP: hệ thống nghiệp vụ và bộ nhớ khách thành hai server

> Trạng thái: đã chạy trên nhánh `feat/c1-pii-observe-dataset-quality` (PR #19) · Cập nhật: 2026-12-09
> Tài liệu cho cả team. Phần 1 trả lời "để làm gì", phần 2 là sơ đồ, phần 3–4 liệt kê đúng những gì được đóng gói, phần 5 là chỗ harness giữ lại, phần 6 lỗi, phần 7 số đo, phần 8 cách chạy và sửa.

**Đọc nhanh trong một phút**
- Đề C.3 cho chọn: **MCP** (đóng gói hệ thống nghiệp vụ thành server) hoặc **A2A** (nhiều agent phối hợp). Chọn MCP vì thứ cần chia sẻ trong bài này là *dữ liệu và hành động* (CRM, giá, kho, đơn, bộ nhớ khách), không phải *quyết định* giữa nhiều bộ não.
- Hai server, cùng SDK chính thức `mcp` 1.30 (FastMCP), chạy stdio: `mcp-catalog` bọc `eval/mock_tools.py` của BTC không sửa; `mcp-memory` bọc `core/memory` trên Postgres (server bắt buộc của đề).
- M2 (2026-11-18) thêm hai server nữa: `mcp-knowledge` (RAG chính sách, mục 4b) và `mcp-order` (tách 3 tool đơn hàng khỏi catalog, mục 3b).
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

![MCP](mcp.png)

**Nửa trên: tool đi qua đâu.** Agent gọi tool → tool wrapper của harness (điền ngày, SĐT, chặn SKU chưa báo giá) → MCP client → bốn server stdio. `mcp-catalog` và `mcp-order` bọc mock tool của BTC, không sửa logic; `mcp-memory` đọc ghi bộ nhớ khách trên Postgres; `mcp-knowledge` tìm chính sách trên Qdrant.

**Nửa dưới: Agentic RAG trong `mcp-knowledge`.**
- **Ingest một lần:** 14 file chính sách → 99 chunk → index BM25 + ColBERT → Qdrant.
- **Mỗi lượt:** câu khách (ghép thêm lượt trước nếu câu ngắn) → BM25 lấy 15 chunk khớp từ khoá (mã, số) → ColBERT xếp lại theo nghĩa, giữ 5 → gắn nhãn (bản cũ có nhãn, đoạn nội bộ không bao giờ đưa ra) → prompt của agent.
- **Agent tự quyết đủ chưa.** Chưa đủ thì gọi `policy__search` với câu hỏi viết lại, quay về bước tìm. Vẫn không có thì nói "hiện em chưa có thông tin về…" (PB-05 trong `config/playbook.md`), không suy từ hiểu biết chung.

Chi tiết RAG (vì sao BM25 + ColBERT, số đo Recall): [../rag/README.md](../rag/README.md).

Sửa sơ đồ: mở `mcp.drawio` bằng draw.io, xuất lại `mcp.png`.

## 3. `mcp-catalog` — `mcp_servers/catalog/server.py`

Bọc 9 hàm trong `BTC-Data-Vong1-TEAMS/eval/mock_tools.py`, logic BTC không sửa. Tên tool theo `schemas/tools.schema.json`, `__` thay `.` (MCP khuyến nghị tên `[A-Za-z0-9_-]`; trace writer map lại `catalog.search`). Tham số là của BTC, kể cả `on` và `customer_phone`: server không biết "cuộc gọi" là gì.

| Tool | Loại | Ghi chú |
|---|---|---|
| `crm__get_customer(phone, zalo_id, fb_id)` | đọc | trả cả `ambiguous` khi SĐT chung |
| `catalog__search(query, category, sku, max_price_vnd, min_room_area_m2, include_discontinued)` | đọc | giá niêm yết |
| `inventory__check(sku, on)` | đọc | theo ngày |
| `pricing__get_quote(sku, on, qty, customer_phone, address, basket_skus)` | đọc | KM có lợi nhất; field `_internal_*` bị bỏ |
| `pricing__quote_order(lines, on, customer_phone, address)` | đọc | giá từng máy của đơn nhiều dòng (BTC 11/2026) |
| `schedule__callback(customer_phone, callback_at, note)` | ghi | `moved_from` khi rơi ngày nghỉ |
| `handoff__transfer(brief)` | ghi | brief theo `handoff_brief.schema.json` |
| `reset_state()` | admin | xoá đơn / lịch / ticket / KM 1 lần (cả phía `mcp-order`); đầu mỗi lần chạy eval; không bind cho LLM |

Ba tool đơn hàng (`order__create`, `order__status`, `order__update`) chuyển sang `mcp-order` từ 2026-11-18 (mục 3b).

Lỗi: exception trong hàm BTC → `{"error": "tool_failed", "detail": …}` **trong kết quả** (không phải MCP error) để agent đọc được.

## 3b. `mcp-order` (đơn hàng) — `mcp_servers/order/server.py` (2026-11-18, đề C.3 M2)

| Tool | Loại | Ghi chú |
|---|---|---|
| `order__create(customer_phone, on, sku, qty, price_vnd, promo_code, payment, address, basket_skus, lines)` | ghi | một sản phẩm hoặc nhiều dòng; lỗi nghiệp vụ trong kết quả: `out_of_stock`, `price_mismatch` (kèm `expected_units`), `cod_limit_exceeded` |
| `order__status(order_id, customer_phone)` | đọc | đơn cũ trong CRM và đơn vừa tạo |
| `order__update(order_id, action, on, new_variant_sku, reason)` | ghi | `exchange_size`, `exchange_product`, `return`, `update_address`. Không có xoá đơn: huỷ hay trả đều là `update` |

Harness chọn server theo tên tool (`core/mcp/proxies.py: server_for`: `order__*` → `order`, còn lại → `catalog`). Luật chính sách của harness (chỉ đặt SKU đã báo giá, lọc đơn theo khách, che SĐT) giữ nguyên.

**Trạng thái dùng chung — `core/btc/state.py`.** Mock BTC giữ đơn, KM đã dùng, lịch gọi lại và ticket trong biến của module, và các tool đọc chéo của nhau:
- `crm__get_customer` (catalog) trả kèm đơn mà `order__create` vừa tạo.
- `pricing__get_quote` (catalog) xem KM "1 lần/khách" đã dùng chưa (`_ONCE_USED`, do `order__create` ghi).
- `order__update` (order) và `handoff__transfer` (catalog) cùng thêm vào `_TICKETS`: mã `HT000n` đếm cả hai, phí đổi lần 2 (60.000đ) đếm ticket đổi trước đó.

Hai process thì không chung biến được, nên trạng thái nằm ở bảng Postgres `btc_state(kind, seq, data)`:
- Trước mỗi lần gọi tool, server nạp toàn bộ bảng vào module BTC. Sau khi gọi, server ghi thêm những dòng mới (chỉ thêm, vì BTC không bao giờ sửa hay xoá một mục).
- Cả bước nạp, gọi và ghi nằm trong một transaction, giữ một advisory lock theo schema. Nhờ vậy hai server, hoặc hai cuộc gọi cùng lúc trên gateway, không bao giờ cấp trùng mã `OD` / `CB` / `HT`.
- Cột `json` (không phải `jsonb`) giữ đúng thứ tự key của BTC. `_ONCE_USED` đọc lại thành tuple, nếu để list thì phép so của BTC không bao giờ khớp.
- Postgres lỗi thì tool trả `{"error": "state_unavailable"}`, không trả kết quả từ trạng thái cũ.
- Không có `HARNESS_POSTGRES_URI` (test, `in_memory_client`): hai server dựng trên **cùng một** module BTC (`btc_servers`), không cần DB.

Hệ quả cần biết:
- **Đơn còn nguyên qua restart gateway** (trước đây mất hết). Demo cuộc 3 "gọi lại đổi size" an toàn hơn.
- Cũng vì thế, KM "1 lần/khách" đã dùng trong lúc thử trên DB dev sẽ **còn tính** ở lần demo sau. Muốn về trạng thái sạch: gọi tool admin `reset_state` của catalog, hoặc `DELETE FROM btc_state;` trên DB dev.
- Eval: mỗi kịch bản có schema Postgres riêng (runner truyền `HARNESS_POSTGRES_URI` cho mọi server), nên vẫn tách biệt như cũ.

Pilot so sánh với cách cũ (một module, một process): `docs/eval/reports/2026-11-18/order-split-2026-11-18.md`.

## 4. `mcp-memory` — `mcp_servers/memory/server.py`

Bọc `core/memory` (profile, episodes, events, QT-06, consolidate). Lifespan mở một pool Postgres (`HARNESS_POSTGRES_URI`), tạo bảng nếu thiếu. Server **không gọi LLM**: lần trích cuối cuộc chạy ở harness bằng model của vai `extractor` (`extract_call` trong `core/memory/consolidate.py`), kết quả gửi kèm trong `extracted`. Vì vậy subprocess không nhận key model nào (`core/mcp/servers.py` chỉ truyền URI Postgres, data root, đường dẫn log).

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
| `memory__consolidate(session_id, customer, channel, on, messages, turn_notes, address_map, extracted)` | ghi, có log | `end_call` |
| `memory__forget(customer_id, on)` | ghi, có log | QT-06 |

`messages` đi dưới dạng `messages_to_dict` của LangChain. `address_map` chỉ gồm token `[ADDRESS_n]` → chuỗi thật (để `profile_facts.address` lưu địa chỉ thật trong kho nội bộ, còn mọi text giữ token). Server chạy local cùng máy; nếu sau này tách máy thì đây là chỗ cần cân nhắc lại.

## 4b. `mcp-knowledge` (RAG chính sách / FAQ) — `mcp_servers/knowledge/server.py` (2026-11-18, đề C.3 M2)

**Vì sao tách ra MCP khi node `retrieve` đã làm được việc.** Chất lượng không đổi: server dùng đúng `QdrantRetriever` mà agent vẫn chạy (BGE-M3 + Qdrant, không trả chunk nội bộ, chỉ trả bản cũ khi câu hỏi nhắc đến chính sách cũ). Thứ thay đổi là ai giữ model và ai được gọi:
- BGE-M3 chỉ nạp **một lần** trong server, thay vì gateway, runner eval và trang Tri thức mỗi nơi tự nạp.
- Copilot cho nhân viên (nhánh `feat/bonus-assist`) và client MCP khác (Inspector, Claude Desktop) gọi chung được.
- Đây là ví dụ cho phần "phân quyền theo tool" của đề: server chỉ có tool đọc.

| Tool | Loại | Dùng bởi |
|---|---|---|
| `knowledge__search(query, variant?)` | đọc | node `retrieve` (tìm sẵn mỗi lượt) và tool `policy__search` của agent, qua `KnowledgeProxy` |
| `knowledge__candidates(query, variant?, k)` | đọc | trang Tri thức, mục "Thử tìm": các kết quả thô trước khi lọc, để giải thích vì sao một chunk bị loại |
| `knowledge__reindex(variant?)` | admin | C.5 publish: nhúng lại file chunk vào Qdrant bằng model server đang giữ; không bind cho LLM |

- Phần che số liệu nội bộ (`docs_block`) và ghi chú phiên bản (`version_note`) vẫn nằm ở agent. Server chỉ trả tài liệu.
- Tìm lỗi hoặc timeout thì trả `docs: []`, agent trả lời không có tài liệu, giống hành vi cũ.
- Server nạp sẵn model của biến thể `HARNESS_RAG` trước khi nhận yêu cầu (client chờ tối đa 60 s lúc khởi động).
- Metadata chunk (`kb_chunk_meta`: ẩn, nội bộ, hết hiệu lực, bản viết lại; sửa ở trang Tri thức và khi C.5 publish) được server đọc thẳng từ Postgres ở mỗi lần tìm, giống `app.state.kb_meta` của gateway ở chế độ in-process. Đọc lỗi thì dùng bản đọc được gần nhất.

Công tắc `HARNESS_RAG_VIA=mcp|inproc` (`core/mcp/servers.py: rag_via`):

| Chạy ở đâu | Khi `mcp` | Khi `inproc` |
|---|---|---|
| Gateway và CLI | thêm server `knowledge` vào cùng `MCPClient` | như trước |
| Runner eval | **một** server knowledge dùng chung cho cả run (server catalog và memory thì mỗi kịch bản một cặp) | như trước |

Số đo so sánh hai chế độ: `docs/eval/reports/2026-11-18/rag-via-mcp-2026-11-18.md`.

## 4c. MCP ngoài: Google Calendar và Google Sheets — `core/integrations/` (2026-11-18, điểm thưởng)

Đề: "Kết nối MCP server **có sẵn ngoài đời** (Google Calendar cho lịch gọi lại, Google Sheets/Notion cho bảng giá)". Khác 4 server ở trên (team tự viết), đây là server **người khác viết**, cắm vào harness.

| | Google Calendar | Google Sheets |
|---|---|---|
| Server | `@cocal/google-calendar-mcp@2.8.1` ([nspady](https://github.com/nspady/google-calendar-mcp)), chạy bằng `npx` | `mcp-google-sheets@0.6.3` ([xing5](https://github.com/xing5/mcp-google-sheets)), chạy bằng `uvx`, ghim `mcp<2` |
| Tool bật | `get-freebusy`, `create-event`, `update-event`, `delete-event`, `list-events` (`manage-accounts` server luôn bật, harness không gọi) | `list_sheets`, `get_sheet_data`, `create_sheet`, `update_cells` |
| Xác thực | Service account, `GOOGLE_SERVICE_ACCOUNT_KEY`; lịch "Gọi lại – Team sale" chia sẻ cho service account ("Make changes to events") | Cùng service account, `SERVICE_ACCOUNT_PATH`; file bảng giá chia sẻ cho service account (Editor) |
| Dùng để | (A) mỗi lịch gọi lại thành sự kiện 15 phút trên lịch team; (C) kiểm khung giờ còn trống khi đặt lịch | Bảng giá shop: đổ từ `products.json`, đối chiếu định kỳ với catalog |

**Không chung `MCPClient` với agent.** Hai server chạy trên client riêng (`core/integrations/google.py: Google`), khởi động nền sau khi gateway lên: lần đầu `npx` / `uvx` tải gói mất vài chục giây, mạng lỗi thì chỉ phần tích hợp tắt, agent vẫn chạy. Không có biến trong `.env` thì cả hai tắt. `run_eval`, CLI và regression C.5 không bật, nên luồng chấm của BTC không đổi.

**Không cho LLM gọi trực tiếp.** Agent vẫn chỉ thấy tool BTC; harness gọi Google ở hai chỗ:
- (C) `schedule__callback` (`core/agent/tools.py: _busy_slot`): trước khi đặt, hỏi `get-freebusy` khung giờ khách nói. Khung đã đủ `CALLBACK_SLOT_CAPACITY` (mặc định 1 / 15 phút, chưa có phân bổ nhân viên) thì trả `{"error": "slot_busy", "free": [3 giờ trống gần nhất trong giờ làm việc LN-01 / LN-02]}`, **chưa đặt**; agent hỏi khách. Khách vẫn muốn giờ cũ thì agent gọi lại đúng giờ đó và lần này được đặt. Guard không ép gọi `schedule__callback` sau `slot_busy` trong cùng lượt (tránh model tự chọn giờ khách chưa đồng ý). Lịch lỗi / chậm quá 3 s → đặt như không có tích hợp. Đo 2026-11-18 trên lịch thật: `get-freebusy` p50 379 ms, max 1,26 s (10 lần).
- (A) `calendar_sync.CallbackMirror` (nền, sau lượt): đọc dòng `callback` trong `btc_state` → `create-event`.
  - Bật bằng `GOOGLE_CALENDAR_SYNC=on` (mặc định tắt). Lần chạy đầu ghi mốc thời gian: chỉ lịch đặt **sau** mốc được đẩy lên, lịch thử cũ trong DB dev không tràn lên lịch thật.
  - Khoá = mã lịch + thời điểm ghi dòng `btc_state` (BTC đánh số lại từ CB0001 sau reset); event id suy ra từ khoá nên chạy lại không tạo trùng. Lỗi thì thử lại tối đa 5 lần.
  - Gửi đi: mã khách, 4 số cuối SĐT, mã lịch, giờ. Không tên, không SĐT đầy đủ, không ghi chú tự do (ghi chú có thể chứa địa chỉ).
  - Cùng một cuộc đặt lại giờ khác: dời sự kiện cũ (`update-event`). Khác cuộc: mỗi lần đặt là một sự kiện (BTC không có khái niệm "cùng một lịch").
  - Ngày trong kịch bản là ngày BTC (10/2026), nên sự kiện demo nằm ở tháng 10/2026 trên lịch.
- Sheets (`price_sheet.py`): `python -m core.integrations.price_sheet --seed` ghi tab `bang_gia` (một dòng mỗi SKU bán được, giá niêm yết + chênh biến thể; hỏi trước khi ghi; không đụng tab khác). Gateway đối chiếu mỗi `PRICE_CHECK_MINUTES` phút: khớp / lệch / thiếu / thừa / không đọc được. **Agent không báo giá từ Sheet**: giá nói với khách vẫn từ `pricing__get_quote` (mcp-catalog) vì KM theo ngày, 1 lần/khách, AIR-2ND-50 là logic BTC chấm chéo.

Gateway: `GET /integrations` (trạng thái, số sự kiện đã lên lịch, kết quả đối chiếu), `POST /integrations/price-check`, `POST /integrations/calendar/sync`, `POST /integrations/calendar/reset` (supervisor: xoá các sự kiện gateway đã tạo, dời mốc; dọn demo thì kèm `DELETE FROM btc_state`). Dashboard tab Vận hành có hai dòng Google trong khung ticket. `scripts/check_env.py` báo biến nào đã có.

Đã cân nhắc MCP chính chủ của Google (`calendarmcp.googleapis.com`, `sheetsmcp.googleapis.com`): Developer Preview (phải xin vào chương trình), chỉ OAuth theo người dùng, tài liệu không nói hỗ trợ service account; chưa hợp với gateway chạy nền. Lớp `Calendar` / `PriceSheet` gom tên tool một chỗ, đổi server sau chỉ sửa ở đó.

Cài đặt cho máy mới: tạo Google Cloud project, bật Calendar API + Sheets API + Drive API, tạo service account + key JSON (để ngoài repo, `chmod 600`), chia sẻ lịch và file Sheet cho email service account, điền 4 biến trong `.env.example` (mục MCP ngoài). Key JSON chỉ chuyển qua kênh riêng, không qua git / chat.

## 5. Harness giữ gì — `core/agent/tools.py`, `core/mcp/`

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
| Thêm tool nghiệp vụ | `mcp_servers/catalog/server.py` hoặc `mcp_servers/order/server.py` (đơn hàng) (bọc hàm) + wrapper chính sách trong `core/agent/tools.py`; tool đơn hàng mới đặt tên `order__*` để `server_for` định tuyến đúng |
| Cho LLM thêm tool đọc của memory | `core/agent/tools.py: build_tools(memory=True)` |
| Đổi backend memory | `mcp_servers/memory/server.py` lifespan; proxy phía harness không đổi |
| Timeout, env truyền cho server | `.env` `MCP_TOOL_TIMEOUT`; `core/mcp/servers.py: PASS_ENV` |
| SDK v2 (`MCPServer`, `mcp.Client`) | đổi import theo https://py.sdk.modelcontextprotocol.io/migration; pin hiện tại `mcp>=1.30,<2` |

Không dùng `langchain-mcp-adapters` (đã ngừng bảo trì) hay `langchain[mcp]` (beta, kéo thêm gói `fastmcp` khác): wrapper tự gọi `ClientSession.call_tool` của SDK chính thức, vì lớp chính sách phải ở harness nên adapter tự động không bớt được gì.
