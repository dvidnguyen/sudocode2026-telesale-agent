# Pipeline đầy đủ: từ lúc nhận input đến khi ghi bộ nhớ

> Trạng thái: đúng với code trên nhánh `feat/c1-pii-observe-dataset-quality` · Cập nhật: 2026-11-07
> Tài liệu cho cả team. Đọc từ trên xuống: toàn cảnh một cuộc gọi, rồi từng bước với file / hàm, dữ liệu vào ra và ví dụ thật. Chi tiết từng phần có tài liệu riêng: `harness-graph.md` (graph, guard, fallback), `identity.md` (khách là ai), `rag.md` (RAG chính sách).

**Đọc nhanh trong một phút**
- Một cuộc gọi = `start_call` (khách là ai + Call Brief) → nhiều lần `respond` (mỗi lượt khách) → `end_call` (ghi long-term memory). Tất cả qua `CallAgent` trong `app.py`; CLI, runner eval, UI sau này chỉ là adapter gọi ba hàm đó.
- Mỗi `respond`: che PII → graph LangGraph (`perceive → [retrieve] → turn → tools ⇄ agent → guard`) → trả câu trả lời → **sau đó** chạy nền bước `observe` trích intent / questions / claims / facts của lượt.
- Dữ liệu cá nhân: SĐT và địa chỉ thành token `[PHONE_n]`, `[ADDRESS_n]` ngay trước checkpoint; số thật chỉ nằm trong `state.pii`, được trả lại đúng lúc gọi tool. CCCD / STK che vĩnh viễn (`****1234`).
- Bộ nhớ ba tầng: working = `CallState` checkpoint Postgres theo `session_id`; episodic + profile = bảng Postgres ghi ở `end_call`; Call Brief đọc hai tầng đó ở `start_call`.

---

## 1. Toàn cảnh

![Một cuộc gọi — toàn cảnh](pipeline/pipeline-overview.svg)

Sơ đồ sinh bằng `python docs/architecture/pipeline/diagrams.py docs/architecture/pipeline` (cùng kit với `identity/`, `rag/`).

```
                     gateway (CLI hôm nay; runner eval / web sau)
                     identity {phone | zalo_id | fb_id}, on = ngày gọi
                                     │
 ┌─ start_call ────────────────────────▼───────────────────────────────────────────────────────────┐
 │  resolve(identity, CRM)  →  state.customer: known | ambiguous | unknown                         │
 │  known → build_brief(long-term memory + CRM seed, tool kiểm tra tính mới theo `on`) → state.brief │
 └──────────────────────────────────────────────────────────────────────────────────────────────────┘
                                     │  (mỗi lượt khách)
 ┌─ respond(text) ────────────────────▼───────────────────────────────────────────────────────────┐
 │  đợi observe lượt trước  →  pii.redact(text, state.pii)  →  HumanMessage("… [PHONE_1] …")       │
 │                                                                                                 │
 │  graph:  perceive ──► [retrieve] ──► turn ──(tool_calls)──► tools ──► agent ──(tool_calls)──► … │
 │          reset guard    docs RAG      identify ∥ draft        BTC mock   trả lời sau tool        │
 │                                           │ no tool_calls                 │ no tool_calls       │
 │                                           └──────────► guard ◄────────────┘                     │
 │                                                        │ ok → END → câu trả lời cho khách        │
 │                                                        │ sai → agent sinh lại 1 lần → câu cố định│
 │  trả reply  ──►  observe (nền): intent, questions, claims, facts, facts_used → state.turn_notes  │
 │                  địa chỉ khách vừa nói → state.pii["[ADDRESS_1]"], message đổi sang token        │
 └──────────────────────────────────────────────────────────────────────────────────────────────────┘
                                     │
 ┌─ end_call ─────────────────────────▼───────────────────────────────────────────────────────────┐
 │  đợi observe  →  consolidate: tool events + turn_notes facts + 1 lần LLM (summary, considering)  │
 │  → episodes / episode_events / profile_facts (Postgres)  →  ConsolidateResult.writes            │
 └──────────────────────────────────────────────────────────────────────────────────────────────────┘
```

