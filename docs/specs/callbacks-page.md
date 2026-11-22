# Spec: trang Lịch gọi lại

Trạng thái: chốt 2026-11-21, chỉ đọc.

## Mục tiêu

Nhân viên thấy các lịch gọi lại agent đã đặt (`schedule.callback`) theo thời gian, cái nào sắp tới, cái nào quá hạn, cái nào bị dời vì ngày nghỉ / ngoài giờ.

## Nguồn dữ liệu

- `btc_state` với `kind = 'callback'`: mỗi dòng `{callback_id, customer_phone, callback_at, moved_from, note}` do `schedule__callback` ghi (`core/btc/state.py`). Chỉ thêm, `callback_id` bắt đầu lại từ CB0001 sau khi reset nên khóa hiển thị gồm cả `created_at`.
- `callback_sync` (nếu có): trạng thái đồng bộ Google Calendar (`synced` / `moved` / `error`).
- Khách tra theo SĐT trong CRM seed; không khớp thì hiện "Khách mới".

## Gateway (`gateway/customer_routes.py`, logic ở `core/backoffice/callbacks.py`)

| Method | Path | Trả về |
|---|---|---|
| GET | `/callbacks?status=&day=&now=` | `items[]` theo giờ gọi tăng dần: id, giờ gọi, giờ cũ nếu bị dời, ghi chú, SĐT che, khách (nếu có), trạng thái `upcoming` / `overdue` so với `now` (mặc định giờ máy chủ), trạng thái lịch; kèm `counts`. `status` sai thì 400 |

Chưa có bảng `btc_state` thì trả rỗng.

## UI

`ui/app/(app)/callbacks/page.tsx` → `ui/components/callbacks/callbacks-screen.tsx`, kiểu và hàm gọi ở `ui/lib/callbacks.ts`. Tab Tất cả / Sắp tới / Quá hạn; bảng có giờ gọi, khách (link sang `/customers`), ghi chú, trạng thái.

## Giới hạn đã biết (2026-11-21)

- Chỉ đọc: chưa có nút "đã gọi" hay dời lịch.
- Dữ liệu mô phỏng nằm ở tháng 10/2026 nên so với ngày thật sẽ là "quá hạn"; dùng `now=` để xem theo ngày giả lập.
