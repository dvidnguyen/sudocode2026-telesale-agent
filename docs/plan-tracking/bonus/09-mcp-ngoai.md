# 9. MCP server có sẵn ngoài đời

> Đề: "Kết nối MCP server có sẵn ngoài đời (Google Calendar cho lịch gọi lại, Google Sheets/Notion cho bảng giá)." Trạng thái: **xong** Calendar và Sheets (trên `main`).

## Đã có

| Server | Dùng để | Ghi chú |
|---|---|---|
| `@cocal/google-calendar-mcp@2.8.1` | Kiểm khung giờ trống khi đặt lịch; mỗi lịch gọi lại thành sự kiện 15 phút | Chạy nền, mặc định tắt (`GOOGLE_CALENDAR_SYNC=on` để bật). Đã đo trên lịch thật: `get-freebusy` p50 379 ms |
| `mcp-google-sheets@0.6.3` | Bảng giá: đổ từ catalog, đối chiếu định kỳ | Agent vẫn báo giá từ `mcp-catalog` |

Thiết kế: [mục 4c của tài liệu MCP](../../architecture/mcp/README.md). Code: `core/integrations/`, `gateway/integration_routes.py`. Không gửi tên khách, SĐT đầy đủ hay ghi chú tự do ra ngoài.

## Không làm

Notion: đề viết "Sheets/Notion", không cần cả hai. Nhánh `feat/bonus-assist` có bản Notion nhưng chưa thử tài khoản thật; máy chủ Notion local cũng đang ở chế độ bảo trì theo ghi chú nhánh. **Giữ bản của `main`**, không lấy `core/integrations/` từ nhánh.

## Việc trước khi demo

- [ ] Service account và 4 biến môi trường trên máy demo (`scripts/check_env.py`)
- [ ] Chạy thử: đặt một lịch, thấy sự kiện; sửa giá trong Sheet, thấy Dashboard báo lệch
- [ ] Ngày BTC là 10/2026: sự kiện demo nằm ở tháng 10/2026

**Xong khi:** hai thao tác trên có trong video demo.
