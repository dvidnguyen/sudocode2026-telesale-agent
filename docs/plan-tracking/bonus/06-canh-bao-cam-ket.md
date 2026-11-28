# 6. Cảnh báo cam kết sai chính sách

> Đề: "Phát hiện realtime khi nhân viên cam kết sai chính sách và cảnh báo ngay trong cuộc gọi." Trạng thái: **xong trong copilot** (25/11, chuyển từ `feat/bonus-assist`). Gần với C.6 M2 "cảnh báo khi agent sắp cam kết sai".

## Đã có ở nhánh

- `core/assist/policy.py` đọc dữ kiện từ tài liệu chính sách BTC (đổi trả, phí, hoàn tiền, giao hàng, freeship, COD, giờ làm việc), giữ mã mục để trích dẫn. Test ghim các giá trị: BTC đổi định dạng tài liệu thì test báo ngay.
- `core/assist/commitments.py: check_text`: luật regex, khoảng 0,1 ms, không gọi model. Bắt: tự giảm giá (KM-06), KM chưa bắt đầu, nói xấu đối thủ, cam kết y tế, COD vượt mức, trả góp, đổi trả / hoàn tiền / giao hàng sai, freeship không điều kiện, bảo hành sai, hẹn ngoài giờ, số tiền không có trong báo giá.
- Kiểm bản nháp của nhân viên khi gõ (500 ms) và kiểm lại lúc gửi (422 nếu chưa xác nhận).
- Kiểm câu của agent, nhưng **sau khi** agent đã trả lời.

Tài liệu gốc: `feat/bonus-assist:docs/assist/01-canh-bao-chinh-sach.md`.

## Nối với copilot

Copilot ([thiết kế](../m2/c6-copilot.md)) có sẵn bước kiểm trước khi gửi, dùng `guard.problems`. Mục này bổ sung luật chính sách vào **cùng bước đó**, thay cho tab "Nhân sự trả lời" của nhánh cũ. Nhờ vậy cảnh báo hiện **trước khi gửi**, đúng chữ "sắp".

## Việc

- [x] Làm copilot trước (phần khung gửi / cảnh báo / xác nhận)
- [x] Chuyển `policy.py`, `commitments.py` và test; đổi import
- [x] Gộp kết quả với `guard.problems` trong `check_reply`; bỏ luật trùng
- [x] Hiển thị mục chính sách kèm trích đoạn
- [x] Đo trên câu có nhãn (25/11): bộ mù bắt 25 → 59/107 câu sai, báo nhầm 12 → 6/75 ([báo cáo](../../eval/reports/2026-11-25/copilot-alerts.md))
- [ ] Đếm số lần "Vẫn gửi" theo nhân viên để QA xem

**Xong khi:** gõ "Em giảm thêm 5% và freeship mọi đơn, 22h em gọi lại" thấy ba lỗi kèm mã mục, chưa gửi được nếu chưa xác nhận; có số bắt đúng / báo nhầm.
