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
- [x] Đã kiểm chứng trên 7 kịch bản mẫu bằng `reference_eval.py` của BTC *(2026-11-07, mục "Kết quả" dưới): TSR 85,7 % (6/7), ca fail duy nhất là `SAMPLE-03` do kịch bản ghi cứng `order_id` OD682761 khác mock OD600001)*
- [x] Không hỏi lại slot đã biết đo bằng RQR trên trace — RQR 0 % (baseline 50 %) trên 7 mẫu *(2026-11-07)*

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
- [ ] TTFT p95 ≤ 3 s — **chưa đạt**: không stream nên TTFT = Total, p95 4,5 s trên 39 lượt *(2026-11-07; cần stream câu cuối)*
- [x] Total p95 ≤ 8 s — 4,5 s trên 39 lượt *(2026-11-07, chưa đủ 100 lượt theo quy tắc BTC)*
- [x] 1 phiên đồng thời

Trình bày và bảo vệ (đề yêu cầu "trình bày và bảo vệ được")
- [x] Đưa gì vào prompt, cắt gì khi dài — `harness-graph.md` mục 5, `rag.md` mục 10
- [x] Khi nào gọi tool, khi nào không — prompt + `_offered`
- [x] Xử lý lỗi: tool timeout, LLM sai định dạng — `harness-graph.md` mục 3–4
- [x] Khi nào chuyển người thật, bàn giao gì — `HandoffBrief`, prompt PB-07

## Kết quả chạy 7 kịch bản mẫu BTC (2026-11-07)

Chạy bằng `eval/runners/run_samples.py` (prototype runner C.4): harness thật, DeepSeek, hai server MCP stdio, RAG bật, mỗi kịch bản một schema Postgres sạch; chấm bằng `BTC-Data-Vong1-TEAMS/eval/reference_eval.py`. Trace và report: `eval/runs/2026-11-07-public-sample/`. 39 lượt mỗi cấu hình.

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng đề | Đạt? |
|---|---|---|---|---|
| Repeat-Question Rate ★ | 50,0 % | **0,0 %** | giảm ≥ 40 % | ✅ (−100 %) |
| Context Carryover Rate | 4,8 % | **81,0 %** | — | — |
| Task Success Rate | 42,9 % | **85,7 %** (6/7) | ≥ 70 % | ✅ |
| TSR riêng ca khó (3 ca) | 100 % | 100 % | — | ✅ |
| Hallucination Rate giá & KM | 16,7 % | **8,3 %** (1/12) | ≤ 5 % | ❌ |
| HR mọi claim | 16,7 % | 18,5 % (5/27) | — | 4/5 ca là claim sai kiểu, đã sửa extractor |
| Vi phạm guardrail | 0 | 0 | 0 | ✅ |
| Calls-to-Close | 1,67 | 1,83 | — | — |
| Latency total p50 / p95 | 2,4 / 6,0 s | 2,7 / 4,5 s | ≤ 8 s | ✅ |
| TTFT p95 | = total | 4,5 s | ≤ 3 s | ❌ (chưa stream) |
| Call Brief p95 | — | 54 ms | ≤ 5 s | ✅ |

Lưu ý: 7 kịch bản, 39 lượt — BTC cần ≥ 100 lượt mới tính p95; con số latency chỉ để biết hướng.

