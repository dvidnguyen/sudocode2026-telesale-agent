# M2: kế hoạch và tình trạng theo đề

Nguồn: cột "M2 Nâng cao" trong đề (`SUDO CODE 2026 - Đề Bài`) đối chiếu với repo ngày 2026-11-22, cập nhật 2026-11-24. Đề ghi M2 là **khuyến khích, làm khi M1 đã chạy ổn định**. Cột "Hiện trạng" là những gì thấy được trong repo / báo cáo; mục ghi *chưa kiểm* nghĩa là chưa mở code hay số liệu để xác nhận. Cấu trúc giống `../m1/`: khi một mục có việc đáng kể thì tách thành `cN-*.md`.

## Việc chuyển từ M1 sang

- Chạy lượt đo chính thức trên `private_v2` (40 kịch bản; đã chạy ở các vòng sửa 15–16/11 nên ghi rõ là tập đã dùng, không phải số độc lập), rồi mới tính M2 là "trên nền M1 đã chốt". Không sinh `report_v1`: BTC chấm trên bộ test ẩn của BTC (`BTC-tra-loi-thac-mac-11-2026.docx`), tập báo cáo riêng chỉ là quy tắc nội bộ của đội.
- Total p95 (M1): lượt public `1b4` ra 8,12 s, sát ngưỡng 8 s (lệch 1,5%). Lượt chạy `--parallel 6` nên latency bị đẩy lên; chạy `--parallel 1` hoặc `2` nhiều khả năng xuống dưới ngưỡng (nhận định của người phụ trách, **chưa đo**). Quyết định: chưa chạy lại lúc này, ghi số 8,12 s kèm điều kiện `--parallel 6` trong báo cáo. Bỏ các kịch bản fail thì p95 còn 7,8 s. 60/1143 lượt vượt 8 s, 41/60 có ≥ 3 lần gọi tool (lặp `catalog__search` / thử lại mã SKU); giảm số lần gọi tool là việc latency cho M2.

## Bảng theo mục C của đề

