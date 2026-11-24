# Harness graph: một lượt khách đi qua những bước nào

Một lượt chạy chuẩn hóa và che PII trong `app.py`, rồi graph `perceive → [retrieve] → route → turn → (approve → tools ⇄ agent) → guard`, rồi bước `observe` chạy nền. Toàn cảnh một cuộc gọi: [pipeline.md](pipeline.md). Đầu vào audio và chat: [../input/input-pipeline.md](../input/input-pipeline.md). Lỗi còn mở và số đo: [../../plan-tracking/m1/c2-harness.md](../../plan-tracking/m1/c2-harness.md).

## Bốn điều cần nhớ

- **`route` là luật, không gọi model.** Nó chọn bộ tool model được thấy và một gợi ý cho lượt. Tool chuyển máy chỉ có khi lời khách chứa từ khóa chuyển máy (`handoff_cues` trong `config/playbook.md`).
- **Luật nghiệp vụ nằm ở `config/playbook.md`.** File có `version` và ghi vào trace; code chỉ giữ khung prompt.
- **Kiểm soát ở ba chỗ:** trước khi model quyết (bộ tool của route), trong tool (harness kiểm SKU, giá, số lượng, PII) và sau khi model trả lời (`guard`). Chi tiết `guard`: [guardrail.md](guardrail.md).
- **Tool và bộ nhớ dài hạn đi qua MCP** (`mcp-catalog`, `mcp-memory`): [../mcp/README.md](../mcp/README.md).

## Một lượt

![Một lượt respond](pipeline-turn.svg)

Vòng harness của đề khớp với code như sau:

| Bước của đề | Code | Việc |
|---|---|---|
| Nhận thức | `normalize_text`, `pii.redact`, `perceive`, `identify_turn` | Đưa lời khách về một dạng, che PII, biết ai đang nói |
| Truy hồi | `start_call` (Call Brief), `retrieve` (RAG) | Nạp ngữ cảnh khách cũ và tài liệu chính sách |
| Lập kế hoạch | `route` (luật), rồi `turn` / `agent` (model) | Route giới hạn việc được làm; model chọn trả lời hay gọi tool |
| Gọi tool | `tools` → `mcp-catalog` | Tool BTC với `on` = ngày gọi |
| Quan sát | `ToolMessage` → `agent`; `observe` sau lượt | Agent đọc kết quả tool; observe trích dữ liệu có cấu trúc |
| Kiểm tra | `guard` và kiểm từng câu khi stream | Chặn câu sai luật trước khi tới khách |
| Ghi nhớ | checkpoint mỗi lượt; `consolidate` ở `end_call` | Lưu lịch sử cuộc gọi, cuối cuộc ghi fact và tóm tắt |

### Trước graph (`app.py: respond_stream`)

1. Đợi `observe` của lượt trước, để `turn_notes` đúng thứ tự.
2. `normalize_text`: teencode ("ko" → "không"), số đọc bằng chữ, SĐT, tiền, ngày giờ, đơn vị. Một hàm cho cả chat và transcript ASR. Lời khách rỗng là lượt chốt cuộc, model nhận `CLOSING_CUE`.
3. `pii.redact` chạy sau chuẩn hóa: SĐT → `[PHONE_n]`, địa chỉ đã biết → `[ADDRESS_n]`, CCCD / STK → `****1234`. Giá trị thật chỉ ở `state.pii`.
4. Câu chờ ("Dạ em kiểm tra ngay ạ") gửi ngay khi lời khách khớp `TOOL_CUE_RX` (hỏi giá, tồn kho, lên đơn). Mỗi lượt một câu, tắt bằng `HARNESS_FILLER`.
5. Chạy graph ở chế độ stream. Mỗi câu của model được giữ tới khi hết câu, qua luật guard, đạt thì mới gửi.
6. Ghi `stream_stats` (TTFT tới câu đầu và tới câu có nội dung sau tool), rồi lên lịch `observe`.

Lượt bị crash: message dở bị xóa, khách nhận câu xin lỗi cố định, lượt sau chạy bình thường.

### `route` (`core/agent/router.py`)

`route` đọc lời khách đã bỏ dấu và chọn bộ tool. Model không thể gọi tool nằm ngoài bộ của route. Nhóm tra cứu (`crm__get_customer`, `catalog__search`, `inventory__check`, `pricing__get_quote`) có ở mọi route.

