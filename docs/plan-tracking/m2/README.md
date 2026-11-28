# M2: kế hoạch và tình trạng theo đề

Nguồn: cột "M2 Nâng cao" trong đề (`SUDO CODE 2026 - Đề Bài`) đối chiếu với repo ngày 2026-11-22, rà lại 2026-11-25. Điểm cộng để riêng ở [../bonus/README.md](../bonus/README.md). Đề ghi M2 là **khuyến khích, làm khi M1 đã chạy ổn định**. Cột "Hiện trạng" là những gì thấy được trong repo / báo cáo; mục ghi *chưa kiểm* nghĩa là chưa mở code hay số liệu để xác nhận. Cấu trúc giống `../m1/`: khi một mục có việc đáng kể thì tách thành `cN-*.md`.

## Còn lại để chọn (cập nhật 2026-11-28)

M2 làm khi M1 đã chắc ([checklist M1](../m1/README.md)). Cột "Chạy cùng lúc đo được" là chạy song song với lượt đo `private_v2` mà không làm lệch số độ trễ.

| Việc | Hiện trạng | Còn thiếu | Cần gì | Chạy cùng lúc đo được | Ai |
|---|---|---|---|---|---|
| Chấm LLM-judge bằng người (đề: ≥ 20 mẫu) | Người chấm 30/30 (28/11); đồng thuận 50%, kappa 0,0 với lượt judge không có tài liệu shop | Chạy lại judge có tài liệu shop rồi tính lại | Judge mặc định dùng DeepSeek, ghi nhận 25/11 là hết tiền | Chạy judge: chưa | Người, rồi Claude |
| Nhãn người cho observer (việc đội tự thêm, không thấy đề đòi) | 0/40 | Chấm; 40 mẫu so `gpt-4.1-mini` với DeepSeek, chưa có `gpt-4o-mini` | Giấu khóa `observers` khi chấm | Chấm: được | Người |
| Simulator 3 seed | Đã chạy 15/11: 5 kịch bản × 3 seed, TSR 100/100/100 | Chạy lại trên code hiện tại | Tốn API, cần đồng ý | Không | Claude |
| TTFA p95 ≤ 2,5 s | đo 28/11: TTFA p95 3,63 s, **chưa đạt**; 68/108 lượt (63%) trong 2,5 s; 2 cuộc cùng lúc không lỗi ([báo cáo](../../eval/bao-cao-danh-gia.md)) | Giảm thời gian tới câu đầu tiên; đo lại | Chạy `scripts/run_voice.sh` + `run_voice.py` | Không | Chưa ai |
| ≥ 2 phiên đồng thời | Xong 28/11: 2 cuộc cùng lúc, không lỗi | — | — | — | — |
| Diarization | Có đáp án `segments.json`, chưa có model | Chọn model, viết code, đo | Model mới | Viết code: được. Chạy model: không | Chưa ai |
| Streaming ASR | Đang nhận dạng cả câu sau khi khách dừng | Làm mới | Tốn công | Viết code: được | Chưa ai |
| Thử mic thật, ngắt lời | Code ngắt lời xong, thử với ASR / TTS giả | Gọi thử ở `/call` | Người gọi | Không | Người |
| C.5 có bài học làm agent tốt hơn, đo ≥ 3 lần mỗi vòng | Chưa bài nào chứng minh có ích | Duyệt bài học, đo lặp | Tốn API | Duyệt: được. Đo: không | Người + Claude |
| ≥ 100 SKU | 40 sản phẩm / 130 SKU tính biến thể | Không làm (chốt 25/11) | — | — | — |
| A2A | Chủ ý không làm | Ghi lý do khi bảo vệ | — | — | — |

## Việc chuyển từ M1 sang

- Chạy lượt đo chính thức trên `private_v2` (40 kịch bản; đã chạy ở các vòng sửa 15–16/11 nên ghi rõ là tập đã dùng, không phải số độc lập), rồi mới tính M2 là "trên nền M1 đã chốt". Không sinh `report_v1`: BTC chấm trên bộ test ẩn của BTC (`BTC-tra-loi-thac-mac-11-2026.docx`), tập báo cáo riêng chỉ là quy tắc nội bộ của đội.
- **Cập nhật 25/11:** `private_v2` `--parallel 1` ra Total p95 4,64 s, đạt. Bối cảnh cũ: lượt public `1b4` ra 8,12 s, sát ngưỡng 8 s (lệch 1,5%). Lượt chạy `--parallel 6` nên latency bị đẩy lên; chạy `--parallel 1` hoặc `2` nhiều khả năng xuống dưới ngưỡng (nhận định của người phụ trách, **chưa đo**). Quyết định: chưa chạy lại lúc này, ghi số 8,12 s kèm điều kiện `--parallel 6` trong báo cáo. Bỏ các kịch bản fail thì p95 còn 7,8 s. 60/1143 lượt vượt 8 s, 41/60 có ≥ 3 lần gọi tool (lặp `catalog__search` / thử lại mã SKU); giảm số lần gọi tool là việc latency cho M2.

