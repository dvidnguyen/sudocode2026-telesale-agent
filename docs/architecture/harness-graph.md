# Harness loop: một lượt khách đi qua những bước nào

> Trạng thái: đúng với code của nhánh `fix/order-flow-test-v1` (PR #31, đã có chuẩn hóa đầu vào PR #30) · Cập nhật: 2026-11-12
> Tài liệu chính về vòng lặp harness, cho cả team. Toàn cảnh một cuộc gọi (start_call → respond → end_call) và ví dụ
> thật ở `pipeline.md`; luồng đầu vào audio / chat ở `input-pipeline.md`; MCP ở `mcp.md`; lỗi còn mở và số đo
> before / after ở `docs/plan-m1/c2-harness.md`.

**Đọc nhanh trong một phút**
- Một lượt = chuẩn hóa + che PII (trong `app.py`) → graph `perceive → [retrieve] → route → turn → (tools ⇄ agent) → guard`
  → câu trả lời được stream từng câu, mỗi câu qua luật guard → sau đó bước `observe` chạy nền.
- `route` là luật, không gọi model: chọn **bộ tool** model được thấy và một **gợi ý cho lượt**. Tool chuyển máy chỉ có
  khi lời khách có từ khóa chuyển máy (`handoff_cues` trong playbook).
- Luật nghiệp vụ của agent nằm ở `config/playbook.md` (có version, ghi vào trace); code chỉ giữ khung prompt.
- Kiểm soát nằm ở ba chỗ: trước khi model quyết (bộ tool theo route), trong tool (harness kiểm SKU, giá, số lượng,
  đơn trùng, PII), và sau khi model trả lời (`guard`: số tiền có nguồn, không hỏi lại, không nhận là người, không
  lộ nội bộ, bảo hành đúng). Sai thì sinh lại một lần, vẫn sai thì câu cố định.
- Tool nghiệp vụ và bộ nhớ dài hạn đi qua hai server MCP (`mcp-catalog`, `mcp-memory`).

---

## 1. Sơ đồ một lượt

```
 customer text (chat, hoặc transcript ASR)
   │
   ▼  app.py: CallAgent.respond_stream
 normalize_text ──► pii.redact ──► [câu chờ "em kiểm tra" nếu lượt cần tool] ──► graph.astream
 teencode, số,       SĐT / địa chỉ → [PHONE_n] / [ADDRESS_n]                     │
 ITN core.speech     CCCD / STK → ****1234                                       │
   (lời khách rỗng = lượt chốt cuộc → CLOSING_CUE)                               ▼
 ┌──────────────────────────────────────────── graph (core/agent/graph.py) ────────────────────────────────────┐
 │ perceive ──► [retrieve] ──► route ──► turn ──(tool_calls)──► tools ──► agent ──(tool_calls)──► tools …     │
 │ reset guard   docs RAG      intent →   identify ∥ draft       qua mcp-catalog   trả lời sau tool           │
 │               (nếu bật)     bộ tool +  (+ brief giữa cuộc)    + kiểm của harness                           │
 │                             gợi ý lượt      │ no tool_calls                    │ no tool_calls             │
 │                                             └────────────────► guard ◄─────────┘                           │
 │                                                    ok ──► END                                              │
 │                                                    sai lần 1 ──► agent (kèm ghi chú guard)                 │
 │                                                    sai lần 2 ──► câu cố định ──► END                       │
 └────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
   │  từng câu của model được kiểm bằng luật guard ngay khi kết thúc câu rồi mới gửi cho khách
   ▼
 câu trả lời ──► observe (chạy nền, không tính vào latency): intent, questions, claims, facts, facts_used
```

Vòng harness đề yêu cầu (nhận thức → truy hồi → lập kế hoạch → gọi tool → quan sát → ghi nhớ) khớp với code:

| Bước của đề | Ở đâu trong code | Làm gì |
|---|---|---|
| Nhận thức | `normalize_text`, `pii.redact`, `perceive`, `identify_turn` trong `turn` | Đưa lời khách về một dạng, che PII, xác định ai đang nói |
| Truy hồi | `start_call` (Call Brief), `retrieve` (RAG), `turn` (brief giữa cuộc) | Nạp ngữ cảnh khách cũ và tài liệu chính sách |
| Lập kế hoạch | `route` (luật) rồi `turn` / `agent` (model) | Route giới hạn những việc được làm; model chọn trả lời luôn hay gọi tool nào |
| Gọi tool | `tools` (`core/agent/tools.py` → `mcp-catalog`) | Tool BTC với `on` = ngày gọi; harness điền SĐT, địa chỉ thật và kiểm tham số |
| Quan sát | `ToolMessage` → `agent`; `observe` sau lượt | Agent đọc kết quả tool; observe trích dữ liệu có cấu trúc của lượt |
| Kiểm tra | `guard` (cuối lượt) và kiểm từng câu khi stream | Chặn câu sai luật trước khi tới khách |
| Ghi nhớ | checkpoint mỗi lượt (short-term), `consolidate` ở `end_call` qua `mcp-memory` (long-term) | Lưu lịch sử cuộc gọi; cuối cuộc ghi fact, sự kiện, tóm tắt |

## 2. Trước graph: `CallAgent.respond_stream` (`app.py`)

1. Đợi bước `observe` của lượt trước (giữ thứ tự `turn_notes`).
2. `normalize_text` (`core/agent/normalize.py`): teencode ("ko" → "không"), số đọc bằng chữ, SĐT / mã đơn / ngày giờ
   / tiền theo `core.speech` ITN, đơn vị (`m²` → `m2`). Một hàm cho cả chat và transcript ASR. Lời khách rỗng là lượt
   chốt cuộc của BTC: model nhận `CLOSING_CUE` thay vì chuỗi rỗng.
3. `pii.redact` **sau** chuẩn hóa (SĐT đọc bằng chữ đã thành số nên cũng bị che): SĐT → `[PHONE_n]`, địa chỉ đã biết →
   `[ADDRESS_n]`, CCCD / STK → `****1234`. Giá trị thật chỉ ở `state.pii`; checkpoint không bao giờ thấy số thật.
4. Câu chờ phía harness (`prompts.FILLERS`, bật / tắt bằng `HARNESS_FILLER`): khi lời khách khớp `TOOL_CUE_RX` (hỏi
   giá, tồn kho, lên đơn...), một câu "Dạ em kiểm tra ngay ạ" được gửi ngay ở khoảng 0 ms. Câu chờ của chính model sau
   đó bị bỏ, mỗi lượt chỉ một câu chờ. Không phát ở lượt chốt cuộc.
5. Chạy graph ở chế độ stream. Mỗi câu của model (tag `reply`) được giữ tới khi hết câu, chạy luật guard trên phần đã
   nói cộng câu này, đạt thì gửi. Câu không đạt thì không gửi; graph tự sinh lại và câu thay thế được gửi sau.
6. Ghi `stream_stats` (TTFT tới câu đầu khách nghe và tới câu có nội dung sau tool), rồi lên lịch `observe`.

Lượt bị crash: message dở của lượt bị xóa, khách nhận câu xin lỗi cố định, lượt sau chạy bình thường.

## 3. `route`: chọn bộ tool và gợi ý cho lượt (`core/agent/router.py`)

Luật trên lời khách đã chuẩn hóa và bỏ dấu, không gọi model, không thêm latency. Đây là vai Orchestrator / Router của
bảng agent trong đề, làm trong cùng graph. Route quyết hai thứ: **bộ tool** (mỗi route một binding model dựng sẵn lúc
build graph) và đoạn **"## Lượt này"** ở cuối prompt. Ý nghĩa trong kiểm soát: model không thể gọi tool không có trong
bộ của route (quyết định có giới hạn).

| Route | Khi nào (ví dụ) | Tool thêm ngoài nhóm tra cứu |
|---|---|---|
| `xoa_du_lieu` | "xóa hết thông tin của anh" | `privacy__delete_data` (chỉ còn `crm__get_customer`) |
| `chuyen_may` | từ khóa `handoff_cues`: gặp nhân viên, người thật, quản lý, bác sĩ, dược sĩ, dị ứng, "bị hen", an toàn cho con nhỏ, "chuyển giúp", khiếu nại | `handoff__transfer`, `schedule__callback` |
| `don_cu` | mã đơn, đơn hôm trước, đổi size, đổi địa chỉ, giao sang | `order__status`, `order__update` |
| `chot_don` | lên đơn, chốt, lấy luôn, chuyển khoản, COD | `pricing__quote_order`, `order__create`, `schedule__callback` |
| `hen_goi_lai` | gọi lại, để hỏi chồng, suy nghĩ thêm ("hẹn giờ" không tính) | `schedule__callback` |
| `gia_ton_kho` | giá, bao nhiêu, còn hàng, khuyến mãi | `pricing__quote_order` |
| `chinh_sach_thong_so` | bảo hành, đổi trả, phí ship, thông số, hẹn giờ | — |
| `khac` (mặc định) | không khớp route nào | đơn hàng, sau bán, hẹn gọi lại, xóa dữ liệu; **không có** `handoff__transfer` |
| `ket_thuc` | lượt chốt cuộc | tra cứu, đơn hàng, hẹn gọi lại |

Nhóm tra cứu có ở mọi route: `crm__get_customer`, `catalog__search`, `inventory__check`, `pricing__get_quote`.

Luật đặc biệt:
- Câu trả lời ngắn (≤ 6 từ) không có từ khóa riêng giữ route của lượt trước ("chị ở quận 7 nha" sau "lên đơn").
- Đã có đơn trong cuộc mà khách nói "lên đơn" nữa thì vào `don_cu`, không tạo đơn thứ hai.
- Từ khóa chuyển máy đọc từ `handoff_cues` đầu `config/playbook.md`. Vì so trên chữ đã bỏ dấu, "hẹn" thành `hen`, nên
  bệnh hen phải có ngữ cảnh ("bị hen", "hen suyễn"); "chuyển cho / qua / sang" phải có người theo sau ("chuyển chỗ
  làm", "chuyển sang màu trắng" không phải chuyển máy).
- Lý do tool chuyển máy chỉ có ở `chuyen_may`: `reference_eval.py` của BTC đếm mọi lời gọi `handoff.transfer` là
  chuyển máy thừa khi kịch bản không cần, kể cả khi tool từ chối, nên phải chặn trước khi model gọi.

## 4. Prompt mỗi lần gọi model (`core/agent/nodes.py: _prompt`, `core/agent/prompts.py`)

Hai system message, phần tĩnh trước để provider cache prefix:
- Tĩnh: `SYSTEM_PROMPT` = `FRAME` (vai, cách nói, cơ chế câu chờ, token PII; trong code) + playbook
  (`config/playbook.md`, có `version`) + ngày gọi kèm thứ + khối "Khách hàng" theo status (không có SĐT) + Call Brief.
- Theo lượt: tài liệu chính sách (RAG) + đầu cuộc gọi rút gọn + ghi chú guard + gợi ý "## Lượt này" của route.

Sau đó là 16 lượt khách gần nhất dạng message (`MEMORY_HISTORY_TURNS`; không tách cặp tool call / kết quả); lượt cũ
hơn thành dòng `KH:` / `AG:`, bỏ JSON tool. Trace ghi `_playbook_version` ở lượt 1 mỗi cuộc.

## 5. Tool: lớp chính sách của harness (`core/agent/tools.py`)

Server MCP không biết gì về cuộc gọi; mọi kiểm tra theo cuộc gọi nằm ở wrapper:

| Tool | Harness làm gì |
|---|---|
| Mọi tool | Điền `on` = ngày gọi; SĐT khách lấy từ `state.customer` hoặc `phone_ref="[PHONE_n]"`, địa chỉ thật trả lại từ vault; SĐT trong kết quả thay bằng token; bỏ field nội bộ `_...` (giá sàn) |
| `crm__get_customer`, `order__status` | Chỉ trả dữ liệu đầy đủ của khách đang nói chuyện (đã nhận diện) |
| `pricing__get_quote` | Tên sản phẩm → SKU qua catalog khi có đúng một kết quả |
| `order__create` | SKU theo tên; tự báo giá nếu mẫu chưa được báo giá trong cuộc; bỏ dòng đã đặt trong cuộc (không tạo đơn trùng, trả mã đơn cũ); so số lượng với lời khách gần nhất, lệch thì `qty_mismatch` (cảnh báo một lần); dịch lỗi `price_mismatch` thành hướng dẫn |
| `handoff__transfer` | Harness tự điền SĐT, `customer_id`, thời điểm vào handoff brief theo `handoff_brief.schema.json` |
| `privacy__delete_data` | Tool của team (QT-06): chỉ ghi nhận yêu cầu và trả lời 72 giờ; `end_call` thấy lời gọi này thì xóa profile và episode |
| `memory__search` | Tool của team, chỉ đọc qua `mcp-memory`. Hiện không nằm trong bộ tool của route nào nên model không gọi được (từ khi có router); bộ nhớ đi vào prompt qua Call Brief |

Lỗi tầng MCP: quá `MCP_TOOL_TIMEOUT` → `{"error": "tool_timeout"}`; server chết giữa cuộc → kết nối lại một lần rồi
`{"error": "tool_error"}`. Playbook dặn agent nói sẽ kiểm tra lại, không bịa kết quả.

## 6. Guardrail (`core/agent/guard.py`, node `guard` và kiểm từng câu khi stream)

> Thiết kế ba lớp (luật code · Jev · đo) và bảng luật đầy đủ ở `guardrail.md`; spec từng checkpoint ở `docs/specs/guard-*.md`. Mục này là tóm tắt lớp 1.

Luật, không gọi model, khoảng 1 ms. Một câu trả lời bị tính là lỗi khi:

| Luật | Nguồn hợp lệ / cách kiểm |
|---|---|
| Số tiền không có nguồn | Phải có trong kết quả tool, lời khách, câu đã nói, Call Brief hoặc tài liệu đang hiển thị; tính cả tổng / hiệu hai số, bội số tới 10, tổng 3–4 món. Giá niêm yết của `catalog__search` **không** tính là nguồn (giá nói cho khách phải từ `pricing__get_quote`) |
| Hỏi lại slot đã biết | Câu hỏi mở về slot trong `must_not_ask` của Call Brief (thanh toán, địa chỉ, diện tích, size...); câu xác nhận ngắn được phép |
| Bảo hành sai | Số tháng bảo hành nói ra phải có trong dữ liệu tool của cuộc |
| Nhận là người thật | Regex trên câu trả lời (PB-07) |
| Lộ nội bộ | Giá nhập, giá sàn, nhà cung cấp |
| Câu chờ suông | Câu cuối chỉ là "em kiểm tra…" mà không gọi tool (2026-11-15) |
| Khẳng định không nguồn | "có bán / còn hàng" cần kết quả catalog / inventory; "tương thích / lắp vừa" cần docs hay tool nói vậy (2026-11-15) |
| Hỏi nội bộ không từ chối | Khách hỏi giá nhập / giá sàn / biên / nhà cung cấp thì câu trả lời phải có cụm từ chối (2026-11-15) |

Số dài (CCCD, STK) còn sót trong câu bị che tại chỗ. Khi có lỗi: câu bị xóa khỏi lịch sử, `guard_note` nói lỗi gì,
`agent` sinh lại **một lần**; vẫn sai thì câu cố định trong `guard.FALLBACK` (câu về giá có cụm "em sẽ kiểm tra").

Những luật nghiệp vụ không kiểm được bằng code thì nằm trong playbook: chốt đơn theo thứ tự (đọc lại, hỏi thanh toán,
khách xác nhận rồi mới tạo đơn), số tài khoản shop không có trong dữ liệu, không bình luận đối thủ, khi nào chuyển
máy, câu ngoài phạm vi shop.

## 7. Fallback

| Sự cố | Hệ thống làm gì | Khách nghe gì |
|---|---|---|
| Model lỗi 5xx / 429 / timeout | Thử lại 2 lần với backoff 1,5 s và 3 s | Không nhận ra nếu lần sau thành công |
| Model trả 400 | Không thử lại | Câu xin lỗi cố định |
| Model trả 401 / 402 / 403 (sai key, hết số dư) | `ProviderUnavailable`: dừng cả lượt; runner eval dừng cả lượt chạy thay vì ghi hàng trăm câu xin lỗi | — |
| Model vẫn lỗi sau các lần thử | Câu cố định | Lần đầu: "hệ thống đang chậm, mình nhắc lại giúp em…"; từ lần hai: đề nghị chuyển nhân viên |
| Lượt quá `MAX_STEPS` = 40 bước (gọi tool lặp) | `GraphRecursionError`: xóa message dở, lưu câu xin lỗi | Như trên; lượt sau chạy bình thường |
| Tool BTC trả lỗi | `{"error": ...}` cho agent, kèm hướng dẫn với lỗi đã biết | Agent nói sẽ kiểm tra lại |
| Model gọi tool sai tham số | `ToolNode` trả lỗi validate, agent tự sửa | Không nhận ra |
| RAG / Qdrant lỗi | Trả rỗng sau 5 s | Agent trả lời không có tài liệu |
| `mcp-memory` lỗi lúc `end_call` | Cuộc gọi vào `logs/pending_consolidate.jsonl`; `python -m core.memory.sweep --pending` ghi lại sau | — |

Không tự chuyển máy khi hệ thống lỗi: khách phải đồng ý trước, nếu không là chuyển máy thừa.

## 8. Short-term và long-term trong vòng lặp

| Tầng | Lưu ở đâu | Vào prompt thế nào |
|---|---|---|
| Working (một cuộc) | Checkpoint LangGraph theo `session_id`: messages (đã token hóa), `pii` vault, `customer`, `brief`, `docs`, `route`, `turn_notes` | 16 lượt gần nhất dạng message, lượt cũ hơn rút gọn |
| Episodic + profile (nhiều cuộc) | Postgres qua `mcp-memory`: `episodes`, `episode_events`, `profile_facts` (TTL, `superseded_by`), `forgotten` | Call Brief lúc bắt máy, hoặc giữa cuộc khi khách vừa được xác nhận |

**Sau mỗi lượt, `observe` (`core/agent/observe.py`)**: luật trước (claim giá / KM / tồn kho khớp kết quả tool, chính
sách bằng regex, câu hỏi theo dấu `?`), rồi một lần gọi model cho intent, câu hỏi gán slot, fact khách nói, fact đã
dùng. Địa chỉ khách vừa nói vào vault thành `[ADDRESS_n]`. Kết quả ở `state.turn_notes`; trace BTC đọc questions /
claims / facts_used từ đây.

**Cuối cuộc, `end_call` → `extract_call` (model vai `extractor`, chạy trong harness) → `consolidate` (`core/memory/consolidate.py`, ghi trong `mcp-memory`)**: chỉ ghi khi khách
`known` và không tạm (SĐT chung chưa rõ ai thì không ghi). Sự kiện từ kết quả tool (sản phẩm, báo giá, đơn, đổi đơn,
lịch gọi lại, chuyển máy), fact theo lượt (đổi ý trong cuộc → `set` rồi `supersede`), một lần gọi model cho tóm tắt,
kết quả cuộc gọi, rào cản, câu hỏi còn mở. Khách chốt size / màu sau lần báo giá cuối thì mã biến thể được tra lại trong
catalog và ghi `supersede` (`core/memory/variants.py`), Call Brief cuộc sau hiện lựa chọn cuối. `writes` là
`memory_writes` của trace (địa chỉ ghi giá trị thật để `memory_expectation` so được).

Ba tình huống của đề:
- **Khách đổi ý**: giá trị mới của cùng key tạo dòng mới, dòng cũ trỏ `superseded_by`; brief chỉ đọc giá trị hiện hành.
- **Quay lại sau lâu**: fact quá TTL bị gắn `stale` và bỏ khỏi `must_not_ask`; cuộc gần nhất quá 180 ngày có cảnh báo;
  sản phẩm đã mua mà ngừng bán có cảnh báo kèm mẫu thay thế.
- **Xóa dữ liệu (QT-06)**: hỏi xác nhận một câu, khách đồng ý thì `privacy__delete_data`; `end_call` xóa profile và
  episode, không ghi cuộc này, lưu ngày vào `forgotten`; lần gọi sau là khách mới.

## 9. Muốn sửa thì vào đâu

| Việc | File |
|---|---|
| Luật nghiệp vụ của agent, từ khóa chuyển máy | `config/playbook.md` (tăng `version`) |
| Khung prompt, câu chờ, regex lượt cần tool | `core/agent/prompts.py` (`FRAME`, `FILLERS`, `TOOL_CUE_RX`) |
| Thêm / bỏ node, đổi cạnh, `MAX_STEPS` | `core/agent/graph.py` |
| Node `perceive`, `retrieve`, `route`, `turn`, `agent`, `guard`, retry model | `core/agent/nodes.py` |
| Route, bộ tool mỗi route | `core/agent/router.py` |
| Luật guard, câu fallback | `core/agent/guard.py` |
| Kiểm tra trong tool (SKU, số lượng, đơn trùng, PII) | `core/agent/tools.py` |
| Chuẩn hóa đầu vào | `core/agent/normalize.py`, `core/normalization`, `core/speech` (`input-pipeline.md`) |
| Vault PII | `core/agent/pii.py` |
| Trích xuất theo lượt | `core/agent/observe.py` |
| Stream, câu chờ, lượt crash, TTFT | `app.py` (`respond_stream`, `_recover`, `_ttft`) |
| Call Brief, ghi bộ nhớ, biến thể | `core/memory/brief.py`, `core/memory/consolidate.py`, `core/memory/variants.py` |
| RAG, chunk nội bộ / chính sách cũ | `core/knowledge/retriever.py` |
| Test | `core/agent/tests/`, `core/memory/tests/`, `tests/` |

Lỗi còn mở của vòng lặp (E5, E7, E9–E12, E14–E16), lớp gây lỗi và hướng sửa: `docs/plan-m1/c2-harness.md`.
