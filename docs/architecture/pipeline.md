# Pipeline đầy đủ: từ lúc nhận input đến khi ghi bộ nhớ

> Trạng thái: đúng với code trên nhánh `feat/web-ui` (sau PR #33) · Cập nhật: 2026-11-15 tối (RAG theo ngữ cảnh + phiên bản theo ngày đơn, guard ba lớp, Jev hai checkpoint: approve tool trước `tools` và verify sau câu trả lời, gateway + auth)
> Tài liệu cho cả team. Đọc từ trên xuống: toàn cảnh một cuộc gọi, rồi từng bước với file / hàm, dữ liệu vào ra và ví dụ thật. Chi tiết từng phần có tài liệu riêng: `harness-graph.md` (graph, guard, fallback), `identity.md` (khách là ai), `rag.md` (RAG chính sách).

**Đọc nhanh trong một phút**
- Một cuộc gọi = `start_call` (khách là ai + Call Brief) → nhiều lần `respond` (mỗi lượt khách) → `end_call` (ghi long-term memory). Tất cả qua `CallAgent` trong `app.py`; CLI, runner eval, UI sau này chỉ là adapter gọi ba hàm đó.
- Mỗi `respond`: chuẩn hóa → che PII → graph LangGraph (`perceive → [retrieve] → route → turn → [approve] → tools ⇄ agent → guard`) → câu trả lời stream từng câu, mỗi câu qua luật guard (lớp 1) → **sau đó** chạy nền bước `observe` trích intent / questions / claims / facts của lượt. **Jev** (guard lớp 2, `core/agent/judge`, `HARNESS_JUDGE=off|shadow|on`) đứng ở hai chỗ: node `approve` hỏi Jev trước khi `order__create` / `handoff__transfer` / `privacy__delete_data` chạy (chế độ `on` chặn handoff thừa, agent trả lời thay), và trong `observe` chấm câu trả lời cuối bằng 8 câu hỏi đóng (chế độ `on` cờ `judge:<finding>` vào `guard_events` cho QA). Chi tiết vòng lặp (route, tool, guard, fallback): `harness-graph.md`; ba lớp guard: `guardrail.md`.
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
 │  đợi observe lượt trước → normalize_text → pii.redact(text, state.pii) → HumanMessage(token)    │
 │                                                                                                 │
 │  graph:  perceive ─► [retrieve] ─► route ─► turn ──(tool_calls)──► [approve] ─► tools ─► agent ─► …│
 │          reset guard  docs RAG +   bộ tool   identify ∥ draft     Jev duyệt   mcp-catalog  trả lời │
 │                       version_note (regex)                        order/handoff/xóa; từ chối ──┐  │
 │                                                                   handoff → agent trả lời thay ◄┘  │
 │                                           │ no tool_calls                 │ no tool_calls       │
 │                                           └──────────► guard ◄────────────┘                     │
 │                                                   lớp 1 luật code (9 luật, ~1 ms) → guard_events  │
 │                                                        │ ok → END → câu trả lời cho khách        │
 │                                                        │ sai → agent sinh lại 1 lần → câu cố định│
 │  stream reply ─► observe (nền): intent, questions, claims, facts, facts_used → state.turn_notes │
 │                  + Jev verify (guard lớp 2): 8 câu hỏi đóng về câu cuối + bằng chứng cả cuộc     │
 │                    → turn_notes[n].judge {answers, decision}; `on` → guard_events judge:<finding> │
 │                  địa chỉ khách vừa nói → state.pii["[ADDRESS_1]"], message đổi sang token        │
 └──────────────────────────────────────────────────────────────────────────────────────────────────┘
                                     │
 ┌─ end_call ─────────────────────────▼───────────────────────────────────────────────────────────┐
 │  đợi observe → extract_call: 1 lần LLM vai extractor (summary…) → mcp-memory consolidate (lưu)  │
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
2. `normalize_text` (`core/agent/normalize.py`, `input-pipeline.md`): teencode, số / SĐT / tiền / ngày giờ đọc bằng chữ (ITN `core.speech`), đơn vị. Chạy **trước** khi che nên SĐT đọc bằng chữ cũng bị che. Lời khách rỗng = lượt chốt cuộc (BTC 11/2026), model nhận `CLOSING_CUE`.
3. `pii.redact(text, state.pii)` (`core/agent/pii.py`): SĐT (`0xxx`, `+84…`, có dấu chấm / cách) → `[PHONE_n]`, cùng số thì cùng token trong suốt cuộc; địa chỉ đã có trong vault → `[ADDRESS_n]`; dãy 9–14 chữ số khác → `****1234`. Vault mới ghi vào `state.pii`.
4. Câu chờ phía harness (`prompts.FILLERS`) gửi ngay khi lời khách khớp `TOOL_CUE_RX` (hỏi giá, tồn kho, lên đơn); mỗi lượt một câu chờ.
5. `graph.astream({"messages": [HumanMessage(masked)], "pii": vault})`. Checkpoint lưu input này, nên **số thật không bao giờ vào checkpoint**. Mỗi câu của model được kiểm bằng luật guard ngay khi hết câu rồi mới gửi.

**(b) Trong graph — `core/agent/graph.py`, node ở `core/agent/nodes.py`**

| Node | Làm gì | Gọi LLM? |
|---|---|---|
| `perceive` | Che lại lần nữa (cho caller gọi graph trực tiếp), reset `guard_note` / `guard_attempts` | không |
| `retrieve` (chỉ khi có retriever) | Mọi lượt khách (trừ lượt chốt) → `search_query` (ghép lượt trước khi câu dựa vào nó: "thế còn cái kia thì sao") → BM25 + ColBERT (Qdrant), bỏ chunk điểm < 4.0, chunk nội bộ không bao giờ, chunk bản cũ giữ 1 chỗ khi có ngày đơn / cue "chính sách cũ" → `state.docs` (giữ docs lượt trước, tối đa 6); `versions.py` so ngày đơn với changelog → `state.version_note`; `state.retrieval` cho trace | không (encoder local) |
| `route` | Luật trên lời khách đã bỏ dấu (`core/agent/router.py`): chọn bộ tool model được thấy và gợi ý "## Lượt này"; tool chuyển máy chỉ có khi lời khách có từ khóa `handoff_cues` của playbook | không |
| `turn` | Chạy **song song**: (1) bản nháp câu trả lời với prompt hiện tại; (2) `identify_turn` — chỉ khi cần (SĐT chung chưa rõ ai, hoặc câu có `[PHONE_n]`) gọi decider LLM với văn bản đã che tên / số. Nếu nhận diện làm đổi khối "Khách hàng" hoặc Call Brief (khách vừa thành `known` giữa cuộc → `build_brief` ngay) thì bỏ nháp, sinh lại | 1 (+1 decider khi cần) |
| `tools` | `ToolNode` (`core/agent/tools.py`) qua `mcp-catalog`: 10 tool BTC (gồm `pricing__quote_order`) + `privacy__delete_data`; model chỉ thấy bộ tool của route. Harness điền `on`, `customer_phone` (từ `state.customer` hoặc `phone_ref` → vault), địa chỉ thật từ vault; `order__create` phân giải SKU theo tên, tự báo giá mẫu chưa báo, bỏ dòng đã đặt trong cuộc, so số lượng với lời khách; lọc `crm__get_customer` / `order__status` theo khách đang nói; kết quả che SĐT bằng token, bỏ field `_…` nội bộ | không |
| `approve` (chỉ khi `HARNESS_JUDGE_APPROVE` ≠ off) | Guard lớp 2 checkpoint B (`core/agent/judge`): tool call là `order__create` / `handoff__transfer` / `privacy__delete_data` → dựng state (agent đọc lại gì, khách trả lời gì, args theo whitelist, không địa chỉ / SĐT) → Jev trả xác suất (khách đã đồng ý? đơn đúng như đọc lại? khách đòi gặp người? y tế / pháp lý? đã xác nhận xoá?) → `decide.tool_decision`. Shadow: ghi `judge_events`, tool chạy. `on`: tool bị từ chối trong `BLOCKING_TOOLS` (hiện `handoff__transfer`) → xoá message gọi tool, `guard_note`, `agent` trả lời thay; mỗi tool chặn một lần một lượt. Lỗi API → tool chạy. ~300 ms, chỉ ở lượt có 3 tool này | Jev 1 |
| `agent` | Trả lời sau khi có kết quả tool, hoặc sinh lại theo `guard_note` (của guard lớp 1 hoặc của `approve`) | 1 mỗi vòng |
| `guard` | Luật, không LLM (`core/agent/guard.py`): số tiền trong câu phải có trong tool / brief / docs / lời khách (kể cả tổng, hiệu, bội số, tổng 3–4 món; giá niêm yết của `catalog__search` không tính); không hỏi mở lại slot trong `must_not_ask`; số tháng bảo hành phải có trong dữ liệu tool; không nhận là người thật; không lộ giá nhập / giá sàn / nhà cung cấp. Thêm 2026-11-15: câu chờ suông ("em kiểm tra…" không gọi tool), khẳng định "có bán / còn hàng / tương thích" không có tool hay docs, hỏi giá nhập mà không từ chối, số = phần trăm trong docs × số có nguồn. Sai → xoá câu, `agent` sinh lại 1 lần với ghi chú; vẫn sai → câu cố định; mỗi lần ghi `state.guard_events`. Số dài sót trong câu bị che tại chỗ. Agent cũng có tool `policy__search` để tự tìm thêm tài liệu giữa lượt | không |

Prompt mỗi lần gọi `turn` / `agent` (`nodes.py: _prompt`): `SYSTEM_PROMPT` (= `FRAME` trong code + luật nghiệp vụ từ `config/playbook.md`) + khối ngày gọi + khối "Khách hàng" (theo status; **không có SĐT**) + khối "Khách quay lại (Call Brief)", rồi phần theo lượt: docs + lịch sử cũ rút gọn + ghi chú guard + gợi ý của route, rồi 16 lượt gần nhất dạng message. Phần tĩnh đứng trước để provider cache.

Fallback (chi tiết `harness-graph.md` mục 7): LLM lỗi 5xx / 429 / timeout → thử lại 2 lần có backoff → câu xin lỗi cố định (lần 2 trong cuộc đề nghị chuyển máy); 401 / 402 / 403 → `ProviderUnavailable`, dừng cả lượt; lượt quá `MAX_STEPS=40` bước → dọn message dở và trả câu xin lỗi.

**(c) Sau graph — `app.py: _observe` chạy nền, `core/agent/observe.py`**

Đầu vào: message của lượt vừa xong (câu khách, tool call + kết quả, câu trả lời) và Call Brief.
1. Luật trước: `claims_from_tools` — giá / giá niêm yết / KM còn-hết / tồn kho / ngày về hàng khớp giữa câu trả lời và kết quả tool; `return_days`, `warranty_months`, `delivery_days`, `exchange_fee_vnd` bằng regex. `questions_by_rule` (câu `?` → open / confirm). `facts_used_by_rule` (slot trong brief xuất hiện ở câu trả lời hay tham số tool).
2. Nếu có `observer` (model theo `HARNESS_PROVIDER`): một lần gọi JSON bổ sung `intent`, `questions` gán đúng slot, claim chính sách, `facts` khách nói về mình, `facts_used` (chỉ trong slot đã biết). Lỗi → giữ bản luật, `source="llm_failed"`.
3. `facts.address` có chuỗi thật → `pii.add` vào vault, thay bằng `[ADDRESS_n]` trong facts và trong các message của lượt (cùng id), ghi `state.pii` — làm **trước** khi Jev thấy lượt.
4. **Jev verify** (guard lớp 2, `core/agent/judge`, chỉ khi `HARNESS_JUDGE_VERIFY` ≠ off): dựng state `{customer_turn, agent_reply, previous_agent_turn, evidence: {tool_results, earlier_tools (8 tool call trước trong cuộc), products (sku + name mọi tool / brief đã nêu), docs, version_note}}` từ message đã che PII (địa chỉ nói trong lượt che thêm bằng luật `scrub_address`), gửi 8 câu hỏi đóng (có khẳng định bán / tương thích?, có trong bằng chứng?, nhận định y tế?, hứa việc không tool nào làm?, mâu thuẫn lượt trước?, mức rủi ro) tới `jev-1.14.0`, ~300 ms, nhận xác suất; `decide.verify_decision` ra findings. Shadow: chỉ ghi vào `note.judge` và trace `judge`. `on`: finding → event `{"kinds": ["judge:<finding>"], "action": "flag", "risk"}` trong `guard_events` (câu đã tới khách nên chỉ cờ; sinh lại `risk = 2` cần đường đồng bộ, chưa nối). Lỗi API ghi `error`, không bao giờ làm hỏng lượt. Số đo trên dev set: `docs/eval/judge-shadow-dev-2026-11-15.md`.
5. `aupdate_state({"turn_notes": {"<n>": note}, …})`.

Không cộng vào TTFT / total latency vì câu trả lời đã trả trước khi bước này chạy. LLM chỉ thấy địa chỉ thật trong đúng lượt khách vừa nói (cần đọc lại để xác nhận đơn); từ lượt sau chỉ còn token.

### 2.3 `end_call(session_id)` — `core/memory/consolidate.py`

Hai bước. (1) `extract_call` chạy trong harness: một lần gọi model của vai `extractor` (trang Models) trích summary, outcome, rào cản, sản phẩm đang cân nhắc. (2) Server `mcp-memory` (`MemoryProxy`) nhận kết quả đó trong `extracted` và chỉ ghi, không gọi LLM. Server lỗi thì cuộc gọi (kèm `extracted`, nên ghi lại không gọi model lần nữa) vào `logs/pending_consolidate.jsonl`, `python -m core.memory.sweep --pending` ghi lại sau. Chỉ ghi khi `customer.status == known` và không `provisional` (SĐT chung chưa rõ ai thì không ghi: chống memory poisoning), và mỗi session một lần.

| Nguồn | Thành | Ghi vào |
|---|---|---|
| Kết quả tool (`tool_events`, không LLM) | `product_advised`, `price_quoted`, `order_created`, `order_updated`, `callback_scheduled`, `handoff` | `episode_events` (`source="tool"`, kèm `turn`) |
| `turn_notes[*].facts` theo thứ tự lượt | fact profile; cùng slot đổi giá trị trong cuộc → `set` rồi `supersede`; size / màu chốt sau lần báo giá cuối → mã biến thể tra lại trong catalog, `variant_sku` ghi `supersede` (`core/memory/variants.py`) | `profile_facts` (giá trị cuối; địa chỉ lưu chuỗi thật từ vault), `episode_events` (`fact_stated`) |
| 1 lần LLM (`extract`) trên transcript đã che | `summary`, `outcome` (chỉ dùng khi tool không quyết), `considering` xếp hạng, `blockers` (không ghi trùng với blocker đang mở), `open_questions`, `resolved`, fact cho slot `turn_notes` chưa có | `episodes.summary / outcome`, `episode_events` (`source="llm"`) |
| `privacy__delete_data` trong cuộc | xoá profile + episodes, ghi `forgotten` | QT-06; `writes = [{"op": "delete"}]` |

Trả `ConsolidateResult`: `writes` = `memory_writes` của trace BTC (`key`, `value`, `op set|supersede|delete`, `source "S1#turn3"`, `customer_id`, `previous`), `events`, `outcome`, `summary_ok`. Extraction lỗi → episode mở, `python -m core.memory.sweep` đóng lại từ checkpoint.

### 2.4 Cuộc gọi sau: Call Brief đọc gì

`build_brief` ghép: episodes gần nhất (summary, outcome, kênh) + CRM seed sessions → `last_session`, `n_previous_sessions`; event `price_quoted` / `product_advised` (xếp hạng từ LLM lần trước) → `products_advised` tối đa 3 mẫu (khách đổi biến thể sau lần báo giá thì hiện biến thể đã chọn, `quoted_sku` giữ mã đã báo), **tra lại giá / KM / tồn kho hôm nay** → `stale_warnings` ("KM GIFT-FILTER báo ngày 15/10 không còn áp dụng hôm nay"); `profile_facts` còn hạn TTL → `must_not_ask`; blocker / câu hỏi còn mở; đơn + trạng thái hôm nay; cuộc gần nhất quá 180 ngày → cảnh báo địa chỉ cũ. `prompts.py: brief_block` đưa vào prompt kèm câu mở đầu đề xuất và luật "không hỏi lại".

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
- `end_call`: `order_created` → outcome `chot_don`; writes `order_id`, `address` (chuỗi thật từ vault, để `memory_expectation` so được), blocker `delete` nếu LLM thấy đã giải quyết.

## 4. Đã nối và còn mở

Gọi thoại (voice) bọc hai đầu của luồng này (tiếng → chữ, chữ → tiếng), agent giữ nguyên: `docs/voicestream/README.md`.

Đã nối từ bản 2026-11-07: trace JSONL + `run_eval.py` (C.4), chuẩn hóa đầu vào trước `pii.redact` (C.1 mục D, PR #30),
MCP `mcp-memory` / `mcp-catalog` (C.3), stream câu trả lời với TTFT đo tại harness (C.2), router, playbook tách khỏi
code, lượt chốt cuộc. Lỗi còn mở và số đo before / after: `docs/plan-m1/c2-harness.md`.

Đã nối 2026-11-15: RAG tìm ở mọi lượt với query ghép ngữ cảnh, tool `policy__search`, ngưỡng điểm, chunk bản cũ theo ngày đơn và `versions.py` so ngày trong code (`rag.md`, số ở `docs/eval/rag-answers-2026-11-15.md`); guard lớp 1 thêm 4 luật và `guard_events`; guard lớp 2 Jev: checkpoint Verify (sau câu trả lời, `on` = cờ) và checkpoint Approve tool (node `approve` trước `tools`, `on` = chặn `handoff__transfer` thừa), shadow trên dev set 367 lượt rồi chỉnh câu hỏi bản .4 (`guardrail.md`, `docs/specs/guard-*.md`, `docs/eval/judge-shadow-2026-11-15.md`, `judge-shadow-dev-2026-11-15.md`); gateway FastAPI `harness-api` + auth nhân viên (`core/backoffice/auth`, `gateway/`) và web UI khung (`ui/`). Còn mở: Jev verify chặn `risk = 2` (đường đồng bộ) khi `promise` / `availability` đạt 0.85, approve `order__create` chặn, `privacy__delete_data` cần người duyệt, checkpoint route, trang Tri thức quản lý metadata tài liệu.