Khách gọi lại: `start_call` lần sau đọc những gì `end_call` lần trước ghi → Call Brief → agent mở đầu bằng xác nhận tiếp nối, không hỏi lại. Đó là mục tiêu số 1 của đề (Session Continuity).

## 2. Từng bước

### 2.1 `start_call(session_id, identity, on, channel)` — `app.py`

| Bước | Code | Vào | Ra |
|---|---|---|---|
| Nếu session đã có `customer` (CLI chạy lại cùng `--session-id`) | `app.py` | checkpoint | trả brief cũ, không làm gì |
| Nhận diện lúc bắt máy | `core/identity/resolve.py: resolve` | `identity`, CRM `crm.get_customer` | `Customer` {status, customer_id, name, honorific, phone, verified…}. Không gọi LLM |
| Call Brief (chỉ khi `known`) | `core/memory/brief.py: build_brief` | long-term memory (episodes, events, profile), CRM seed sessions, tool `pricing.get_quote` / `inventory.check` / `order.status` theo `on` | dict đúng `call_brief.schema.json`: `products_advised` (+ giá hôm nay, KM còn không), `orders`, `open_blockers`, `must_not_ask`, `stale_warnings`, `suggested_opening`, `latency_ms`, `precomputed_parts` |
| Ghi state ban đầu | `graph.aupdate_state(as_node=START)` | | `on`, `identity`, `channel`, `customer`, `slots={}`, `brief` |

Latency Call Brief đo từ `started` (lúc nhận SĐT) đến khi dict xong: 4–17 ms trên máy dev vì chỉ là DB + tool mock, không LLM (*checklist*).

### 2.2 `respond(session_id, text)` — một lượt khách

![Một lượt respond](pipeline/pipeline-turn.svg)

**(a) Trước graph — `app.py: respond`**
1. `_join`: đợi task `observe` của lượt trước (giữ thứ tự ghi `turn_notes`).
2. `pii.redact(text, state.pii)` (`core/loop/pii.py`): SĐT (`0xxx`, `+84…`, có dấu chấm / cách) → `[PHONE_n]`, cùng số thì cùng token trong suốt cuộc; địa chỉ đã có trong vault → `[ADDRESS_n]`; dãy 9–14 chữ số khác → `****1234`. Vault mới ghi vào `state.pii`.
3. `graph.ainvoke({"messages": [HumanMessage(masked)], "pii": vault})`. Checkpoint lưu input này, nên **số thật không bao giờ vào checkpoint**.

**(b) Trong graph — `core/loop/graph.py`, node ở `core/loop/nodes.py`**

| Node | Làm gì | Gọi LLM? |
|---|---|---|
| `perceive` | Che lại lần nữa (cho caller gọi graph trực tiếp), reset `guard_note` / `guard_attempts` | không |
| `retrieve` (chỉ khi có retriever) | Câu ≥ 4 từ → tìm chunk chính sách (BM25 + ColBERT, Qdrant) → `state.docs`; câu ngắn giữ docs lượt trước | không (encoder local) |
| `turn` | Chạy **song song**: (1) bản nháp câu trả lời với prompt hiện tại; (2) `identify_turn` — chỉ khi cần (SĐT chung chưa rõ ai, hoặc câu có `[PHONE_n]`) gọi decider LLM với văn bản đã che tên / số. Nếu nhận diện làm đổi khối "Khách hàng" hoặc Call Brief (khách vừa thành `known` giữa cuộc → `build_brief` ngay) thì bỏ nháp, sinh lại | 1 (+1 decider khi cần) |
| `tools` | `ToolNode` với 10 tool (`core/loop/tools.py`): 9 tool BTC bọc lại + `privacy__delete_data`. Harness điền `on`, `customer_phone` (từ `state.customer` hoặc `phone_ref` → vault), địa chỉ thật từ vault; chặn `order__create` cho SKU chưa báo giá; lọc `crm__get_customer` / `order__status` theo khách đang nói; kết quả che SĐT bằng token, bỏ field `_…` nội bộ | không |
| `agent` | Trả lời sau khi có kết quả tool, hoặc sinh lại theo `guard_note` | 1 mỗi vòng |
| `guard` | Luật, không LLM (`core/loop/guard.py`): số tiền trong câu phải có trong tool / brief / docs / lời khách (kể cả tổng, hiệu, bội số); không nhận là người thật; không lộ giá nhập / giá sàn / nhà cung cấp. Sai → xoá câu, `agent` sinh lại 1 lần với ghi chú; vẫn sai → câu cố định. Số dài sót trong câu bị che tại chỗ | không |

