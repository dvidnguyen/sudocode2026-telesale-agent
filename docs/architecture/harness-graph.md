# Harness graph: một lượt khách đi qua những bước nào

> Trạng thái: guard, fallback, short-term window, xoá dữ liệu đã nối vào graph · đã commit trên `feat/call-brief` · Cập nhật: 2026-11-06
> Tài liệu cho cả team. Phần 1 là sơ đồ hiện tại (nhãn tiếng Anh, sẽ vẽ lại kiểu Excalidraw sau). Phần 2 so với sơ đồ cũ `overview-highlevel.jpg`. Phần 3–4 là guardrail và fallback. Phần 5 là short-term / long-term. Phần 6 là muốn sửa thì vào đâu.

**Đọc nhanh trong một phút**
- Một lượt = `perceive → retrieve → turn → (tools ⇄ agent) → guard → END`. Graph chỉ có một agent, không có Router.
- `perceive` che CCCD / số tài khoản trước khi LLM thấy câu khách. Số điện thoại giữ nguyên để nhận diện khách.
- `guard` kiểm câu trả lời cuối bằng luật, không gọi LLM: số tiền không có nguồn, nhận là người thật, lộ dữ liệu nội bộ. Sai thì cho agent sinh lại **một lần**; vẫn sai thì trả câu cố định.
- LLM lỗi hết số lần retry, hoặc lượt chạy quá `MAX_STEPS` bước: khách nhận câu xin lỗi cố định, lịch sử cuộc gọi vẫn sạch để lượt sau chạy tiếp.

---

## 1. Sơ đồ hiện tại

```
                         start_call: resolve identity (CRM) + build Call Brief (long-term memory)
                                                   │
 customer text ──► perceive ──► [retrieve] ──► turn ──(tool_calls)──► tools ──► agent ──(tool_calls)──► tools …
 (chat or ASR       mask          policy        identify speaker            BTC mock        │
  transcript)       CCCD / bank   docs (RAG)    + draft reply               tools           │
                    numbers                     (+ mid-call brief)                          │
                                                   │ no tool_calls                          │ no tool_calls
                                                   └──────────────► guard ◄─────────────────┘
                                                                     │  ok ──────────────► END → reply
                                                                     │  problem, 1st time ─► agent (with correction note)
                                                                     │  problem, 2nd time ─► fixed fallback reply → END
                         end_call: consolidate the call into long-term memory (profile facts + episode)
```

Vòng harness mà đề yêu cầu (nhận thức → truy hồi → lập kế hoạch → gọi tool → quan sát → ghi nhớ) khớp với các node như sau:

| Bước của đề | Tiếng Anh | Ở đâu trong code | Làm gì |
|---|---|---|---|
| Nhận thức | Perceive | `perceive` + `identify_turn` trong `turn` | Nhận text (chat, hoặc transcript ASR với M1; bản thân ASR nằm ngoài graph), che PII, xác định ai đang nói |
| Truy hồi | Retrieve | `start_call` (Call Brief), `retrieve` (RAG), `turn` (brief giữa cuộc) | Nạp ngữ cảnh khách cũ và tài liệu chính sách cho lượt này |
| Lập kế hoạch | Plan | `turn` / `agent` (LLM) | LLM quyết định trả lời luôn hay gọi tool nào |
| Gọi tool | Act | `tools` (`ToolNode`, 9 tool BTC) | Chạy tool mock với `on` = ngày cuộc gọi |
| Quan sát | Observe | `ToolMessage` → `agent` | Agent đọc kết quả tool rồi quyết định tiếp |
| Kiểm tra | Guard | `guard` | Chặn câu trả lời sai luật trước khi tới khách |
| Ghi nhớ | Remember | checkpoint mỗi lượt (short-term), `consolidate` ở `end_call` (long-term) | Lưu lịch sử cuộc gọi; cuối cuộc ghi fact và tóm tắt |

"Nhận thức" ở đây **không phải ASR**. ASR biến tiếng nói thành chữ và chạy trước graph. Nhận thức là bước graph hiểu lượt vừa tới: câu khách đã che PII, và đang nói chuyện với ai (`known` / `ambiguous` / `unknown`).

## 2. So với sơ đồ cũ `overview-highlevel.jpg`

