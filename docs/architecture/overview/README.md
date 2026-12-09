# Kiến trúc tổng thể

Agent telesale tiếng Việt có bộ nhớ dài hạn: hệ thống gồm những phần nào, một cuộc gọi chạy ra sao, và vì sao chọn cách này. Cập nhật 2026-11-24.

![Harness tổng thể](harness-overview.png)

**Sơ đồ.** Kênh vào (Hotline, Zalo, Fanpage, Web UI) → Gateway (FastAPI, ASR/TTS) → Harness. Khung "One turn" là một lượt: chuẩn hóa và che PII → Context → Route → Agent loop (LLM ⇄ tool MCP) → Guard (Jev) → Reply. Long-term memory nạp Call Brief và RAG vào Context; `end_call` trích và ghi lại. LLM Ops (Trace → Eval → Review → Release) đưa playbook và tài liệu đã sửa về bộ nhớ. Sửa: mở `harness-overview.drawio` bằng draw.io, xuất lại PNG.

> **Tóm tắt.** LLM chỉ là một phần. Phần còn lại là **harness**: code quyết định model thấy gì, được gọi tool nào, câu trả lời nào được tới khách, và cuộc gọi được nhớ lại ra sao. Hệ thống nhận cuộc gọi thoại và chat. Mỗi cuộc gọi đi qua ba bước: nhận diện khách và nạp Call Brief, trả lời từng lượt, ghi nhớ lúc kết thúc. Dữ liệu nghiệp vụ, bộ nhớ và tài liệu nằm sau các server MCP. Bên ngoài vòng chạy có một vòng đo và cải tiến không cần fine-tune model.

**Nói đơn giản**

- **Harness**: code bao quanh LLM; giữ trạng thái, chọn tool, kiểm câu trả lời, ghi nhớ.
- **Lượt**: một lần khách nói và agent đáp.
- **Call Brief**: tóm tắt về khách quay lại, dựng lúc bắt máy.
- **MCP server**: một dịch vụ đóng gói một hệ thống (đơn hàng, bộ nhớ, tài liệu) thành tool.
- **Guard**: bước cuối, chặn câu sai luật trước khi tới khách.

---

## 01 · Toàn hệ thống

**Có gì.**

- **Kênh vào**: gọi thoại (ASR Whisper turbo → text → TTS), chat Zalo / Fanpage / web, và web UI cho nhân viên (`ui/`, `gateway/`).
- **Harness** (`app.py`, `core/`): một agent, một graph, LLM thay được qua `.env`.
- **Server MCP** (`mcp_servers/`): `catalog` + `order` bọc dữ liệu BTC, `memory` trên Postgres, `knowledge` trên Qdrant.
- **Đo và cải tiến** (`eval/`, `simulator/`, `core/backoffice/improve/`): chạy offline, không nằm trong đường đi của cuộc gọi.

**Tác dụng.** Gateway và UI chỉ gọi `CallAgent`, không có logic AI. Đổi kênh, đổi model hay đổi UI không đụng tới harness.

---

## 02 · Một cuộc gọi

**Vấn đề.** Đề có nhiều nơi cần chạy cùng một agent: terminal, web UI, runner chấm điểm, simulator. Mỗi nơi tự ghép thì hành vi sẽ lệch nhau.

**Cách làm.** `CallAgent` chỉ có ba hàm:

1. `start_call`: nhận ra khách (SĐT, Zalo, Fanpage; SĐT chung thì hỏi một câu), dựng Call Brief.
2. `respond` / `respond_stream`: một lượt; trả từng câu ngay khi câu đó qua guard.
3. `end_call`: ghi bộ nhớ, trả về `memory_writes` cho trace BTC.

**Tác dụng.** Số đo trên runner chính là hành vi khách thấy trên web. Chi tiết từng bước: [../pipeline/pipeline.md](../harness/pipeline.md).

---

## 03 · Một lượt: vòng lặp harness

**Vấn đề.** Để LLM tự quyết mọi thứ thì nó có thể bịa giá, gọi chuyển máy khi không cần, hoặc trả lời chậm vì gọi tool lòng vòng.

**Cách làm.**