| Route | Khi nào | Tool thêm |
|---|---|---|
| `xoa_du_lieu` | "xóa hết thông tin của anh" | `privacy__delete_data` (chỉ còn `crm__get_customer`) |
| `chuyen_may` | từ khóa `handoff_cues`: gặp nhân viên, người thật, bác sĩ, dị ứng, khiếu nại | `handoff__transfer`, `schedule__callback` |
| `don_cu` | mã đơn, đơn hôm trước, đổi size, đổi địa chỉ | `order__status`, `order__update` |
| `chot_don` | lên đơn, chốt, lấy luôn, chuyển khoản, COD | `pricing__quote_order`, `order__create`, `schedule__callback` |
| `hen_goi_lai` | gọi lại, để hỏi chồng, suy nghĩ thêm | `schedule__callback` |
| `gia_ton_kho` | giá, còn hàng, khuyến mãi | `pricing__quote_order` |
| `chinh_sach_thong_so` | bảo hành, đổi trả, phí ship, thông số | không |
| `khac` (mặc định) | không khớp route nào | đơn hàng, sau bán, hẹn gọi lại, xóa dữ liệu; không có `handoff__transfer` |
| `ket_thuc` | lượt chốt cuộc | tra cứu, đơn hàng, hẹn gọi lại |

Ba luật đặc biệt:
- Câu trả lời ngắn (≤ 6 từ) không có từ khóa giữ route của lượt trước ("chị ở quận 7 nha" sau "lên đơn").
- Đã có đơn trong cuộc mà khách nói "lên đơn" nữa thì vào `don_cu`, không tạo đơn thứ hai.
- `handoff__transfer` chỉ có ở `chuyen_may` vì `reference_eval.py` của BTC đếm mọi lời gọi chuyển máy không cần thiết, kể cả khi tool từ chối. Phải chặn trước khi model gọi.

### Prompt (`core/agent/nodes.py: _prompt`)

Hai system message, phần tĩnh đứng trước để provider cache prefix:
- **Tĩnh:** `SYSTEM_PROMPT` (`FRAME` trong `prompts.py` + playbook), ngày gọi, khối "Khách hàng" (không có SĐT), Call Brief.
- **Theo lượt:** tài liệu chính sách (RAG), đầu cuộc rút gọn, ghi chú guard, gợi ý "## Lượt này" của route.

Sau đó là 16 lượt gần nhất dạng message (`MEMORY_HISTORY_TURNS`); lượt cũ hơn thành dòng `KH:` / `AG:`, bỏ JSON tool.

### Tool (`core/agent/tools.py`)

Server MCP không biết gì về cuộc gọi; mọi kiểm tra theo cuộc gọi nằm ở wrapper này.

| Tool | Harness làm gì |
|---|---|
| Mọi tool | Điền `on`; SĐT từ `state.customer` hoặc `phone_ref`; địa chỉ thật từ vault; SĐT trong kết quả thành token; bỏ field `_...` (giá sàn) |
| `crm__get_customer`, `order__status` | Chỉ trả dữ liệu đầy đủ của khách đang nói chuyện |
| `pricing__get_quote` | Tên sản phẩm → SKU qua catalog khi có đúng một kết quả |
| `order__create` | Phân giải SKU theo tên; tự báo giá mẫu chưa báo; bỏ dòng đã đặt (không tạo đơn trùng); so số lượng với lời khách, lệch thì `qty_mismatch`; dịch lỗi `price_mismatch` thành hướng dẫn |
| `handoff__transfer` | Tự điền SĐT, `customer_id`, handoff brief theo `handoff_brief.schema.json` |
| `privacy__delete_data` | Ghi nhận yêu cầu, trả lời 72 giờ; `end_call` thấy lời gọi này thì xóa profile và episode |

Quá `MCP_TOOL_TIMEOUT` thì tool trả `{"error": "tool_timeout"}`. Server chết giữa cuộc thì kết nối lại một lần, rồi trả `{"error": "tool_error"}`. Playbook dặn agent nói sẽ kiểm tra lại, không bịa kết quả.

### Sau graph (`observe`)

`observe` chạy nền nên không cộng vào latency. Nó chạy luật trước (claim giá, KM, tồn kho khớp kết quả tool; chính sách bằng regex; câu hỏi theo dấu `?`), rồi gọi model một lần lấy `intent`, câu hỏi gán slot, fact khách nói, fact đã dùng. Địa chỉ khách vừa nói vào vault thành `[ADDRESS_n]`. Kết quả ở `state.turn_notes`; trace BTC đọc questions, claims, facts_used từ đây.

