# Đối chiếu tools với BTC — 25/10/2026

## Kết quả

Đã chạy `python -m pytest AgentHarness/tests/test_btc_tool_parity.py -q -s`:

- 2.531 phép so sánh tools đọc.
- 17 phép so sánh thao tác ghi và trạng thái sau ghi.
- Tổng 2.548 phép so sánh đạt, bao phủ cả 9 tên trong `TOOLS`.
- 3 tests đạt, bao gồm test ghi nhận khác biệt validation có chủ đích.

Reference được load thành một module BTC độc lập với module của wrapper. Hai bên nhận cùng arguments và cùng chuỗi thao tác; so sánh toàn bộ kết quả sau khi bỏ đúng field nội bộ `_internal_price_floor_vnd` khỏi kết quả reference. Không dùng hàm lọc của production để tạo expected.

Phạm vi: toàn bộ SKU/variants của catalog; tồn kho và giá tại 15/10, 17/10, 20/10, 01/11/2026; địa chỉ ba miền; CRM qua phone/Facebook/Zalo; giá theo khách; giỏ hàng thứ hai; sai giá, hết hàng, COD quá hạn mức; tạo đơn và tra lại; đổi hàng hai lần, trả hàng, cập nhật địa chỉ; callback ngày nghỉ/ngoài giờ; handoff hợp lệ.

## Có lấy nguyên bản không?

Có ở phần logic nghiệp vụ: `load_btc()` import trực tiếp `BTC-Data-Vong1-TEAMS/eval/mock_tools.py`. Không chép hoặc viết lại công thức giá, ưu đãi, tồn kho, COD, ETA, callback hay phí đổi hàng. Kiểm tra `git diff` tại thời điểm chạy không có thay đổi trên file BTC này.

Không giống tuyệt đối ở boundary của wrapper:

1. Lọc field bắt đầu bằng `_`, gồm `_internal_price_floor_vnd`, trước khi đưa ra ngoài tool adapter.
2. Pydantic kiểm kiểu và chặn argument thừa; `qty <= 0` bị chặn.
3. Handoff phải đạt JSON Schema BTC, chặt hơn hàm gốc chỉ kiểm tra key bắt buộc. Ví dụ brief rỗng: raw BTC trả `brief_invalid` kèm `missing`, wrapper trả `bad_args`.
4. Harness còn kiểm quyền sở hữu đơn, identity, xác nhận và cấp ngày cuộc gọi trước khi gọi adapter. Đây là chính sách agent; test parity gọi trực tiếp adapter, không phải toàn bộ harness.

Không tuyên bố tương đương mọi đầu vào hoặc mọi chuỗi thao tác. `mask_pii`, `_eta` và helpers không phải tools riêng: chúng vẫn nằm nguyên trong BTC; mask PII của harness là implementation riêng.