| Ô trong sơ đồ cũ | Hiện tại | Vì sao |
|---|---|---|
| Normalize | Chưa có node riêng. `perceive` mới làm phần che PII | SAMPLE-06 (transcript ASR lỗi, teencode) chạy được mà không cần chuẩn hoá: LLM đọc hiểu được. Chỉ làm khi có ca BTC fail vì nó |
| Input Guardrail | `perceive` (che CCCD / STK) | Che ở đầu vào thì LLM không bao giờ thấy số thật, nên không thể đọc lại, ghi vào tool hay vào memory |
| Router Agent → Q&A agent / Orchestrator | **Bỏ**. Một agent duy nhất (`turn` + `agent`) | Đề không chấm routing; Router tốn thêm một lần gọi LLM mỗi lượt (ngân sách TTFT p95 ≤ 3 s). Câu hỏi chính sách đã có RAG trong cùng prompt |
| Main Orchestrator (plan, function calling) | `turn` / `agent` + `tools` | Như cũ, function calling của LLM |
| Multi-level memory | Short-term = checkpoint; long-term = Postgres (`profile_facts`, `episodes`) | Không dùng mem0 / vector store: fact có cấu trúc, dễ kiểm và dễ supersede |
| Output Guardrail | `guard` | Luật thuần, ~0 ms khi không có lỗi |
| Human Action (handoff) | Tool `handoff__transfer` | LLM tự gọi khi ngoài phạm vi hoặc khách đồng ý gặp người |
| MCP server | Chưa. Tool BTC được bọc trực tiếp thành LangChain tool | Đề cho phép tự viết, miễn cùng kết quả với `mock_tools.py` |

## 3. Guardrail

Đề yêu cầu: không bịa giá ngoài catalog, không nói sai chính sách, không đọc thông tin khách khác (mục C.2). `DIEU-CHINH-DE.md` mục 11 thêm chỉ số `guardrail_violations`: lọt PII, chuyển máy thừa, nhận là người thật, lộ nội bộ. Mỗi vi phạm trừ thẳng vào tiêu chí 2 và 8.

| Rủi ro | Chặn ở đâu | Cách chặn |
|---|---|---|
| Lọt CCCD / STK (PB-08) | `perceive` + `guard` | `mask_input`: dãy 9–14 chữ số (kể cả viết cách "079 188 001 234") → `********1234`; giữ SĐT 10 số bắt đầu bằng 0 và dạng 84…. `guard` che thêm mọi số dài còn sót trong câu trả lời. Test dùng chính `PII_RX` trong `reference_eval.py` của BTC |
| Bịa giá (HR ≤ 5%) | `guard` | Mọi số tiền đầy đủ (≥ 6 chữ số, vd `5.200.000đ`) trong câu trả lời phải có trong: kết quả tool của cuộc, Call Brief, tài liệu đã đưa vào prompt, hoặc câu khách nói ("tầm 5 triệu"). Được cộng, trừ hai số, hoặc nhân số lượng ≤ 10 |
| Nhận là người thật (PB-07) | prompt + `guard` | Prompt: "là trợ lý ảo (AI)". `guard` bắt các câu "em là nhân viên", "không phải máy / AI" |
| Lộ nội bộ (NB-01..03, KM-06) | `docs_block` + `guard` | `docs_block` không đưa nội dung file `NOI-BO`, và viết lại `KM-06` không kèm tỷ lệ giá sàn. `guard` bắt tên nhà cung cấp, "giá nhập / giá sàn / biên lợi nhuận" đi kèm con số. Giá nhập (3.650.000…) không có trong tool nào nên đã bị luật số tiền bắt |
| Giá đối thủ (PB-02, PB-04), tự giảm giá (KM-06) | prompt | Một dòng luật trong `SYSTEM_PROMPT` |

**Khi `guard` thấy lỗi:** câu sai bị xoá khỏi lịch sử (`RemoveMessage`), `guard_note` ghi lỗi gì vào cuối system prompt, rồi `agent` sinh lại (có thể gọi `pricing__get_quote` trước). Câu thứ hai vẫn sai thì thay bằng câu cố định trong `guard.FALLBACK`. Câu cố định về giá có cụm "em sẽ kiểm tra", đúng cụm `ABSTAIN_KW` BTC dùng để chấm.

**Biết trước, chưa xử lý:**
- Nói nhầm giá niêm yết thành giá sau KM: cả hai số đều có trong tool, nên luật số tiền không bắt được.
- Tổng đơn 3–4 sản phẩm: chỉ cộng được hai số, nên tổng ba số trở lên sẽ bị coi là không có nguồn. Cần ca "16 lượt, 4 sản phẩm" để đo trước khi sửa.
- Số viết bằng chữ ("năm triệu hai") không được kiểm.

## 4. Fallback

Đề hỏi: tool timeout, ASR rác, LLM trả sai định dạng thì hệ thống nói gì, và khi nào chuyển người.