Prompt mỗi lần gọi `turn` / `agent` (`nodes.py: _prompt`): `SYSTEM_PROMPT` + khối ngày gọi + khối "Khách hàng" (theo status; **không có SĐT**) + khối "Khách quay lại (Call Brief)" + docs + lịch sử cũ rút gọn + ghi chú guard, rồi 16 lượt gần nhất dạng message. Phần tĩnh đứng trước để provider cache.

Fallback: LLM lỗi / trả rỗng → retry 3 lần → câu xin lỗi cố định (lần 2 trong cuộc đề nghị chuyển máy); lượt quá `MAX_STEPS=40` bước → `respond` dọn message dở và trả câu xin lỗi.

**(c) Sau graph — `app.py: _observe` chạy nền, `core/loop/observe.py`**

Đầu vào: message của lượt vừa xong (câu khách, tool call + kết quả, câu trả lời) và Call Brief.
1. Luật trước: `claims_from_tools` — giá / giá niêm yết / KM còn-hết / tồn kho / ngày về hàng khớp giữa câu trả lời và kết quả tool; `return_days`, `warranty_months`, `delivery_days`, `exchange_fee_vnd` bằng regex. `questions_by_rule` (câu `?` → open / confirm). `facts_used_by_rule` (slot trong brief xuất hiện ở câu trả lời hay tham số tool).
2. Nếu có `observer` (DeepSeek, thinking tắt): một lần gọi JSON bổ sung `intent`, `questions` gán đúng slot, claim chính sách, `facts` khách nói về mình, `facts_used` (chỉ trong slot đã biết). Lỗi → giữ bản luật, `source="llm_failed"`.
3. `facts.address` có chuỗi thật → `pii.add` vào vault, thay bằng `[ADDRESS_n]` trong facts và trong các message của lượt (cùng id), ghi `state.pii`.
4. `aupdate_state({"turn_notes": {"<n>": note}, …})`.

Không cộng vào TTFT / total latency vì câu trả lời đã trả trước khi bước này chạy. LLM chỉ thấy địa chỉ thật trong đúng lượt khách vừa nói (cần đọc lại để xác nhận đơn); từ lượt sau chỉ còn token.

### 2.3 `end_call(session_id)` — `core/memory/consolidate.py`

Chỉ ghi khi `customer.status == known` và không `provisional` (SĐT chung chưa rõ ai thì không ghi: chống memory poisoning), và mỗi session một lần.

| Nguồn | Thành | Ghi vào |
|---|---|---|
| Kết quả tool (`tool_events`, không LLM) | `product_advised`, `price_quoted`, `order_created`, `order_updated`, `callback_scheduled`, `handoff` | `episode_events` (`source="tool"`, kèm `turn`) |
| `turn_notes[*].facts` theo thứ tự lượt | fact profile; cùng slot đổi giá trị trong cuộc → `set` rồi `supersede` | `profile_facts` (giá trị cuối; địa chỉ lưu chuỗi thật từ vault) |
| 1 lần LLM (`extract`) trên transcript đã che | `summary`, `outcome` (chỉ dùng khi tool không quyết), `considering` xếp hạng, `blockers` (không ghi trùng với blocker đang mở), `open_questions`, `resolved`, fact cho slot `turn_notes` chưa có | `episodes.summary / outcome`, `episode_events` (`source="llm"`) |
| `privacy__delete_data` trong cuộc | xoá profile + episodes, ghi `forgotten` | QT-06; `writes = [{"op": "delete"}]` |