| Mục | Yêu cầu M2 của đề | Hiện trạng | Việc còn lại | Ưu tiên |
|---|---|---|---|---|
| C.1 Dữ liệu | ≥ 250 cuộc; audio ≥ 100 cuộc / 3 giờ; ≥ 20% audio nhiễu; ≥ 60 khách đa phiên (có khách ≥ 3 phiên); ≥ 30 khách đa kênh; 3 ngành, 3 miền; ≥ 100 SKU | 308 phiên / 131 journey (memory M2); `data/asr_team/manifest.jsonl` 202 dòng; catalog BTC 40 SKU | Đếm số cuộc audio thật và tổng giờ; giọng miền Trung; audio nhiễu; catalog 100 SKU (chưa kiểm) | Trung bình |
| C.1 Voice / ASR | WER/CER ≥ 20 file, chuẩn hóa số; diarization; từ điển sửa tên sản phẩm; audio nhiễu; streaming | PhoWhisper-small, `core/speech` (ITN, lexicon), `core/voice/` | Diarization, audio nhiễu, WER SĐT (bộ audio cũ chỉ có 1 SĐT); chấm bộ D01–D04 của BTC | Thấp |
| C.1 Memory | Hết hạn theo thời gian, truy vết nguồn mỗi mẩu ký ức, chống đầu độc khi khách khai sai | Xong phần chính 2026-11-24: TTL quá hạn → xác nhận lại; `profile_facts.source` / `source_turn`; giá chỉ ghi từ tool; ca J065, J035, J167 ([báo cáo](../../eval/reports/2026-11-24/c1-memory.md)) | Ca TTL mà khách không tự nói địa chỉ (nhánh "xác nhận địa chỉ cũ" chưa chạy tới) | Cao → còn thấp |
| C.2 Harness | Session Continuity nâng cao: phát hiện KM hết hạn / hàng hết rồi xử lý khéo; voice gần real-time (Call Brief ≤ 3 s, TTFA p95 ≤ 2,5 s, ≥ 2 phiên đồng thời) | Call Brief p95 0,85–1,3 s trong lượt đo; `voicestream` có tài liệu | Đo TTFA và 2 phiên đồng thời; ca KM hết hạn | Trung bình |
| C.3 MCP | Thêm `mcp-order`, `mcp-knowledge`, phân quyền theo tool | Xong (4 server từ 2026-11-18); LLM chỉ thấy tool đọc của memory, tool ghi có log | Cập nhật `m1/c3-mcp.md` cho khớp (đang nói "M2 thêm") | Thấp |
| C.3 A2A | Policy & Compliance Agent, QA/Evaluator Agent | Chủ ý không làm; `guard` + Jev đảm nhận vai policy | Chỉ ghi lý do khi bảo vệ | Bỏ |
| C.4 Đánh giá | ≥ 40 kịch bản + customer simulator có mức kiên nhẫn giảm dần; thêm Calls-to-Close, Tool-Call Accuracy, Recall@k RAG, p50/p95, chi phí; LLM-judge có rubric, người chấm ≥ 20 mẫu | Có simulator, test v2, chi phí (≈ 0,012–0,013 USD/cuộc), p50/p95; Jev đã hiệu chuẩn (nhận diện 44 ca, approve 20 ca) | Số Recall@k, Tool-Call Accuracy, Calls-to-Close (chưa thấy trong báo cáo); đồng thuận judge ↔ người ≥ 20 mẫu; kiên nhẫn giảm dần (chưa kiểm) | Cao |
| C.5 Cải tiến | Reflection hoặc A/B test; ≥ 3 vòng + phân tích cải tiến gây hại; chống học nhầm "hứa đại", quay lui khi chỉ số tụt | Knowledge Gap Loop trên giả lập (M1); vòng 0/1 chính thức chạy trên `private_v2` | Chạy vòng 0/1 chính thức rồi thêm vòng 2; chọn một cơ chế (Reflection hoặc A/B) ; luật chặn học "hứa đại"; ngưỡng quay lui | Cao |
| C.6 Sản phẩm | Copilot gợi ý câu trả lời cho nhân viên; cảnh báo khi agent sắp cam kết sai; dashboard chỉ số C.4 | UI có `dashboard`, `trace`, `knowledge-gaps`, `customers`, `callbacks`, `models` | Copilot và cảnh báo cam kết sai (chưa thấy); đưa số C.4 lên dashboard (chưa kiểm) | Trung bình |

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
- [ ] Ca TTL mà khách **không** tự nói địa chỉ, để kiểm nhánh "agent nói lại địa chỉ cũ và xác nhận"
- [ ] J035: agent hỏi lại "em lên đơn luôn nhé?" sau khi khách đã nói chốt, có lần không lên đơn nên không xác định được C035 (lượt 2026-11-24 v2)

### 2. Đóng M1 chính thức (dùng `private_v2`)
- [ ] Nạp tiền DeepSeek (observer + judge chạy DeepSeek; 2026-11-24 báo 402 Insufficient Balance)
- [ ] Một lượt đo hai cấu hình, `--parallel 1` để latency sạch; ghi Total p95; ghi chú tập đã dùng 15–16/11
- [ ] Báo cáo đánh giá tổng để nộp: bảng chỉ số, so baseline, trước / sau cải tiến, ≥ 10 ca sai
- [ ] Video demo 5–8 phút (có kịch bản 2 cuộc gọi mục C.6) + slide ≤ 15

