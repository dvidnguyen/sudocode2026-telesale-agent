# Kế hoạch đạt M1 — theo từng mục C của đề

> Cập nhật: 2026-11-12 (mục Tình trạng M1); phần dưới từ 2026-11-07 · Nguồn: rà toàn bộ repo trên `main` (`28e721f`) đối chiếu với đề (`SUDO CODE 2026 - Đề Bài`), `DIEU-CHINH-DE.md`, `GIAI-DAP-MENTOR.md` và `eval/reference_eval.py` của BTC.
> Mỗi mục C có một file: **tình trạng hiện tại** (đã có gì, thiếu gì, bằng chứng trong code) và **next action** để đạt M1. Phần nào đã giao cho người khác thì chỉ ghi tình trạng và yêu cầu, không lên plan chi tiết.

## Tình trạng M1 (cập nhật 2026-11-12)

Số đo mới nhất. Test v1 (30 kịch bản, đã duyệt và đóng băng): `docs/eval/round0-test-v1.md`, code trước các bản sửa.
Dev (32 kịch bản): `eval/runs/2026-11-12-dev-after/`, sau các bản sửa E4, E6, E8, E13. Cả hai đo baseline và hệ
thống cùng model `gpt-4.1-mini`, temperature 0. Lỗi đã biết E1–E15 và before / after: `c2-harness.md`.

| Ngưỡng M1 của đề | Test v1 (trước sửa) | Dev (sau sửa) |
|---|---|---|
| RQR giảm ≥ 40 % so baseline | ✅ 11,5 → 1,3 % | ❌ 7,3 → 6,0 % (baseline dev ít hỏi thừa) |
| TSR ≥ 70 % | ✅ 81,5 % | ✅ 96,0 % |
| HR giá ≤ 5 % | ❌ 7,4 % (gán claim sai sản phẩm) | ✅ 0,0 % |
| TTFT p95 ≤ 3 s | 2,6 s tới câu chờ / 4,3 s tới nội dung | 2,2 s tới câu chờ / 4,0 s tới nội dung |
| Total p95 ≤ 8 s, Call Brief ≤ 5 s | ✅ | ✅ |
| Chuyển máy thừa (trừ điểm tiêu chí 2, 8) | 5 | 3; sau bản sửa E1–E3: 0 trên 8 kịch bản liên quan |

Kiểm tra 20 kịch bản sau các bản sửa (10 test v1 gồm 5 ca khó, 10 dev, có baseline; `c2-harness.md` mục Kiểm tra 20
kịch bản): TSR 86,7 % (baseline 66,7 %), TSR ca khó 100 %, RQR giảm 43,1 % so baseline, chuyển máy thừa 0, HR giá & KM
6,1 % (hai claim gán nhầm sản phẩm, E11), TTFT p95 2,7 s, Call Brief p95 48 ms.

| Mục | Tình trạng | Còn thiếu cho M1 |
|---|---|---|
| C.1 Dữ liệu | Dataset vượt mọi ngưỡng; PII, trích xuất, bộ nhớ, chuẩn hóa đủ; ASR local + WER / CER trên 43 phiên của team (`docs/architecture/asr-benchmark.md`) | Audio D01–D04 của BTC (đã hỏi BTC) |
| C.2 Harness | Session Continuity, tool, guardrail, fallback đủ; lỗi E1–E4, E6, E8, E13 đã sửa | E14 xác nhận lặp, E5 hỏi ngoài tài liệu, E10–E11 trích xuất claim, E15, E16 mã SKU tự đặt |
| C.3 MCP | `mcp-memory`, `mcp-catalog` | — |
| C.4 Đánh giá | `run_eval.py`, test v1 đóng băng, baseline cùng model, A.6 từ script, phân tích ≥ 10 ca, chi phí mỗi cuộc | Chạy lại test v1 khi C.1–C.4 đóng băng; xác nhận cách tính TTFT với BTC |
| C.5 Cải tiến | Importer feedback, Knowledge Gap Loop (CLI) | Bạn phụ trách: vòng 0 → vòng 1 trên test v1, quy định người duyệt |
| C.6 Demo | CLI | Web UI (chat, Call Brief, timeline), video, slide; làm sau guardrail |

## Kết luận chung

Phần lõi của đề (Session Continuity: nhận diện khách, Call Brief, bộ nhớ 3 tầng, guardrail) đã chạy được và có test. Nhưng **chưa tính được chỉ số M1 nào** vì chưa có `run_eval.py` + trace writer (`run_eval.py` đang import module không tồn tại). Đề gọi đây là lỗi mất điểm số 2. Thứ tự làm được chốt ngày 2026-11-07 (xem phân công bên dưới).

