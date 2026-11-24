# 8. Phát hiện drift

> Đề: "phát hiện drift khi phân phối câu hỏi thay đổi." Trạng thái: **ở nhánh** `feat/bonus-assist`.

## Đã có ở nhánh

- Mỗi lượt ghi một dòng `turn_stats`: loại câu hỏi (router, không cần model), phản đối, lời khách đã che PII.
- So phân phối gần đây với mốc tham chiếu bằng PSI (0,1 / 0,25 là quy ước, không phải kiểm định). Dưới 30 lượt thì báo chưa đủ dữ liệu.
- Trang Giám sát drift: số PSI, biểu đồ, bảng, câu mẫu của nhóm tăng; nút ghim mốc mới (supervisor).

Tài liệu gốc: `feat/bonus-assist:docs/assist/03-drift.md`.

## Việc chuyển

- [ ] `core/assist/drift.py`, `store.py` (phần `turn_stats`), hook `note_hooks` sau bước observe (`main` chưa có), route `/drift`, trang Giám sát
- [ ] Tính lại mốc tham chiếu: router trên `main` đã đổi luật sau 16/11, mốc cũ lệch so với mã mới
- [ ] Kịch bản demo: chạy loạt lượt "đổi trả" để PSI vượt 0,25
- [ ] (nếu kịp) cảnh báo chủ động và xóa dữ liệu cũ của `turn_stats`

## Hạn chế

Router khá thô: nhóm "khác" khoảng 15% mốc, nên câu hỏi về sản phẩm mới có thể không hiện thành drift. Mốc mặc định là mô phỏng.

**Xong khi:** có kịch bản tạo drift và trang báo đúng; mốc tính lại bằng lệnh.
