# C.2 Harness Agent — tình trạng và việc còn lại

> Tiêu chí 2 (22%, nặng nhất): vòng lặp harness rõ ràng, có kiểm soát · Session Continuity: nhận diện khách gọi lại + Call Brief + không hỏi lại (bắt buộc) · bộ nhớ phân tầng, xử lý khách đổi ý · guardrail chống bịa giá, fallback khi lỗi.
> Cập nhật: 2026-11-07. **Để sau, bàn với team trước khi làm.** File này chỉ ghi tình trạng và danh sách việc; chi tiết thiết kế đang có ở `docs/architecture/harness-graph.md`, `identity.md`, `rag.md` và `docs/harness-checklist.md`.

**Đọc nhanh trong một phút**
- Đây là phần làm được nhiều nhất: graph `perceive → [retrieve] → turn → (tools ⇄ agent) → guard`, nhận diện khách (kể cả SĐT dùng chung), Call Brief có kiểm tra tính mới theo ngày, bộ nhớ 3 tầng, guard luật + fallback, 9 tool BTC. 146 test xanh (chạy 2026-11-07).
- Chưa có số đo nào ngoài máy dev. Lần chạy thử gần nhất (2026-11-04, *checklist*) `SAMPLE-01` call_2 tạo đơn sai mẫu (AirPure X thay vì Y) — đây là kịch bản lõi Case 1.
- TTFT chưa đo đúng quy tắc BTC; không stream nên TTFT = Total; mỗi lượt 1,2–4,5 s với tới 3 lần gọi LLM *(checklist)* → ngưỡng p95 ≤ 3 s có rủi ro.

---

## Checklist M1 (yêu cầu đề ↔ đã làm)

Session Continuity (bắt buộc số 1)
- [x] Nhận diện khách gọi lại qua SĐT; qua Zalo ID / FB ID (Case 2, `SAMPLE-04`) — `core/identity/`
- [x] Hai người dùng chung một SĐT: hỏi đang nói với ai, không nạp lịch sử của ai trước khi rõ — `prompts.py:70`
- [x] Khách lạ (không có trong CRM): hồ sơ tạm `N-…`
- [x] Call Brief đúng `call_brief.schema.json`: khách là ai, mấy cuộc, sản phẩm + giá / KM đã báo, rào cản, hành động đề xuất — `core/memory/brief.py`
- [x] Call Brief ≤ 5 s, `latency_ms` đo từ lúc nhận diện, `precomputed_parts` khai báo — 4–17 ms trên máy dev *(checklist)*
- [x] Kiểm tra tính mới lúc nhận diện: KM còn hạn, giá hôm nay, tồn kho, trạng thái đơn (`DIEU-CHINH-DE` mục 6)
- [x] Brief dựng giữa cuộc khi khách vừa thành "đã biết" (chat FB gõ SĐT) — `nodes.py:154`
- [x] Mở đầu bằng xác nhận tiếp nối; `must_not_ask`; chỉ xác nhận, không hỏi mở — trong prompt `prompts.py:159-162`
- [ ] Đã kiểm chứng trên 7 kịch bản mẫu: 3/4 ca đã thử đúng, `SAMPLE-01` sai mẫu *(checklist 2026-11-04)*; `SAMPLE-02/06/07` chưa thử
- [ ] Không hỏi lại slot đã biết đo bằng RQR trên trace — chờ C.4

Bộ nhớ phân tầng
- [x] Working: `CallState` checkpoint Postgres theo `session_id`; cửa sổ 16 lượt, không tách cặp tool call / result — `nodes.py:30`
- [x] Episodic: `episodes` + `episode_events` ghi ở `end_call`
- [x] Profile: `profile_facts` có TTL theo key, `superseded_by` khi khách đổi ý
- [x] Ghi gì / không ghi gì: whitelist key, `VALID`, không ghi khi SĐT chung / khách tạm
- [ ] Khách đổi ý trong cùng cuộc có cặp `set` / `supersede` trong `memory_writes` — C.1 mục B
- [ ] Fact từ tool (giá đã báo, đơn) lưu vào state và vào prompt để không gọi lại tool — *(checklist, chưa làm)*

Tích hợp công cụ
- [x] ≥ 3 tool: 9 tool BTC + `privacy__delete_data`; tên và tham số theo `tools.schema.json` (`__` thay `.`) — `core/loop/tools.py`
- [x] Giá lấy từ tool: `order__create` chặn SKU chưa báo giá; guard chặn số tiền không có nguồn
- [x] Tool nhận `on` = ngày cuộc gọi từ state
- [x] Handoff brief đúng `handoff_brief.schema.json`
- [x] Lọc kết quả `crm__get_customer` / `order__status` theo khách đang nói
- [ ] Bọc thành MCP — C.3

