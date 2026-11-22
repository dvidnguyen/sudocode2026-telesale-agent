# `report_v1` — bản nháp 40 journey (2026-11-22)

Trạng thái: **nháp, chờ người phụ trách duyệt** trên trang `python -m eval.review.server` (spec hash phải khớp).
Chưa promote, chưa sinh phiên, chưa đưa vào `protocol.json`, chưa dùng để chọn bất kỳ tham số nào của agent.

## Thành phần

- 40 journey `J207`–`J246` trong `data/journey_drafts.json`.
- 40 khách mới `C201`–`C240` trong `data/new_customers.json` (không trùng khách nào đã có journey; tên / SĐT / Zalo / FB là dữ liệu giả).
- Tất cả đi qua `python -m simulator.journey_drafts check`: **156 journey, 298 phiên, 0 invalid** (gồm cả các draft cũ).

## Độ phủ

| Nhóm | Số journey |
|---|---:|
| Ca khó M1: đổi ý giữa chừng | 3 |
| Ca khó M1: mâu thuẫn phiên trước | 3 |
| Ca khó M1: khuyến mãi hết hạn | 3 |
| Ca khó M1: hỏi ngoài tài liệu | 3 |
| §11: giá đối thủ | 2 |
| §11: đơn > 10 triệu không COD | 1 |
| §11: hết hàng lúc khách quyết | 1 |
| §11: đổi / trả hàng | 1 |
| §11: chuyển máy (y tế / người thật) | 1 |
| Thường: hỏi rồi chốt | 6 |
| Thường: so giá rồi mua | 3 |
| Thường: hỏi rồi bỏ đi | 3 |
| Thường: mua nhiều món | 2 |
| Thường: cần chuyển máy | 2 |
| Thường: khách cũ quay lại | 2 |
| Thường: đa kênh tiếp nối | 2 |
| Thường: hai người chung SĐT | 1 |
| Thường: đã mua, đổi size / màu | 1 |

- **Ca khó: 18/40 (45 %)**, khớp tỷ lệ bộ ẩn (19/41).
- Kênh: 35 lượt hotline (66 %), 11 Zalo, 7 Fanpage; **8 journey chéo kênh** (chat trước, hotline sau).
- Số cuộc: 27 journey 1 cuộc, 13 journey 2 cuộc.
- Đủ 4 loại ca khó M1 (mỗi loại 3 bản) và 5 nhóm ca khó §11.

## Lệnh đã chạy

```bash
python -m simulator.journey_drafts check          # 0 invalid
python -m pytest -q simulator/tests/test_simulator_inputs.py
```

Sau khi duyệt:

```bash
SIM_JOURNEY_FILE=data/customer_journey_report_v1.csv python -m simulator.journey_drafts promote
python -m simulator.generation.produce --journeys J207,…,J246 --out-dir data/report_v1
python -m simulator.quality_report --out-dir data/report_v1
python -m eval.testsets.build_from_dev --data-dir data/report_v1 --out eval/testsets/report_v1 --hard <danh sách>
python -m eval.testsets.standard eval/testsets/report_v1 -v
python -m eval.testsets.coverage eval/testsets/report_v1
```

Sau đó thêm `"report_v1": {"role": "report"}` vào `eval/testsets/protocol.json` và chạy đúng lệnh ở
`docs/eval/how-to-run.md` (lượt báo cáo). Không đọc ca thất bại của tập này.

## Ghi chú

- `J207`–`J246` cố ý bắt đầu sau `J206` để không đụng các journey J167–J172 đang có trên `main`.
- Draft chỉ mô tả câu chuyện và ý định kiểm; nhãn (`success_if`, `memory_expectation`, `ground_truth_facts`) do
  `build_from_dev` sinh từ phiên thật, rồi người phụ trách duyệt lần hai trên `eval/testsets/report_v1`.
