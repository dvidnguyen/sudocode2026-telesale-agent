# Spec: trang Khách hàng

Trạng thái: scope chốt trong chat ngày 2026-11-21: **xem và đánh dấu hết hạn**, không sửa TTL. Kèm xóa dữ liệu (QT-06) ở mức supervisor: xóa một thông tin hoặc toàn bộ hồ sơ + lịch sử, có xác nhận hai bước; vẫn dùng chung `LongTermMemory.forget` với luồng cuộc gọi (`privacy__delete_data`).

## Mục tiêu

Nhân viên thấy hệ thống biết gì về một khách, thông tin nào đã quá hạn (agent sẽ hỏi lại), và các cuộc trước. Trang
không có logic AI; chỉ thao tác ghi là xóa dữ liệu QT-06 (supervisor, xác nhận hai bước).

## Nguồn dữ liệu

Postgres cùng nơi với bộ nhớ dài hạn (đọc trực tiếp, không qua LLM):

| Bảng | Dùng cho |
|---|---|
| CRM seed `BTC-Data-Vong1-TEAMS/catalog/crm_seed.json` | tên, xưng hô, SĐT (che), vùng, kênh Zalo / FB, đơn hàng |
| `new_customers` | người gọi chưa có trong CRM, id tạm theo SĐT |
| `profile_facts` | thông tin hồ sơ: giá trị hiện hành (`superseded_by IS NULL`) và giá trị đã bị thay |
| `episodes` | các cuộc: ngày, kênh, tóm tắt, kết quả |
| `forgotten` | khách đã yêu cầu xóa (QT-06) |

TTL lấy từ `FACT_TTL_DAYS` (`core/memory/config.py`): address 180 ngày, payment 180, size 90, color 90, budget_vnd 30, decision_maker 180, room_area_m2 365; `honorific`, `has_children` không hết hạn. Thông tin "hết hạn" khi `tuổi > TTL` tính đến ngày `on` (mặc định hôm nay). Việc còn mở lấy qua bộ nhớ (`memory__open_items`).

## Gateway (`gateway/customer_routes.py`, logic ở `core/backoffice/customers.py`)

| Method | Path | Trả về |
|---|---|---|
| GET | `/customers?q=&on=&limit=` | `items[]`: mã, tên, xưng hô, SĐT che, vùng, nguồn (`crm` / `new`), số cuộc, cuộc gần nhất + kết quả, số thông tin, số thông tin hết hạn, đã xóa. `q` tìm theo mã / tên / SĐT |
| GET | `/customers/{id}?on=` | hồ sơ: `facts[]` (giá trị, ngày ghi, tuổi, TTL, `stale`), `superseded[]`, `episodes[]`, `orders[]`, `channels`, `forgotten_on`, `open_items[]`. 404 khi không có gì về khách này |
| GET | `/customers/{id}/timeline` | đã có (`call_routes.py`) |
| DELETE | `/customers/{id}/facts/{key}?on=` | xóa một thông tin; trả `{ok, deleted}` (số dòng xóa) |
| DELETE | `/customers/{id}?on=` | xóa toàn bộ hồ sơ + lịch sử, ghi ngày yêu cầu vào `forgotten`; trả `{ok, deleted}` |

Đọc: `optional_user`. Xóa: `supervisor_or_open`; bộ nhớ tắt thì 503 `memory_off`. Bộ nhớ tắt (chưa có bảng) thì trả danh sách rỗng, không lỗi. SĐT không bao giờ ra nguyên văn (`0984***714`); giá trị thông tin đã được che PII ở tầng bộ nhớ.

## UI

- `ui/app/(app)/customers/page.tsx` → `ui/components/customers/customers-screen.tsx`; kiểu và hàm gọi ở `ui/lib/customers.ts`.
- Bảng `table-fixed`, ô tìm; bấm một dòng mở `Sheet` có hồ sơ (huy hiệu "Hết hạn"), giá trị đã thay, việc còn mở, đơn hàng, `MemoryTimeline`.
- Mỗi thông tin có nút Xóa; cuối Sheet có nút "Xóa toàn bộ dữ liệu". Cả hai mở `Dialog` xác nhận (bước 2) rồi gọi
  route xóa, sau đó tải lại hồ sơ.

## Giới hạn đã biết (2026-11-21)

- Chưa sửa TTL từng thông tin (TTL cố định theo loại trong code).
- Khách đến từ kênh FB / Zalo chưa có SĐT không có id bền nên không hiện (J084): cần quyết định nhận diện, ngoài trang này.
