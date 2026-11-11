# Ghi chú review bộ test v1 (quản lý, không phải nhãn)

File này để người duyệt ghi nhận xét tự do về từng kịch bản. Nhãn thật nằm trong `test_v1/J*.json`
(sinh từ `build_from_dev.py` + `overrides.json`), trạng thái duyệt nằm trong `review_state.json`.
Muốn đổi nhãn thì ghi ở đây rồi Claude sửa `overrides.json` và build lại; không sửa tay file `J*.json`.

Trạng thái 2026-11-11: 30/30 đã duyệt (QLinh 18, claude 12 theo yêu cầu). `test_v1_frozen = true`.

## Ghi chú theo kịch bản

| Kịch bản | Cuộc | Nhận xét | Cần đổi nhãn? | Xử lý |
|---|---|---|---|---|
| | | | | |

## Việc để sau (không chặn đóng băng)

- CCR chỉ đếm slot có tên trong bộ BTC: mở whitelist fact (extractor → `fact_stated` → brief → `facts_used`), chuẩn hoá dài × rộng → `room_area_m2`, số tiền nói → `budget_vnd` (C.2, làm trên dev).
- Ba loại ca khó còn thiếu so với đề §11: SKU ngừng bán + thu cũ đổi mới, đơn 2 máy lọc không khí (AIR-2ND-50), TTL địa chỉ sau 8 tháng → journey mới cho test v2.
