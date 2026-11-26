# M1: kế hoạch và tình trạng theo mục C của đề

Mỗi mục C có một file: tình trạng hiện tại (đã có gì, thiếu gì, bằng chứng trong code) và việc còn lại để đạt M1. Nguồn: rà repo trên `main` đối chiếu với đề (`SUDO CODE 2026 - Đề Bài`), `DIEU-CHINH-DE.md`, `GIAI-DAP-MENTOR.md` và `eval/reference_eval.py` của BTC. Cập nhật 2026-11-22.

**Chưa nói "đạt M1" được.** Khung C.1–C.4 đủ và `run_eval.py` chạy hai cấu hình với mọi số do `reference_eval.py` của BTC tính, nhưng chưa có lượt đo báo cáo chính thức: các lượt đã có chạy trên tập đã dùng để sửa. Lượt chính thức chạy trên `private_v2` (40 kịch bản; đã chạy ở các vòng sửa 15–16/11 nên ghi rõ là tập đã dùng, không phải số độc lập); không sinh `report_v1` (quyết định 2026-11-24, [cách chạy đánh giá](../../eval/how-to-run.md)).

## Ngưỡng M1 theo lượt đo

| Ngưỡng M1 | Test v1 (11-12, trước sửa) | Public vòng 1 lượt 2 (11-22) |
|---|---|---|
| RQR giảm ≥ 40% so baseline | ✅ 11,5 → 1,3% | ✅ giảm 51,3% |
| TSR ≥ 70% | ✅ 81,5% | ✅ 86,8% |
| HR giá & KM ≤ 5% | ❌ 7,4% | ✅ 1,3% |
| TTFT p95 ≤ 3 s | 2,6 s tới câu chờ / 4,3 s tới nội dung | ✅ 2,4 s (có câu chờ) |
| Total p95 ≤ 8 s | ✅ 4,5 s | ⚠️ 8,12 s (sát ngưỡng; chạy `--parallel 6`, nhiều khả năng dưới 8 s khi `--parallel` 1–2, chưa đo) |
| Call Brief ≤ 5 s | ✅ | ✅ |
| Chuyển máy thừa | 5 | 0 (guardrail 0) |

Ngưỡng chưa chắc: **TTFT**, tùy BTC có tính câu chờ không (chưa hỏi). Chi tiết các lượt: [c4-danh-gia.md](c4-danh-gia.md), [c2-harness.md](c2-harness.md).

## Các file

| Mục đề | File | Trọng số | Ai làm | Tình trạng |
|---|---|---|---|---|
| C.1 Dữ liệu và tiếng Việt | [c1-du-lieu-tieng-viet.md](c1-du-lieu-tieng-viet.md) | 12% | PII, trích xuất, transcript, audio / ASR / ITN: Claude; chuẩn hóa text: Thy | Dataset vượt mọi ngưỡng; còn D01–D04, giọng miền Trung, audio nhiễu |
| C.2 Harness | [c2-harness.md](c2-harness.md) | 22% | Claude, bàn với team | Session Continuity, tool, guardrail, fallback đủ; lỗi E1–E17 phần lớn đã sửa; còn TTFT, CCR, E9, E12 |
| C.3 MCP | [c3-mcp.md](c3-mcp.md) | 15% | Claude (MCP, không A2A) | Xong M1; M2 xong 18/11 (`mcp-order`, `mcp-knowledge`) |
| C.4 Đánh giá | [c4-danh-gia.md](c4-danh-gia.md) | 15% | Claude | Giao thức đo, vòng 1A / 1B xong; lượt báo cáo chạy trên `private_v2` |
| C.5 Cải tiến | [c5-cai-tien.md](c5-cai-tien.md) | 13% | Team | Knowledge Gap Loop xong trên giả lập ([báo cáo](../../eval/reports/2026-11-16/c5-m1-eval-2026-11-16.md)); vòng 0 / 1 chính thức hoãn |
| C.6 Sản phẩm, demo | [c6-san-pham-demo.md](c6-san-pham-demo.md) | 13% | Team | Web UI xong (kể cả `/customers`, `/callbacks`); còn video, slide |
| Cách chạy đánh giá | [../../eval/how-to-run.md](../../eval/how-to-run.md) | — | Claude | Các tập `public`, `private_v1`, `private_v2` đã có; lượt báo cáo dùng `private_v2`, không sinh `report_v1` chưa sinh |
| Rà soát kiến trúc | [review-2026-11-21.md](review-2026-11-21.md) | — | Claude | Đợt dời folder A và P0 xong; P1, P2, P4 chưa |

## Tiến độ

- **2026-11-07:** C.1 mục A–C xong (PII SĐT / địa chỉ, đổi tên field theo BTC, trích xuất theo lượt, consolidate v2, dataset qua 8 gate cứng, mô tả dataset); C.3 xong (`mcp-catalog`, `mcp-memory`, overhead p95 0,87 ms).
- **2026-11-09:** thêm 12 journey ca khó (J051–J062) → 146 phiên; simulator kiểm luật chốt đơn, giá phiên cũ, SKU bằng code → 16/16 gate cứng PASS; `run_eval.py` chạy được lần đầu trên 7 mẫu BTC.
- **2026-11-12:** PR #31 đo C.4 trên test v1 (bảng A.6, chi phí, 12 ca sai), sửa E1–E4, E6, E8, E13; đo 20 kịch bản: TSR 86,7%, RQR giảm 43,1%, chuyển máy thừa 0. ASR chọn PhoWhisper-small (PR #29, #30).
- **2026-11-14:** rà soát C.1–C.4 trên `main` 7916b2a; tìm nguyên nhân gốc E11; sửa E5, E7, E10, E11, E14–E17 và bỏ lỡ `schedule.callback`.
- **2026-11-22:** đóng M1 (vòng sửa lỗi và UI xong, lượt báo cáo chờ `report_v1`): vòng 1A sửa bộ đo (6 lỗi trích claim), vòng 1B sửa agent, hai trang `/customers` và `/callbacks`, giao thức đo siết cho tập `report`; viết 40 journey nháp `report_v1` chờ duyệt.

## Quy ước chung cho các plan

- Không sửa file trong `BTC-Data-Vong1-TEAMS/`, trừ `simulator/` và `data/` của team.
- Tên field trong bộ nhớ / trace (`size`, `color`, `payment`, `price_vnd`…) và tên tool đúng như trong kịch bản và schema BTC, vì `reference_eval.py` so khớp chuỗi.
- Mỗi việc có tiêu chí "xong" kiểm tra được bằng lệnh (test hoặc script), không chấm bằng mắt.
- Số liệu lấy từ `harness-checklist.md` mà chưa chạy lại thì đánh dấu *(checklist)*.