- **Hiểu**: chuẩn hóa tiếng Việt nói (teencode, số đọc bằng chữ, SĐT), che SĐT và địa chỉ bằng token trước khi gửi model.
- **Tra tài liệu**: RAG lấy đoạn chính sách liên quan mỗi lượt.
- **Chọn bộ tool**: luật, không gọi model. Khách hỏi giá thì có tool giá; chưa nói "gặp nhân viên" thì không có tool chuyển máy.
- **LLM ⇄ tool**: model trả lời hoặc gọi tool, đọc kết quả, lặp tới khi xong.
- **Guard**: kiểm từng câu trước khi gửi; sai thì model viết lại.

Có một câu chờ ("Dạ em kiểm tra ngay ạ") gửi trước khi gọi tool, để khách không phải đợi trong im lặng.

**Tác dụng.** TTFT p95 2,4 s (ngưỡng 3 s), HR giá & KM 1,3% (ngưỡng 5%), không chuyển máy thừa (lượt public 22/11). Chi tiết: [../pipeline/harness-graph.md](../harness/harness-graph.md).

---

## 04 · Ba chỗ harness kiểm soát LLM

**Vấn đề.** Một lớp kiểm cuối là không đủ: có lỗi phải chặn trước khi xảy ra (gọi chuyển máy đã bị tính lỗi dù sau đó có chặn).

**Cách làm.**

| Chỗ | Kiểm gì | Ví dụ |
|---|---|---|
| Trước | Bộ tool theo ý khách | Không có `handoff__transfer` nếu khách chưa xin gặp người |
| Trong tool | Tham số do harness điền và kiểm | SĐT, ngày, địa chỉ thật lấy từ state; chỉ tạo đơn với SKU đã báo giá |
| Sau (guard) | Câu trả lời | Số tiền phải có trong kết quả tool; không nhận là người thật; không lộ giá nhập |

Luật nào code kiểm được chính xác (số tiền, đã gọi tool chưa) thì code quyết. Nhận định cần hiểu nghĩa ("đây có phải lời khuyên y tế không") thì hỏi một model chấm riêng, code vẫn quyết cuối.

**Tác dụng.** Lỗi nghiêm trọng bị chặn bằng luật có thể kiểm thử, không phụ thuộc vào việc model "nghe lời". Chi tiết: [../pipeline/guardrail.md](../harness/guardrail.md).

---

## 05 · Bộ nhớ

**Vấn đề.** Khách gọi lại mà agent hỏi lại từ đầu là lỗi chính của call center hiện tại (Repeat-Question Rate).

**Cách làm.** Ba tầng bộ nhớ, ghi bằng code lúc kết thúc cuộc gọi, đọc lại qua Call Brief. Mỗi mẩu ký ức có hạn dùng, có nguồn, và chỉ dữ liệu hệ thống mới ghi được giá và đơn.

**Tác dụng.** RQR giảm 51% so với baseline không bộ nhớ (public 22/11). Chi tiết: [../memory/README.md](../memory/README.md).

---

## 06 · Tool qua MCP

**Vấn đề.** Đề cho chọn MCP (đóng gói hệ thống thành server) hoặc A2A (nhiều agent phối hợp).

**Cách làm.** Chọn MCP. Thứ cần chia sẻ ở bài này là dữ liệu và hành động (CRM, giá, kho, đơn, bộ nhớ khách), không phải quyết định giữa nhiều agent. Agent thấy 13 tool:

| Nhóm | Tool | Loại |
|---|---|---|
| Khách | `crm__get_customer`, `memory__search` | đọc |
| Sản phẩm, giá | `catalog__search`, `inventory__check`, `pricing__get_quote`, `pricing__quote_order` | đọc |
| Chính sách | `policy__search` | đọc |
| Đơn | `order__status` (đọc) · `order__create`, `order__update` (ghi) | |
| Sau cuộc gọi | `schedule__callback`, `handoff__transfer`, `privacy__delete_data` | ghi |

**Tác dụng.** Runner chấm điểm, web UI và vòng cải tiến dùng chung đúng các server agent dùng. A2A sẽ thêm ít nhất một lần gọi LLM mỗi lượt, không giữ được TTFT ≤ 3 s. Chi tiết: [../mcp/README.md](../mcp/README.md).