## Bảng theo mục C của đề

| Mục | Yêu cầu M2 của đề | Hiện trạng | Việc còn lại | Ưu tiên |
|---|---|---|---|---|
| C.1 Dữ liệu | ≥ 250 cuộc; audio ≥ 100 cuộc / 3 giờ; ≥ 20% audio nhiễu; ≥ 60 khách đa phiên (có khách ≥ 3 phiên); ≥ 30 khách đa kênh; 3 ngành, 3 miền; ≥ 100 SKU | Đếm ngày 24/11 (bảng ở nhóm 8): 308 cuộc; 202 cuộc audio / 3,04 giờ, giọng khách Bắc 59, Trung 77, Nam 66; 65 khách đa phiên (50 khách ≥ 3 phiên); 36 khách đa kênh; audio nhiễu 45/202 cuộc (22,3%); 40 sản phẩm / 130 SKU tính cả biến thể | Không còn (catalog giữ nguyên, không sinh thêm SKU) | Xong |
| C.1 Voice / ASR | WER/CER ≥ 20 file, chuẩn hóa số; diarization; từ điển sửa tên sản phẩm; audio nhiễu; streaming | ASR mặc định **Whisper large-v3-turbo** + prompt theo domain (PR 54). Audio nhiễu xong (25/11). Team ASR đang chỉnh | **ASR đang chỉnh, chưa chạy eval** (chốt 25/11). Sau đó: đo lại Turbo, WER SĐT, diarization, streaming | Đợi ASR |
| C.1 Memory | Hết hạn theo thời gian, truy vết nguồn mỗi mẩu ký ức, chống đầu độc khi khách khai sai | Xong: TTL quá hạn → xác nhận lại; nguồn từng thông tin; giá chỉ ghi từ tool; chặn lên đơn về địa chỉ cũ chưa xác nhận (25/11); ca J065, J035, J167, J168 ([báo cáo](../../eval/reports/2026-11-24/c1-memory.md)) | J035 dao động (có lần không lên đơn) | Thấp |
| C.2 Harness | Session Continuity nâng cao: phát hiện KM hết hạn / hàng hết rồi xử lý khéo; barge-in; nén ngữ cảnh; voice gần real-time (Call Brief ≤ 3 s, TTFA p95 ≤ 2,5 s, ≥ 2 phiên đồng thời) | Xong code 25/11: ngắt lời, nén ngữ cảnh, runner TTFA và 2 phiên. Call Brief p95 0,85–1,3 s | Mic thật; TTFA p95 chưa đạt (3,63 s, 28/11); tách kết quả nhóm KM hết hạn | Trung bình |
| C.3 MCP | Thêm `mcp-order`, `mcp-knowledge`, phân quyền theo tool | Xong (4 server từ 2026-11-18); LLM chỉ thấy tool đọc của memory, tool ghi có log; docs đã khớp | Không còn | Xong |
| C.3 A2A | Policy & Compliance Agent, QA/Evaluator Agent | Chủ ý không làm; `guard` + Jev đảm nhận vai policy | Chỉ ghi lý do khi bảo vệ | Bỏ |
| C.4 Đánh giá | ≥ 40 kịch bản + customer simulator có mức kiên nhẫn giảm dần; thêm Calls-to-Close, Tool-Call Accuracy, Recall@k RAG, p50/p95, chi phí; LLM-judge có rubric, người chấm ≥ 20 mẫu | Calls-to-Close 2,18; Tool-Call Accuracy 92,5%; Recall@5 **94,9%**; chi phí 0,0136 USD / cuộc (25/11); kiên nhẫn giảm dần chạy thật | Người chấm phiếu judge; simulator 3 seed trên code hiện tại | Cao |
| C.5 Cải tiến | Ít nhất 2 cơ chế (thêm Reflection hoặc A/B test); ≥ 3 vòng + phân tích cải tiến gây hại; chống học nhầm "hứa đại", quay lui khi chỉ số tụt | 2 cơ chế: Knowledge Gap Loop, Reflection (25/11) với bước kiểm, người duyệt, cổng quay lui; 3 vòng trên `public` + vòng 0 / 1 trên `private_v2` (26/11: 3 bài học làm TSR 85 → 80, cổng quay lui) ([báo cáo](../../eval/reports/2026-11-25/c5-reflection.md)) | Người duyệt bài học; chưa có bài học nào giúp agent tốt hơn; đo ≥ 3 lần mỗi vòng để qua dao động | Cao |
| C.6 Sản phẩm | Copilot gợi ý câu trả lời cho nhân viên; cảnh báo khi agent sắp cam kết sai; dashboard chỉ số C.4 | Copilot + cảnh báo trước khi gửi xong 25/11 ([c6-copilot.md](c6-copilot.md)); dashboard có các số C.4 trừ judge κ | Judge κ lên dashboard (chờ người chấm phiếu) | Thấp |