### 3. C.4 số đo còn thiếu ([báo cáo 24/11](../../eval/reports/2026-11-24/c4-m2-metrics.md))
- [x] Recall@k RAG: @3 86,4%, @5 88,1% trên code hiện tại (`eval/reports/rag_answers_2026-11-24/`)
- [x] Tool-Call Accuracy: `eval/runners/tool_accuracy.py`, có trong `score.py` và dashboard; public 22/11: 91,0% vs baseline 85,2%
- [x] Calls-to-Close: `reference_eval.py` tính, `score.py` in (1,9 cuộc / đơn trên public 22/11)
- [~] Đồng thuận LLM-judge ↔ người: runner + phiếu 30 cặp xong (`eval/labels/judge_sample.json`); còn **người chấm phiếu** và chạy lại judge có tài liệu shop
- [x] Simulator kiên nhẫn giảm dần: 8 quy tắc spec BTC; baseline 24/11 có 6/11 cuộc bị trừ kiên nhẫn
- [ ] Đưa 5 số trên vào báo cáo chính thức `private_v2` (RQR… + TCA + Recall@k + judge κ)
- [ ] Lỗi thấy khi đo: agent tự hẹn `schedule.callback` khi khách chỉ nói "để xem thêm" (J009, J038); đọc lại đơn thiếu thời gian giao (J07); câu chờ xưng "mình" (J06)
- [ ] Recall restricted 20%: ghi chunk nội bộ đã chặn vào `retrieved_chunk_ids` (BTC tính vào recall)

### 4. C.5 Cải tiến
- [ ] Vòng 0 / 1 chính thức trên `private_v2`
- [ ] Vòng 2–3, phân tích cải tiến gây hại
- [ ] Chọn một cơ chế: Reflection hoặc A/B
- [ ] Luật chặn học nhầm "hứa đại" + ngưỡng quay lui khi chỉ số tụt

### 5. C.2 Harness
- [ ] Runner đo TTFA p95 ≥ 100 lượt (`kien-truc.md` B.9; mỗi lượt đã có `ttfa_ms` nhưng chưa có số p95)
- [ ] Thử 2 phiên đồng thời (B.5, chưa thử)
- [ ] Giảm số lần gọi tool / lượt (60/1143 lượt > 8 s, 41 lượt ≥ 3 tool call)

### 6. C.6 Sản phẩm
- [ ] Copilot gợi ý câu trả lời cho nhân viên
- [ ] Cảnh báo khi agent sắp cam kết sai
- [~] Số C.4 lên dashboard: có Calls-to-Close, Recall@k, chi phí, Tool-Call Accuracy (24/11); chưa có judge κ

### 7. C.3 MCP
- [x] 4 server (catalog, order, memory, knowledge), phân quyền đọc / ghi
- [ ] Cập nhật `../m1/c3-mcp.md` cho khớp

### 8. C.1 Dữ liệu / Voice (tốn công, để cuối)
- [ ] Đếm số cuộc audio thật + tổng giờ; audio nhiễu ≥ 20%; giọng miền Trung
- [ ] Catalog 100 SKU (kiểm lại)
- [ ] Diarization; WER SĐT; chấm bộ D01–D04 của BTC

### 9. Tài liệu nộp BTC
- [x] README: cài đặt, chạy, chạy theo BTC
- [ ] Gom "khởi tạo dữ liệu" vào README (docker, schema, index Qdrant, tải audio)
- [~] Dataset: `docs/data-simulator/dataset-report.md` có phân bố, hạn chế, PII; cần một trang gom cách sinh dữ liệu
- [x] Vòng lặp harness (`pipeline/harness-graph.md`, `pipeline.md`, `guardrail.md`), danh sách tool (`mcp/README.md`)
- [x] Thiết kế bộ nhớ: [`docs/architecture/memory/README.md`](../../architecture/memory/README.md), 9 chương (chưa có hình)
- [x] Kiến trúc tổng thể + bảng quyết định thiết kế: [`docs/architecture/overview/README.md`](../../architecture/overview/README.md)
- [ ] Rút gọn sơ đồ cũ quá chi tiết (`pipeline/`, `mcp/`, `identity/`) theo kiểu mới: ít khối, nhãn ngắn

## Quy ước

Như `../m1/README.md`: không sửa `BTC-Data-Vong1-TEAMS/`, tên field theo BTC, mỗi việc có tiêu chí "xong" kiểm bằng lệnh, số liệu ghi kèm ngày và lệnh chạy trong `docs/eval/`.