Guardrail và fallback
- [x] Bịa giá: số tiền trong câu trả lời phải có trong tool / brief / docs / lời khách, sai thì sinh lại 1 lần rồi câu cố định — `guard.py`
- [x] Nhận là người thật (PB-07); lộ nội bộ (giá nhập, giá sàn, nhà cung cấp)
- [x] LLM lỗi / trả rỗng: retry 3, câu xin lỗi cố định, lần 2 đề nghị chuyển máy
- [x] Tool loop: `MAX_STEPS = 40`; lượt crash được dọn, lịch sử sạch
- [x] Tool lỗi: trả `{"error": ...}` cho LLM, prompt dặn không bịa
- [ ] ASR trả rác / câu không rõ: prompt có dặn xin nhắc lại; chưa có bước chuẩn hóa (C.1 mục D)
- [ ] KM-06 (giá sàn) và KM-02 (chương trình chưa bắt đầu) còn lọt vào prompt qua RAG *(checklist)*
- [ ] Guard claim KM / tồn kho (ngoài số tiền) — HR về KM chưa có luật

Hiệu năng (bảng C.2 đã sửa trong `DIEU-CHINH-DE` mục 1)
- [x] Call Brief ≤ 5 s
- [ ] TTFT p95 ≤ 3 s — chưa stream, chưa đo ≥ 100 lượt theo `eval/huong-dan-do-latency.md`
- [ ] Total p95 ≤ 8 s — chưa đo theo quy tắc
- [x] 1 phiên đồng thời

Trình bày và bảo vệ (đề yêu cầu "trình bày và bảo vệ được")
- [x] Đưa gì vào prompt, cắt gì khi dài — `harness-graph.md` mục 5, `rag.md` mục 10
- [x] Khi nào gọi tool, khi nào không — prompt + `_offered`
- [x] Xử lý lỗi: tool timeout, LLM sai định dạng — `harness-graph.md` mục 3–4
- [x] Khi nào chuyển người thật, bàn giao gì — `HandoffBrief`, prompt PB-07

## Danh sách việc còn lại (chưa xếp thứ tự, chờ bàn với team)

Lấy từ `docs/harness-checklist.md`, gom theo mức ảnh hưởng tới điểm:

**Ảnh hưởng TSR / RQR trực tiếp**
1. `SAMPLE-01` call_2 chọn sai mẫu: brief có `considering` xếp hạng, prompt dặn lấy mẫu đầu; cần chạy lại sau khi C.1-B đổi `facts` theo lượt để xem còn sai không, rồi mới sửa prompt.
2. Chạy đủ 7 kịch bản mẫu, ghi kết quả vào checklist (chờ runner C.4 thì tự động).
3. Lưu fact từ tool vào state (`quotes`, `orders`, `callbacks`) và đưa vào prompt; không gọi lại `catalog__search` khi đã biết SKU.
4. Xử lý khách trì hoãn ("để chị xem thêm"): hẹn gọi lại hoặc hỏi băn khoăn (PB-03).

**Ảnh hưởng latency**
5. Stream câu trả lời cuối (`astream`, `stream_mode="messages"`) để có TTFT thật; không stream bản nháp.
6. Giảm số lần gọi LLM mỗi lượt (lượt 1 hiện 3 lần). Decider chỉ chạy khi câu có SĐT (đã làm); xem lại `turn` + `agent` sau tool.
7. Rút gọn schema tool (~2,4K token / lần gọi, `handoff__transfer` 714): harness tự dựng HandoffBrief từ state; giữ prefix prompt cố định để provider cache.

**Ảnh hưởng HR / guardrail**
8. Che KM-06, KM-02 khỏi prompt.
9. Luật claim KM / tồn kho trong guard (nếu C.1-B `claims_from_tools` làm xong thì tái dùng).

**Khác**
10. `phone_owner` 94% → 88% sau khi tắt thinking: tách câu hỏi "số của ai / số dùng để làm gì".
11. Prompt văn nói 1–3 câu, không markdown (J06 của LLM-judge).
12. `customer_identities` (map zalo / fb → customer_id học được): chỉ cần nếu bộ ẩn có ca khách tự cho FB ID mà CRM không có.

Phụ thuộc: 1, 3, 9 nên làm sau C.1-B; 5, 6, 7 đo lại sau C.3 (MCP thêm một bước gọi).