## Checklist

Đánh dấu `[x]` khi xong và có bằng chứng (lệnh / báo cáo / file). Thứ tự nhóm = thứ tự đề xuất làm.

### 1. C.1 Memory: hết hạn, provenance, khách khai sai
- [x] TTL theo key + `superseded_by` + whitelist key (`core/memory/config.py`, `profile/store.py`)
- [x] Thông tin quá TTL hiện trong brief kèm giá trị cũ, agent xác nhận một lần thay vì hỏi mở (`core/agent/prompts.py`, `core/memory/brief.py`)
- [x] KM / giá cũ tra lại theo ngày hôm nay khi nạp brief, cảnh báo khi KM hết hoặc giá lệch (`brief.py::_products`)
- [x] Ý định mua nguội: cuộc gần nhất > 180 ngày thì cảnh báo cả mẫu đang cân nhắc có thể đã cũ
- [x] Provenance: `profile_facts.source` (`turn` / `llm` / `seed`) + `source_turn`; khách nói lại cùng giá trị thì TTL tính lại
- [x] Chống đầu độc giá: giá / đơn chỉ ghi từ kết quả tool; ca J167 (khách khai giá cũ thấp hơn), memory không có giá khách nêu
- [x] Chung SĐT: J035 có `memory_expectation` (ghi vào C035, không ghi C034)
- [x] J065 (TTL địa chỉ 8 tháng): sửa mâu thuẫn nhãn, thêm `memory_expectation` + `address_ttl_check`
- [x] Xóa dữ liệu (QT-06): J095, J058
- [x] Lỗi thấy khi chạy: "Ba Đình" → "3 Đình" (chuẩn hóa số), `decision_maker` rác, HR giá không đo được khi agent đọc giá bằng chữ
- [x] Ca TTL mà khách **không** tự nói địa chỉ: J168 (`eval/testsets/add_2026-11-25/`). Lộ lỗi lên đơn về địa chỉ cũ mà không hỏi (2/2); đã chặn ở `order__create` (`address_unconfirmed`), chạy lại 4/4 lần hỏi trước khi tạo (25/11)
- [ ] J035: agent hỏi lại "em lên đơn luôn nhé?" sau khi khách đã nói chốt, có lần không lên đơn nên không xác định được C035 (lượt 2026-11-24 v2)

### 2. Đóng M1 chính thức (dùng `private_v2`)
- [ ] Nạp tiền DeepSeek (25/11 vẫn hết) để đo lại với observer khác họ agent và chạy judge
- [x] Một lượt đo hai cấu hình, `--parallel 1`: Total p95 4,64 s; tập đã dùng, observer OpenAI ([báo cáo 25/11](../../eval/reports/2026-11-25/private-v2-official.md))
- [~] Báo cáo đánh giá tổng để nộp: [bao-cao-danh-gia.md](../../eval/bao-cao-danh-gia.md) có bảng chỉ số, baseline, trước / sau, 16 ca sai; có số lượt đo cuối 28/11; judge κ 0,0 với lượt judge không có tài liệu shop
- [ ] Video demo 5–8 phút (có kịch bản 2 cuộc gọi mục C.6) + slide ≤ 15 *(để sau, chốt 25/11)*