---

## 07 · Vòng cải tiến

**Vấn đề.** Agent cần tốt lên theo thời gian, nhưng không fine-tune model, và không được học nhầm những câu "hứa đại".

**Cách làm.** Knowledge Gap Loop: câu agent không trả lời được (hoặc phải chuyển máy) được ghi thành ứng viên gắn với cuộc gọi. Người phụ trách kiểm nguyên nhân, nguồn, PII. Chỉ khi thật sự thiếu kiến thức và có nguồn chuẩn mới đưa vào tri thức RAG. Sau đó đo lại trên tập cố định.

**Tác dụng.** Mỗi thay đổi có người chịu trách nhiệm và có số đo trước / sau. Chi tiết: [../../plan-tracking/m1/c5-cai-tien.md](../../plan-tracking/m1/c5-cai-tien.md).

---

## 08 · Quyết định thiết kế

| Chọn | Thay vì | Vì sao | Bằng chứng |
|---|---|---|---|
| Graph cố định (LangGraph) với bước chọn tool bằng luật | Agent tự do gọi tool | Kiểm soát được tool nào có lúc nào; ít vòng lặp thừa | [harness-graph.md](../harness/harness-graph.md) |
| MCP | A2A | Chia sẻ dữ liệu, không chia sẻ quyết định; giữ TTFT | [mcp/README.md](../mcp/README.md) |
| Bộ nhớ có cấu trúc trên Postgres + Call Brief | Nhét cả lịch sử vào prompt / vector DB cho bộ nhớ khách | Cần lọc theo ngày, theo khách, có hạn dùng; prompt ngắn | [memory/README.md](../memory/README.md) |
| Ghi nhớ bằng code lúc kết thúc cuộc | Cho LLM tool ghi bộ nhớ | Không bị khách dẫn dắt; không làm chậm câu trả lời | [memory/README.md](../memory/README.md) mục 02, 07 |
| Guard ba chỗ, code quyết, model chỉ chấm | Một prompt "hãy cẩn thận" | Luật kiểm thử được; BTC tính cả lời gọi tool đã bị chặn | [guardrail.md](../harness/guardrail.md) |
| RAG: BM25 lọc 15 đoạn, ColBERT xếp lại giữ 5 (Qdrant) | Chỉ dense embedding | Bắt đúng từ khóa, số, mã ("COD", "14 ngày") mà vẫn hiểu nghĩa; Recall@5 88% trên 60 câu BTC | [rag/README.md](../rag/README.md) |
| Che SĐT / địa chỉ bằng token trước khi gửi model | Gửi nguyên văn | Model ngoài không thấy dữ liệu thật; trace không lộ PII | [input-pipeline.md](../input/input-pipeline.md) |
| Câu chờ trước khi gọi tool | Im lặng tới khi có kết quả | Giữ TTFT ≤ 3 s khi tool chậm | [harness-graph.md](../harness/harness-graph.md) |
| Model chấm (observer, judge) khác họ với agent | Cùng model | Tránh agent tự chấm điểm mình | [protocol.md](../../eval/protocol.md) |
| Knowledge Gap Loop có người duyệt | Fine-tune / tự học | Đề cấm fine-tune; tránh học nhầm câu hứa đại | [c5-cai-tien.md](../../plan-tracking/m1/c5-cai-tien.md) |

## Bản đồ tài liệu

| Chủ đề | Mở |
|---|---|
| Một cuộc gọi, một lượt, guard | [../harness/](../harness/pipeline.md) |
| Đầu vào chat và audio | [../input/input-pipeline.md](../input/input-pipeline.md) |
| Khách là ai | [../identity/README.md](../identity/README.md) |
| Bộ nhớ | [../memory/README.md](../memory/README.md) |
| Tool và MCP | [../mcp/README.md](../mcp/README.md) |
| Tài liệu chính sách (RAG) | [../rag/README.md](../rag/README.md) |
| Gọi thoại | [../voice/](../voice/audio.md) |
| Đánh giá | [../../eval/README.md](../../eval/README.md) |

