# M2: kế hoạch và tình trạng theo đề

Nguồn: cột "M2 Nâng cao" trong đề (`SUDO CODE 2026 - Đề Bài`) đối chiếu với repo ngày 2026-11-22. Đề ghi M2 là **khuyến khích, làm khi M1 đã chạy ổn định**. Cột "Hiện trạng" là những gì thấy được trong repo / báo cáo; mục ghi *chưa kiểm* nghĩa là chưa mở code hay số liệu để xác nhận. Cấu trúc giống `../m1/`: khi một mục có việc đáng kể thì tách thành `cN-*.md`.

## Việc chuyển từ M1 sang

- Chạy lượt đo chính thức trên `report_v1` (cần duyệt 40 journey nháp ở `data/report_v1/` trước), rồi mới tính M2 là "trên nền M1 đã chốt".
- Total p95 (M1): lượt public `1b4` ra 8,12 s, sát ngưỡng 8 s (lệch 1,5%). Lượt chạy `--parallel 6` nên latency bị đẩy lên; chạy `--parallel 1` hoặc `2` nhiều khả năng xuống dưới ngưỡng (nhận định của người phụ trách, **chưa đo**). Quyết định: chưa chạy lại lúc này, ghi số 8,12 s kèm điều kiện `--parallel 6` trong báo cáo. Bỏ các kịch bản fail thì p95 còn 7,8 s. 60/1143 lượt vượt 8 s, 41/60 có ≥ 3 lần gọi tool (lặp `catalog__search` / thử lại mã SKU); giảm số lần gọi tool là việc latency cho M2.

## Bảng theo mục C của đề

| Mục | Yêu cầu M2 của đề | Hiện trạng | Việc còn lại | Ưu tiên |
|---|---|---|---|---|
| C.1 Dữ liệu | ≥ 250 cuộc; audio ≥ 100 cuộc / 3 giờ; ≥ 20% audio nhiễu; ≥ 60 khách đa phiên (có khách ≥ 3 phiên); ≥ 30 khách đa kênh; 3 ngành, 3 miền; ≥ 100 SKU | 308 phiên / 131 journey (memory M2); `data/asr_team/manifest.jsonl` 202 dòng; catalog BTC 40 SKU | Đếm số cuộc audio thật và tổng giờ; giọng miền Trung; audio nhiễu; catalog 100 SKU (chưa kiểm) | Trung bình |
| C.1 Voice / ASR | WER/CER ≥ 20 file, chuẩn hóa số; diarization; từ điển sửa tên sản phẩm; audio nhiễu; streaming | PhoWhisper-small, `core/speech` (ITN, lexicon), `core/voice/` | Diarization, audio nhiễu, WER SĐT (bộ audio cũ chỉ có 1 SĐT); chấm bộ D01–D04 của BTC | Thấp |
| C.1 Memory | Hết hạn theo thời gian, truy vết nguồn mỗi mẩu ký ức, chống đầu độc khi khách khai sai | `superseded_by`, whitelist key, xóa dữ liệu khách (QT-06), TTL địa chỉ sau 8 tháng (đang là ca thiếu ở test) | Kiểm TTL khuyến mãi / ý định mua nguội; provenance theo cuộc gọi; ca khách khai sai | Cao |
| C.2 Harness | Session Continuity nâng cao: phát hiện KM hết hạn / hàng hết rồi xử lý khéo; voice gần real-time (Call Brief ≤ 3 s, TTFA p95 ≤ 2,5 s, ≥ 2 phiên đồng thời) | Call Brief p95 0,85–1,3 s trong lượt đo; `voicestream` có tài liệu | Đo TTFA và 2 phiên đồng thời; ca KM hết hạn | Trung bình |
| C.3 MCP | Thêm `mcp-order`, `mcp-knowledge`, phân quyền theo tool | Xong (4 server từ 2026-11-18); LLM chỉ thấy tool đọc của memory, tool ghi có log | Cập nhật `m1/c3-mcp.md` cho khớp (đang nói "M2 thêm") | Thấp |
| C.3 A2A | Policy & Compliance Agent, QA/Evaluator Agent | Chủ ý không làm; `guard` + Jev đảm nhận vai policy | Chỉ ghi lý do khi bảo vệ | Bỏ |
| C.4 Đánh giá | ≥ 40 kịch bản + customer simulator có mức kiên nhẫn giảm dần; thêm Calls-to-Close, Tool-Call Accuracy, Recall@k RAG, p50/p95, chi phí; LLM-judge có rubric, người chấm ≥ 20 mẫu | Có simulator, test v2, chi phí (≈ 0,012–0,013 USD/cuộc), p50/p95; Jev đã hiệu chuẩn (nhận diện 44 ca, approve 20 ca) | Số Recall@k, Tool-Call Accuracy, Calls-to-Close (chưa thấy trong báo cáo); đồng thuận judge ↔ người ≥ 20 mẫu; kiên nhẫn giảm dần (chưa kiểm) | Cao |
| C.5 Cải tiến | Reflection hoặc A/B test; ≥ 3 vòng + phân tích cải tiến gây hại; chống học nhầm "hứa đại", quay lui khi chỉ số tụt | Knowledge Gap Loop trên giả lập (M1); vòng 0/1 chính thức hoãn tới `report_v1` | Chạy vòng 0/1 chính thức rồi thêm vòng 2; chọn một cơ chế (Reflection hoặc A/B) ; luật chặn học "hứa đại"; ngưỡng quay lui | Cao |
| C.6 Sản phẩm | Copilot gợi ý câu trả lời cho nhân viên; cảnh báo khi agent sắp cam kết sai; dashboard chỉ số C.4 | UI có `dashboard`, `trace`, `knowledge-gaps`, `customers`, `callbacks`, `models` | Copilot và cảnh báo cam kết sai (chưa thấy); đưa số C.4 lên dashboard (chưa kiểm) | Trung bình |

## Thứ tự đề xuất

  
1. Memory: hết hạn, provenance, khách khai sai.  
. Đóng M1 chính thức: duyệt `report_v1`, một lượt đo (ưu tiên `--parallel` thấp để latency sạch), video và slide.( dunù private_v2 nhe) 
2. Số đo còn thiếu của C.4 (Recall@k, Tool-Call Accuracy, Calls-to-Close, judge ↔ người): rẻ, tăng điểm trực tiếp.
3. C.5 vòng 2–3 + luật chống "hứa đại" + quay lui.
5. UI: copilot, cảnh báo cam kết sai, dashboard.
6. Voice real-time và dữ liệu audio thêm (tốn công nhất, đề cũng cảnh báo đừng dồn sức vào đây).

## Quy ước

Như `../m1/README.md`: không sửa `BTC-Data-Vong1-TEAMS/`, tên field theo BTC, mỗi việc có tiêu chí "xong" kiểm bằng lệnh, số liệu ghi kèm ngày và lệnh chạy trong `docs/eval/`.