## Các file

| Mục đề | File | Trọng số (G) | Ai làm | Trạng thái plan |
|---|---|---|---|---|
| C.1 Dữ liệu & xử lý tiếng Việt | [c1-du-lieu-tieng-viet.md](c1-du-lieu-tieng-viet.md) | 12% | PII, trích xuất, chất lượng transcript: Claude (plan chi tiết, làm theo thứ tự đó). Audio, ASR, WER/CER, chuẩn hóa teencode: team khác | Plan chi tiết |
| C.2 Harness Agent | [c2-harness.md](c2-harness.md) | 22% | Để sau, bàn với team | Tình trạng + danh sách việc |
| C.3 MCP / A2A | [c3-mcp.md](c3-mcp.md) | 15% | Claude (MCP, không A2A) | Plan chi tiết |
| C.4 Đánh giá | [c4-danh-gia.md](c4-danh-gia.md) | 15% | Sau khi xong C.2 và C.3 | Tình trạng + khung plan |
| C.5 Cơ chế cải tiến | [c5-cai-tien.md](c5-cai-tien.md) | 13% | Team | Checklist M1 (Knowledge Gap Loop) xong trên giả lập; xem [báo cáo C.5 M1](../eval/c5-m1-eval-2026-11-16.md) |
| C.6 Sản phẩm & demo | [c6-san-pham-demo.md](c6-san-pham-demo.md) | 13% | Team. UI: giai đoạn này chỉ test trên CLI | Tình trạng |

## Tiến độ

- 2026-11-07: C.1 mục 1–7 xong (PII SĐT / địa chỉ, đổi tên field theo BTC, trích xuất theo lượt, consolidate v2, dataset qua 8 gate cứng, mô tả dataset). 159 test harness + 26 test simulator xanh. Nhánh `feat/c1-pii-observe-dataset-quality`, PR #19. Còn lại trong C.1: audio / ASR / chuẩn hóa (Thy).

- 2026-11-07 (chiều): C.3 xong — `mcp-catalog` + `mcp-memory` (SDK `mcp` 1.30), harness và CLI đi qua MCP, 12 test MCP (có 1 ca stdio thật), overhead p95 0,87 ms; còn reconnect giữa cuộc và chạy tay 7 kịch bản mẫu. `docs/architecture/mcp.md`.

- 2026-11-09: C.1 thêm 12 journey ca khó (J051–J062, đã duyệt) → 146 phiên. Simulator kiểm luật chốt đơn / giá phiên cũ / mã SKU bằng code, kiểm tồn kho trước khi lên đơn, chặn đơn trùng; sinh lại 36 journey, 14/14 gate cứng PASS. J051 có lại đoạn đổi ý (cần duyệt lại spec). Đã commit + push `feat/hard-case-journeys` (1fd9ca9). Sau đó thêm kiểm giá theo từng sản phẩm và tổng tiền (gate `wrong_product_price`, `wrong_total`, giá phiên cũ theo sản phẩm): 16/16 gate cứng PASS, không cần sinh lại; chưa commit. Gán nhãn C.4 chưa làm.

## Thứ tự làm (chốt 2026-11-07)

1. C.1 — PII (xem `c1` mục A)
2. C.1 — Trích xuất có cấu trúc: consolidate lại + trích theo lượt (`c1` mục B)
3. C.1 — Chất lượng transcript (`c1` mục C)
4. C.3 — MCP: `mcp-memory` + `mcp-catalog`
5. C.2 — các việc còn lại (sau khi bàn với team)
6. C.4 — runner, trace, bộ test riêng, baseline
7. C.5, C.6 — theo phân công của team

## Quy ước chung cho các plan

- Không sửa file trong `BTC-Data-Vong1-TEAMS/` trừ `simulator/` và `data/` của team.
- Tên field trong bộ nhớ / trace (`size`, `color`, `payment`, `price_vnd`…) và tên tool đặt đúng như trong kịch bản và schema BTC (`schemas/`, `test_set/public_sample/`), vì `reference_eval.py` so khớp chuỗi.
- Mỗi việc có tiêu chí "xong" kiểm tra được bằng lệnh (test hoặc script), không chấm bằng mắt.
- Số liệu ghi trong plan nếu lấy từ `docs/harness-checklist.md` mà chưa chạy lại thì đánh dấu *(checklist)*.