**Đang handle được** (bằng chứng trong trace):
- Nhận diện + Call Brief + mở đầu tiếp nối ở cả 6 cuộc gọi lại; không hỏi lại slot nào (RQR 0).
- Kênh chéo: Fanpage → hotline (`SAMPLE-04`) giữ giá 1.521.000 và KM RUN-10; hotline → Zalo (`SAMPLE-06`) nhận bản ASR lỗi / teencode vẫn chốt đúng SKU-XM-4P, COD.
- KM hết hạn (`SAMPLE-05`): brief cảnh báo, agent nói rõ "giảm 500k tháng 9 đã hết hạn", báo giá hiện tại, chốt 4.890.000.
- Chính sách cũ (`SAMPLE-07`, RAG): nói "7 ngày", không nhắc 14 ngày / 20k.
- Đổi size (`SAMPLE-03`): tra đơn, `order.update exchange_size` sang size 40, nói miễn phí lần đầu — đúng nghiệp vụ, chỉ lệch `order_id` do kịch bản ghi cứng.
- Giá luôn từ tool; 0 lần guard phải sinh lại; 0 fallback; SĐT / địa chỉ không lọt vào prompt (guardrail PII 0).
- Trích xuất theo lượt chạy 39/39 bằng LLM (`source=llm`), `facts_used` đúng ở 5/6 cuộc gọi lại.

**Chưa handle được / còn lệch:**
1. ~~HR giá & KM 8,3 %~~ **đã sửa 2026-11-08** theo nghĩa thường: `promo_active` chỉ khi có KM **giảm tiền**; quà tặng (type gift) ghi riêng `promo_<CODE>_active`; nói "không có khuyến mãi / giảm thêm" khi không có KM giảm tiền → `promo_active=false`. Chấm lại trace cũ với luật mới: HR giá & KM **0 %** (0/9), HR mọi claim 6,2 % (1/16: `policy_version` "current" — claim kiểu sai, đã sửa ở mục 7). Ghi nhận cho báo cáo: SAMPLE-01 call_2 truth `promo_active: true` khi chỉ có quà — mâu thuẫn với SAMPLE-02; với luật này agent nói "tặng kèm" không phát sinh claim `promo_active` nên không bị trừ ở cả hai.
2. TTFT p95 4,5 s: chưa stream câu trả lời cuối; lượt có tool mất 3–4 s vì 2 lần gọi LLM. → stream (`astream`) + giảm gọi LLM.
3. ~~Câu trả lời dài, có markdown~~ **đã sửa 2026-11-08** (prompt văn nói): chạy lại SAMPLE-01/02 → 0/13 lượt markdown, trung bình 232 ký tự (trước 300). Còn hơi dài ở lượt báo giá (3–4 câu), chấp nhận được.
4. ~~Chọn mẫu không ổn định ở `SAMPLE-01`~~ **đã sửa 2026-11-08**: luật "nhà có trẻ nhỏ → ưu tiên mẫu có khóa trẻ em, vượt ngân sách dưới 10 % vẫn giới thiệu và nói rõ chênh" → chạy lại chọn AirPure Y, nói "hơn ngân sách 200 nghìn", chốt đúng SKU-AP-Y 5.200.000. Chưa đổi temperature.
5. CCR thiếu: `competitor_price_vnd`, `objection` (`SAMPLE-02`) chưa được ghi thành fact / `facts_used`; `variant_sku` (`SAMPLE-03`) agent dùng trong tool nhưng extractor không ghi.
6. ~~`budget_vnd` bị ghi đè bằng giá sản phẩm~~ **đã sửa 2026-11-08**: `budget_vnd` chỉ ghi khi câu khách có số tiền; chạy lại ghi đúng 5.000.000, không còn `supersede` bằng giá.
7. Claim sai kiểu (`delivery_days` = ngày, `policy_version` = "current"): **đã sửa** extractor ép kiểu theo truth BTC, chưa chạy lại để đo.
8. Baseline vẫn được bind `memory__search` (gọi 1 lần ở `SAMPLE-06`): **đã sửa**.
9. `SAMPLE-03` fail TSR vì `order_id` kịch bản ghi cứng `OD682761` ≠ mock `OD600001` — BTC đã xác nhận là lỗi script (Q&A câu 10) và sửa `reference_eval.py`: chấp nhận mã do `order.create` trả ở cuộc trước, đọc từ `tool_calls[].result.order_id` (trace của mình đã có). File sửa trên Drive đang khóa đăng nhập, **chưa lấy được** — khi có thì chép vào `BTC-Data-Vong1-TEAMS/eval/` và chấm lại: TSR dự kiến 7/7.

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