### 3. C.4 số đo còn thiếu ([báo cáo 24/11](../../eval/reports/2026-11-24/c4-m2-metrics.md))
- [x] Recall@k RAG: @3 89,8%, @5 94,9% (25/11, `eval/reports/rag_answers_2026-11-25/`)
- [x] Tool-Call Accuracy: `eval/runners/tool_accuracy.py`, có trong `score.py` và dashboard; public 22/11: 91,0% vs baseline 85,2%
- [x] Calls-to-Close: `reference_eval.py` tính, `score.py` in (1,9 cuộc / đơn trên public 22/11)
- [~] Đồng thuận LLM-judge ↔ người: runner + phiếu 30 cặp xong (`eval/labels/judge_sample.json`, 28/11 chấm 0/30); còn **người chấm** và chạy lại judge (file `judge.jsonl` không còn)
- [x] Simulator kiên nhẫn giảm dần: 8 quy tắc spec BTC; baseline 24/11 có 6/11 cuộc bị trừ kiên nhẫn
- [~] Đưa số vào báo cáo `private_v2`: RQR, TCA 92,5%, Recall@5 94,9%, p95, chi phí có ([báo cáo 25/11](../../eval/reports/2026-11-25/private-v2-official.md)); thiếu judge κ
- [~] Lượt simulator theo spec BTC: 15/11 chạy 5 kịch bản × 3 seed cấu hình `full`, TSR 100/100/100 (`eval/runs/2026-11-15-m2/`), code và tập cũ; chưa chạy lại trên code hiện tại
- [~] Lỗi thấy khi đo: J06 câu chờ xưng "mình" đã sửa; agent tự hẹn lịch (J009, J038) không tái hiện, bản sửa thử làm tệ hơn nên đã gỡ ([báo cáo 25/11](../../eval/reports/2026-11-25/c4-m2.md)); J07 đọc lại đơn thiếu thời gian giao **chưa sửa**
- [x] Recall restricted 20% → 80%: ghi mã chunk nội bộ đã chặn ([báo cáo 25/11](../../eval/reports/2026-11-25/c4-m2.md))

### 4. C.5 Cải tiến
- [x] Vòng 0 / 1 trên `private_v2` (26/11, Jev bật, [báo cáo](../../eval/reports/2026-11-25/c5-reflection.md)): `lessons-set1` (3 bài, chưa người duyệt) làm TSR 85 → 80 (J047 không hẹn gọi lại, J062 không đọc tổng tiền), cổng quay lui
- [~] 3 vòng + phân tích cải tiến gây hại: làm trên 30 kịch bản `public` ([báo cáo](../../eval/reports/2026-11-25/c5-reflection.md)); cộng một vòng trên `private_v2`; chưa bài học nào chứng minh có ích
- [x] Cơ chế thứ hai: Reflection (25/11), tab "Bài học sau cuộc gọi"; 42 bài chờ người duyệt thật
- [x] Luật chặn học nhầm "hứa đại" + ngưỡng quay lui khi chỉ số tụt (`reflection.py: check_lesson, tainted, gate`)

### 5. C.2 Harness
- [~] TTFA p95 ≥ 100 lượt: đo 28/11: TTFA p95 3,63 s, **chưa đạt**; 68/108 lượt (63%) trong 2,5 s; 2 cuộc cùng lúc không lỗi (`eval/runs/2026-11-28-voice-ttfa-2calls-2streams/`)
- [x] Thử 2 phiên đồng thời (B.5): `run_voice --calls 2`, 28/11, 111 lượt không lỗi
- [~] Khách ngắt lời (barge-in): xong code và test với ASR / TTS giả (25/11), chưa thử mic thật ([voice real-time](../bonus/01-voice-realtime.md))
- [ ] Thử trang `/call` với mic thật (A.13, tài liệu ghi chưa chạy lần nào)
- [x] Nén ngữ cảnh: quá 16 lượt khách thì lượt cũ thành text, bỏ kết quả tool, và được nén về khoảng 3.000 ký tự (bỏ câu xã giao trước, giữ số và quyết định; không gọi model): `core/agent/nodes.py: compress` (25/11)
- [x] KM hết hạn / hết hàng: lượt `private_v2` J053, J055, J060, J137 đạt, J136 không đạt ([báo cáo 25/11](../../eval/reports/2026-11-25/private-v2-official.md))
- [~] Giảm số lần gọi tool / lượt: lượt 25/11 chỉ còn 2/446 lượt > 8 s (J140 gọi 11 tool); 22/11 là 60/1143 với `--parallel 6`