## Fallback

| Sự cố | Hệ thống làm gì | Khách nghe gì |
|---|---|---|
| Model lỗi 5xx / 429 / timeout | Thử lại 2 lần, backoff 1,5 s và 3 s | Không nhận ra nếu lần sau thành công |
| Model trả 400 | Không thử lại | Câu xin lỗi cố định |
| Model trả 401 / 402 / 403 | `ProviderUnavailable`: dừng cả lượt (runner eval dừng cả lượt chạy) | — |
| Vẫn lỗi sau các lần thử | Câu cố định | Lần đầu xin nhắc lại; từ lần hai đề nghị chuyển nhân viên |
| Quá `MAX_STEPS` = 40 bước | Xóa message dở, lưu câu xin lỗi | Như trên; lượt sau chạy bình thường |
| Tool BTC trả lỗi | `{"error": ...}` cho agent | Agent nói sẽ kiểm tra lại |
| RAG / Qdrant lỗi | Trả rỗng sau 5 s | Agent trả lời không có tài liệu |
| `mcp-memory` lỗi lúc `end_call` | Ghi vào `logs/pending_consolidate.jsonl`; `python -m core.memory.sweep --pending` ghi lại sau | — |

Hệ thống không tự chuyển máy khi lỗi: khách phải đồng ý trước, nếu không là chuyển máy thừa.

## Bộ nhớ trong vòng lặp

Thiết kế đầy đủ (ghi, Call Brief, hết hạn, truy vết nguồn, chống đầu độc): [../memory/README.md](../memory/README.md).

| Tầng | Lưu ở đâu | Vào prompt thế nào |
|---|---|---|
| Working (một cuộc) | Checkpoint LangGraph theo `session_id`: messages (đã token hóa), `pii`, `customer`, `brief`, `docs`, `route`, `turn_notes` | 16 lượt gần nhất, lượt cũ rút gọn |
| Episodic + profile (nhiều cuộc) | Postgres qua `mcp-memory`: `episodes`, `episode_events`, `profile_facts` (TTL, `superseded_by`), `forgotten` | Call Brief lúc bắt máy, hoặc giữa cuộc khi khách vừa được xác nhận |

Ba tình huống của đề:
- **Khách đổi ý:** giá trị mới của cùng key tạo dòng mới, dòng cũ trỏ `superseded_by`; brief chỉ đọc giá trị hiện hành.
- **Quay lại sau lâu:** fact quá TTL bị gắn `stale` và bỏ khỏi `must_not_ask`; cuộc gần nhất quá 180 ngày có cảnh báo; sản phẩm đã mua mà ngừng bán có cảnh báo kèm mẫu thay thế.
- **Xóa dữ liệu (QT-06):** hỏi xác nhận một câu; khách đồng ý thì `privacy__delete_data`; `end_call` xóa profile và episode, lưu ngày vào `forgotten`; lần gọi sau là khách mới.

Chi tiết ghi cuối cuộc: [pipeline.md](pipeline.md) mục `end_call`.

## Muốn sửa thì vào đâu

| Việc | File |
|---|---|
| Luật nghiệp vụ, từ khóa chuyển máy | `config/playbook.md` (tăng `version`) |
| Khung prompt, câu chờ, regex lượt cần tool | `core/agent/prompts.py` |
| Thêm / bỏ node, đổi cạnh, `MAX_STEPS` | `core/agent/graph.py` |
| Node `perceive`, `retrieve`, `route`, `turn`, `agent`, `guard`, retry model | `core/agent/nodes.py` |
| Route và bộ tool mỗi route | `core/agent/router.py` |
| Luật guard, câu fallback | `core/agent/guard.py` |
| Kiểm tra trong tool | `core/agent/tools.py` |
| Chuẩn hóa đầu vào | `core/agent/normalize.py`, `core/normalization`, `core/speech` |
| Vault PII | `core/agent/pii.py` |
| Trích xuất theo lượt | `core/agent/observe.py` |
| Stream, câu chờ, lượt crash, TTFT | `app.py` |
| Call Brief, ghi bộ nhớ | `core/memory/brief.py`, `consolidate.py`, `variants.py` |
| RAG | `core/knowledge/retriever.py` |
| Test | `core/agent/tests/`, `core/memory/tests/`, `tests/` |