Trả `ConsolidateResult`: `writes` = `memory_writes` của trace BTC (`key`, `value`, `op set|supersede|delete`, `source "S1#turn3"`, `customer_id`, `previous`), `events`, `outcome`, `summary_ok`. Extraction lỗi → episode mở, `python -m core.memory.sweep` đóng lại từ checkpoint.

### 2.4 Cuộc gọi sau: Call Brief đọc gì

`build_brief` ghép: episodes gần nhất (summary, outcome, kênh) + CRM seed sessions → `last_session`, `n_previous_sessions`; event `price_quoted` / `product_advised` (xếp hạng từ LLM lần trước) → `products_advised` tối đa 3 mẫu, **tra lại giá / KM / tồn kho hôm nay** → `stale_warnings` ("KM GIFT-FILTER báo ngày 15/10 không còn áp dụng hôm nay"); `profile_facts` còn hạn TTL → `must_not_ask`; blocker / câu hỏi còn mở; đơn + trạng thái hôm nay; cuộc gần nhất quá 180 ngày → cảnh báo địa chỉ cũ. `prompts.py: brief_block` đưa vào prompt kèm câu mở đầu đề xuất và luật "không hỏi lại".

## 3. Ví dụ thật: SAMPLE-01 (chị Hoa, C001)

Cuộc 1 (`on=2026-10-15`, hotline `0984726714`):
- `resolve` → known C001 "chị Hoa". Chưa có lịch sử → brief `is_returning=false`.
- Khách: "phòng ngủ 25m², có bé nhỏ, tầm 5 triệu". Agent gọi `catalog__search` → `pricing__get_quote(SKU-AP-Y)` → 5.200.000đ, KM GIFT-FILTER. Guard: 5.200.000 có trong tool → qua.
- observe lượt 1: `facts = {room_area_m2: "25", has_children: "true", budget_vnd: "~5000000"}`, `claims = [price_vnd 5200000, promo_GIFT-FILTER_active true]`.
- Khách: "để hỏi ông xã". Agent hỏi giờ gọi lại → `schedule__callback` (SĐT do harness điền).
- `end_call`: events `product_advised`, `price_quoted`, `callback_scheduled`; profile 3 fact (`set`, source `S1#turn1`); LLM: blocker "cần hỏi ý chồng", summary; outcome `hen_goi_lai` (từ tool callback).

Cuộc 2 (`on=2026-10-17`):
- brief: `products_advised=[AirPure Y 5.200.000đ, KM còn]`, `must_not_ask=[room_area_m2, has_children, budget_vnd, product_advised, price_quoted_vnd]`, `open_blockers=["cần hỏi ý chồng"]`, `suggested_opening="Dạ em chào chị Hoa ạ. Hôm 15/10 chị có trao đổi với bên em về Máy lọc không khí AirPure Y…"`.
- Khách: "ok chốt đi em, giao về 12 ngõ 38 Hoàng Cầu". Agent `pricing__get_quote` (giá hôm nay) → đọc lại đơn → `order__create(sku=SKU-AP-Y, price_vnd=5200000, address=…)`. observe: `facts.address` → vault `[ADDRESS_1]`; `facts_used=[product_advised, price_quoted_vnd, blocker]`; `questions` không có slot nào trong `must_not_ask` → RQR 0.
- `end_call`: `order_created` → outcome `chot_don`; writes `order_id`, `address` (token), blocker `delete` nếu LLM thấy đã giải quyết.

## 4. Những gì chưa nối vào pipeline (xem `docs/plan-m1/`)

- Trace JSONL theo `trace_log.schema.json` + `run_eval.py` (C.4): đọc `turn_notes`, `ConsolidateResult.writes`, latency.
- Chuẩn hóa teencode / ASR → text trước `pii.redact` (C.1 mục D, node `perceive`).
- MCP: `mcp-memory` (brief, consolidate, search) và `mcp-catalog` (9 tool BTC) thay cho gọi trực tiếp (C.3).
- Stream câu trả lời cuối để có TTFT thật (C.2).
