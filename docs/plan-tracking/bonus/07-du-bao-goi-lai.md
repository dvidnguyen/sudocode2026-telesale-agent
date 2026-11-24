# 7. Dự đoán chốt đơn, đề xuất giờ gọi lại

> Đề: "Dự đoán xác suất chốt đơn và đề xuất thời điểm gọi lại tối ưu." Trạng thái: **ở nhánh** `feat/bonus-assist`.

## Đã có ở nhánh

- **Xác suất chốt:** logistic regression trên 19 tín hiệu của cuộc (số lượt, tool đã chạy, loại câu hỏi, phản đối, khách quay lại, kênh). 192 phiên mô phỏng, 551 mẫu; kiểm chéo theo journey: AUC 0,932, Brier 0,109 (đoán theo tỉ lệ nền: 0,219). Hiện kèm yếu tố làm tăng / giảm.
- **Giờ gọi lại:** luật có lý do, theo thứ tự: khách tự hẹn → loại phản đối → hạn KM → giờ làm việc / ngày nghỉ. Khách đã 3 cuộc không chốt thì không đề xuất.

Tài liệu gốc: `feat/bonus-assist:docs/assist/02-du-bao-va-goi-lai.md`, số liệu `feat/bonus-assist:docs/eval/assist-models-2026-11-16.md`.

## Việc chuyển

- [ ] `core/assist/` (signals, forecast, callback, train, devdata), tab Dự báo trong panel cuộc gọi
- [ ] **Không** lấy bảng `callbacks` và trang Lịch gọi lại của nhánh: `main` đã có `/callbacks` đọc từ `btc_state` (`core/backoffice/callbacks.py`). Đặt lịch từ tab Dự báo phải đi qua đó
- [ ] Huấn luyện lại, kiểm phần dev đang trùng journey nào với các tập test (`devdata.py` của nhánh đọc khóa `test_v1` trong `split.json`; tên các tập đã đổi ngày 21/11)
- [ ] Ghi rõ trên UI và báo cáo: học trên hội thoại mô phỏng

## Cách nói khi bảo vệ

Gọi là **đề xuất**, không gọi "tối ưu": chưa có dữ liệu kết quả thật để chứng minh giờ nào tốt nhất. AUC thật sẽ thấp hơn 0,93 vì simulator đi theo kế hoạch journey. Muốn số thật phải lưu outcome cuối cuộc (bảng `ops_calls` trên `main` đã có `outcome`) rồi fit lại.

**Xong khi:** tab Dự báo chạy trên `main`, có lệnh fit lại và báo cáo số kèm ghi chú mô phỏng.
