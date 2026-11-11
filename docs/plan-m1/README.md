# Kế hoạch đạt M1 — theo từng mục C của đề

> Cập nhật: 2026-11-07 · Nguồn: rà toàn bộ repo trên `main` (`28e721f`) đối chiếu với đề (`SUDO CODE 2026 - Đề Bài`), `DIEU-CHINH-DE.md`, `GIAI-DAP-MENTOR.md` và `eval/reference_eval.py` của BTC.
> Mỗi mục C có một file: **tình trạng hiện tại** (đã có gì, thiếu gì, bằng chứng trong code) và **next action** để đạt M1. Phần nào đã giao cho người khác thì chỉ ghi tình trạng và yêu cầu, không lên plan chi tiết.

## Kết luận chung

Phần lõi của đề (Session Continuity: nhận diện khách, Call Brief, bộ nhớ 3 tầng, guardrail) đã chạy được và có test. Nhưng **chưa tính được chỉ số M1 nào** vì chưa có `run_eval.py` + trace writer (`run_eval.py` đang import module không tồn tại). Đề gọi đây là lỗi mất điểm số 2. Thứ tự làm được chốt ngày 2026-11-07 (xem phân công bên dưới).

## Các file

| Mục đề | File | Trọng số (G) | Ai làm | Trạng thái plan |
|---|---|---|---|---|
| C.1 Dữ liệu & xử lý tiếng Việt | [c1-du-lieu-tieng-viet.md](c1-du-lieu-tieng-viet.md) | 12% | PII, trích xuất, chất lượng transcript: Claude (plan chi tiết, làm theo thứ tự đó). Audio, ASR, WER/CER, chuẩn hóa teencode: team khác | Plan chi tiết |
| C.2 Harness Agent | [c2-harness.md](c2-harness.md) | 22% | Để sau, bàn với team | Tình trạng + danh sách việc |
| C.3 MCP / A2A | [c3-mcp.md](c3-mcp.md) | 15% | Claude (MCP, không A2A) | Plan chi tiết |
| C.4 Đánh giá | [c4-danh-gia.md](c4-danh-gia.md) | 15% | Sau khi xong C.2 và C.3 | Tình trạng + khung plan |
| C.5 Cơ chế cải tiến | [c5-cai-tien.md](c5-cai-tien.md) | 13% | Team, chưa bàn | Tình trạng |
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