### 6. C.6 Sản phẩm
- [x] Copilot gợi ý câu trả lời cho nhân viên ([c6-copilot.md](c6-copilot.md), 25/11)
- [x] Luật cảnh báo cam kết sai, bản 2 (25/11): bộ mù bắt 25 → 59/107 câu sai, báo nhầm 12 → 6/75
- [x] Copilot UI: sửa câu theo cảnh báo, đổi giọng, sửa tham số trên thẻ, thống kê theo nhân viên (R3–R6, 25/11)
- [x] R2: đơn đi đúng địa chỉ khách chốt sau cùng (25/11, chưa đo lại TSR / CCR)
- [ ] Copilot còn lại: R1, R7–R9 và T1–T6, L1–L9 trong [c6-copilot.md](c6-copilot.md), để xem xét
- [x] Cảnh báo trước khi gửi, kèm luật chính sách chuyển từ [cảnh báo cam kết sai](../bonus/06-canh-bao-cam-ket.md)
- [~] Số C.4 lên dashboard: có Calls-to-Close, Recall@k, chi phí, Tool-Call Accuracy (24/11); chưa có judge κ

### 7. C.3 MCP
- [x] 4 server (catalog, order, memory, knowledge), phân quyền đọc / ghi
- [x] Sửa dòng C.3 trong bảng [../m1/README.md](../m1/README.md) ("M2 thêm `mcp-order`, `mcp-knowledge`") thành đã xong 18/11

### 8. C.1 Dữ liệu / Voice (tốn công, để cuối)

| Chỉ tiêu M2 | Đếm ngày 24/11 | Kết luận |
|---|---|---|
| ≥ 250 cuộc | 308 | Đạt |
| ≥ 100 cuộc audio / ≥ 3 giờ | 202 cuộc / 3,04 giờ | Đạt, sát ngưỡng giờ |
| ≥ 60 khách đa phiên, có khách ≥ 3 phiên | 65 khách, 50 khách ≥ 3 phiên | Đạt |
| ≥ 30 khách đa kênh | 36 | Đạt |
| 3 ngành | gia dụng, thời trang, mẹ & bé (theo catalog) | Đạt |
| 3 miền | giọng khách Bắc 59, Trung 77, Nam 66 cuộc | Đạt |
| ≥ 20% audio nhiễu | 45/202 (22,3%), `data/asr_team/noise.jsonl` | Đạt |
| ≥ 100 SKU | 40 sản phẩm, 130 SKU bán được tính cả biến thể | **Giữ nguyên, không sinh thêm** (chốt 25/11) |

Nguồn: `data/dev/*.jsonl`, `data/asr_team/manifest.jsonl`, `BTC-Data-Vong1-TEAMS/catalog/products.json` (script rời, chưa thành lệnh trong repo).

- [x] Đếm số cuộc audio và tổng giờ; giọng miền Trung
- [x] Audio nhiễu ≥ 20% (25/11): `simulator/audio/noise.py` tạo từ file sạch, không dùng ghi âm thật. Đường phố 24 cuộc (SNR 5 / 10 / 15 dB), sóng yếu 21 cuộc (băng điện thoại, mất gói). Nhiễu tổng hợp, chưa nghe thử bằng tai. Dựng lại: `PYTHONPATH=. python -m simulator.audio.noise`
- [x] Trích xuất M2 (25/11, `core/memory/consolidate.py`): phản đối kèm cách xử lý, cam kết đã hứa (phải trích đúng lời agent), cảm xúc; lưu thành sự kiện cuộc gọi, hiện ở Dòng thời gian, không đưa vào prompt
- [ ] Diarization: có đáp án `segments.json`, chưa có model tách
- [ ] Streaming ASR: đang nhận dạng cả câu sau khi khách dừng nói (B.4)
- [x] Bộ D01–D04 chấm với Turbo mặc định theo đáp án gốc BTC (25/11, [asr-noise.md](../../eval/reports/2026-11-25/asr-noise.md)): WER cả cuộc 34,2% (D01 có câu bịa), cắt theo câu 9,3%; entity 34,5 / 31,0%, trần 37,9%. Audio TTS khớp BTC 4/4, D02 nay có nhiễu theo `make_audio.py`
- [x] Đo ASR sạch / nhiễu 45 cặp (25/11, cùng báo cáo): theo câu WER 11,1 → 15,4%, riêng lời khách 19,1 → 24,1%, khách giọng Trung 38,2% (sạch). Chưa đo với người thật, chưa có VAD thật
- [x] Lệnh thư mục audio → `hypotheses.json` cho BTC (25/11, `eval/runners/asr_hypotheses.py`): cắt theo khoảng lặng, D01–D04 WER 9,9%
- [ ] Bộ rút entity không có 15 loại khóa BTC chấm ở D01–D04 (trần 37,9%) nên entity chưa đo được hết
- [ ] WER cho SĐT: cả bộ audio chỉ có 1 SĐT