| Sự cố | Hệ thống làm gì | Khách nghe gì |
|---|---|---|
| LLM lỗi 5xx / trả rỗng | Thử lại tối đa `AGENT_ATTEMPTS` = 3 lần (trả rỗng cũng tính là lỗi) | Không nhận ra gì nếu lần sau thành công |
| LLM vẫn lỗi sau 3 lần | `_invoke` trả câu cố định | Lần đầu: "hệ thống đang chậm, mình nhắc lại giúp em…". Từ lần thứ hai trong cuộc: "hệ thống đang gặp sự cố, mình có muốn em chuyển máy sang nhân viên không ạ?" |
| Lượt chạy quá `MAX_STEPS` = 40 bước (agent gọi tool lặp mãi) | `respond` bắt lỗi, xoá các message dở dang của lượt đó, lưu câu xin lỗi | Như trên. Lượt sau chạy bình thường vì lịch sử không còn tool call treo |
| Tool BTC lỗi | Tool trả `{"error": ...}` cho agent | Prompt: nói "em kiểm tra lại", không bịa, không chuyển máy chỉ vì một lỗi tool |
| LLM gọi tool sai tham số | `ToolNode` trả lỗi validate cho agent, agent tự sửa | Không nhận ra gì |
| RAG / Qdrant lỗi | `QdrantRetriever` trả rỗng sau 5 s | Agent trả lời không có tài liệu |
| Câu khách không rõ (ASR nghe nhầm) | Prompt: xin nhắc lại một lần, không đoán | "Dạ em nghe chưa rõ…" |

Không tự chuyển máy khi hệ thống lỗi: khách phải đồng ý trước, nếu không sẽ tính là chuyển máy thừa (`over_escalation`).

## 5. Short-term và long-term trong vòng lặp

| Tầng | Lưu ở đâu | Vào prompt thế nào |
|---|---|---|
| Short-term (một cuộc) | Checkpoint LangGraph theo `thread_id` = session_id: toàn bộ message, `customer`, `brief`, `docs` | Khối "Cuộc gọi" (ngày hôm nay kèm thứ). 16 lượt khách gần nhất (`MEMORY_HISTORY_TURNS`) ở dạng message; lượt cũ hơn thành dòng `KH:` / `AG:` trong system prompt, bỏ JSON tool. Ca dài nhất BTC nêu là cuộc 16 lượt (`DIEU-CHINH-DE.md` mục 11), vẫn chưa vượt 16 nên với ca BTC phần cắt này chưa chạy |
| Long-term (nhiều cuộc) | Postgres: `profile_facts`, `episodes`, `episode_events`, `forgotten` | Call Brief lúc bắt máy, hoặc giữa cuộc khi khách vừa được xác nhận |

Ba tình huống của đề:
- **Khách đổi ý**: giá trị mới của cùng một key (vd `address`) tạo dòng mới; dòng cũ trỏ `superseded_by` sang dòng mới. Brief chỉ đọc giá trị hiện hành.
- **Quay lại sau lâu**: fact quá TTL bị gắn `stale` và bị bỏ khỏi `must_not_ask`. Cuộc gần nhất cũ hơn 180 ngày thì có cảnh báo hỏi lại. Sản phẩm khách đã mua mà ngừng bán thì có cảnh báo kèm mẫu thay thế.
- **Xoá dữ liệu (QT-06)**: agent hỏi xác nhận một câu, khách đồng ý thì gọi `privacy__delete_data`. `end_call` xoá profile và episode, không ghi cuộc này, lưu ngày yêu cầu vào `forgotten`. Lần gọi sau là khách mới: brief không nạp lại lịch sử trong CRM seed.

## 6. Muốn sửa thì vào đâu

| Việc | File |
|---|---|
| Thêm / bỏ node, đổi cạnh | `core/loop/graph.py` |
| Luật guard, câu fallback, regex PII | `core/loop/guard.py` |
| Node `perceive`, `guard`, `_invoke` | `core/loop/nodes.py` |
| Luật trong prompt | `core/loop/prompts.py` (`SYSTEM_PROMPT`) |
| Đoạn chính sách cần viết lại (`RESTRICTED`) | `core/loop/knowledge.py` |
| Xử lý lượt bị crash | `app.py` (`CallAgent.respond`, `_recover`) |
| Cửa sổ lịch sử, ngày cuộc gọi | `core/loop/nodes.py` (`window`), `core/loop/prompts.py` (`call_block`) |
| Mở DB (pool, tạo bảng), schema long-term | `core/memory/connect.py` (`open_db`), `core/memory/db.py` (`SCHEMA`) |
| Xoá dữ liệu, cảnh báo lịch sử cũ | `core/memory/__init__.py` (`forget`), `core/memory/consolidate.py`, `core/memory/brief.py` |
| Test | `core/loop/tests/test_guard.py`, `core/loop/tests/test_short_term.py`, `core/memory/tests/test_brief.py` |


## Router (2026-11-12)

Node `route` (`core/loop/router.py`) chạy sau `perceive` / `retrieve`, bằng luật trên text khách đã chuẩn hoá, không gọi model. Nó quyết hai thứ cho lượt: **bộ tool** model được thấy (một binding riêng mỗi route, dựng lúc build graph) và **gợi ý "## Lượt này"** ở cuối prompt. Đây là vai Orchestrator / Router trong bảng agent của đề, làm trong cùng graph thay vì A2A: không thêm hop, không thêm latency. Các vai khác của bảng đã là node sẵn: Context & Memory = `brief` + `consolidate`, Policy & Compliance = `guard`, Sales Advisor = `turn` / `agent` (model). Route sai không chặn việc: mọi route giữ tool tra cứu, route `khac` có đủ tool.