**ASR mặc định (Whisper Turbo, PR 54).** Số máy đo ngày 22/11 (`reports/asr/comparison_results.json`, 43 file; `benchmark_config.json` không ghi prompt nào): WER chuẩn hóa Turbo 13,35% và PhoWhisper-small 8,71%; entity 91,49% và 94,15%; tên thương hiệu tiếng Anh 100% và 71,4%; Turbo nhanh hơn 1,67 lần. Ở file dưới 60 giây (gần với câu nói khi gọi thật) Turbo tốt hơn về WER (5,23% so với 7,65%) nhưng thấp hơn về entity (85,2% so với 96,3%). Chưa chắc đây là cấu hình đang chạy (mặc định có prompt theo domain), nên chưa kết luận được model nào hơn.

- [x] Đo lại Turbo **đúng cấu hình mặc định** (25/11): 45 cặp VieNeu + D01–D04. 43 file ZeroTTS cũ không chấm được với audio hiện tại (độ dài lệch 42/43)
- [ ] Sửa bộ đếm ảo giác: `comparison_results.json` ghi 0%, nhưng transcript Turbo của S002 và S003 có câu quảng cáo YouTube do model tự chèn (cắt cụt nội dung ở S002). Đang tính thiếu
- [ ] `docs/architecture/voice/asr-benchmark.md` mục 1c còn số cũ ngày 21/11 (WER 21,24%) và câu "duy trì PhoWhisper-small" (đã thêm lưu ý ở đầu mục); `reports/asr/ASR_BENCHMARK_REPORT.md` có số lẫn nhau (bảng ghi 13,35% nhưng phần chữ ghi 2,44 lần). Sửa theo lượt đo mới
- [x] Docs ghi PhoWhisper là mặc định: đã sửa `voicestream/README.md`, `kien-truc.md`, `input-pipeline.md`, `REPO_GUIDE.md` (24/11)
- [ ] Còn lại: `input/diagrams.py` (vẽ lại SVG), `core/asr/README.md`, docstring `core/voice/asr.py`
- [~] Bộ audio bị gọi là "cuộc gọi hotline Telesale **thực tế**" trong khi là TTS của team: đã sửa `asr-benchmark.md`; còn `reports/asr/ASR_BENCHMARK_REPORT.md`. Dễ bị hiểu là dùng ghi âm khách thật
- [ ] `.env` máy dev còn `ASR_BACKEND=faster_whisper` (đã bỏ khỏi code): chạy `harness-api` không qua `run_voice.sh` thì ASR báo lỗi cấu hình. Xóa bốn dòng `ASR_*` cũ hoặc đổi sang `whisper_turbo` (`.env` không vào git, mỗi máy tự sửa)

### 9. Tài liệu nộp BTC
- [x] README: cài đặt, chạy, chạy theo BTC
- [x] Cập nhật `docs/data-simulator/dataset-report.md` (28/11: 360 phiên, các bảng đếm 24/11 ghi 308 là trước khi tính S313–S365; còn 17 journey chưa qua gate cứng)
- [x] Gom "khởi tạo dữ liệu" vào `scripts/init_data.sh` + README mục 2 (28/11; chưa thử trên máy sạch)
- [~] Dataset: `docs/data-simulator/dataset-report.md` có phân bố, hạn chế, PII; cần một trang gom cách sinh dữ liệu
- [x] Vòng lặp harness (`pipeline/harness-graph.md`, `pipeline.md`, `guardrail.md`), danh sách tool (`mcp/README.md`)
- [x] Thiết kế bộ nhớ: [`docs/architecture/memory/README.md`](../../architecture/memory/README.md), 9 chương (chưa có hình)
- [x] Kiến trúc tổng thể + bảng quyết định thiết kế: [`docs/architecture/overview/README.md`](../../architecture/overview/README.md)
- [ ] Rút gọn sơ đồ cũ quá chi tiết (`pipeline/`, `mcp/`, `identity/`) theo kiểu mới: ít khối, nhãn ngắn

## Quy ước

Như `../m1/README.md`: không sửa `BTC-Data-Vong1-TEAMS/`, tên field theo BTC, mỗi việc có tiêu chí "xong" kiểm bằng lệnh, số liệu ghi kèm ngày và lệnh chạy trong `docs/eval/`.
