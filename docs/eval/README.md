# Eval

- [bao-cao-danh-gia.md](bao-cao-danh-gia.md): bản nộp: bảng chỉ số, baseline, trước / sau cải tiến, ca sai.
- [how-to-run.md](how-to-run.md): cách chạy đánh giá: các tập kịch bản, lệnh chạy và chấm, công cụ đi kèm, cách đọc kết quả.
- [protocol.md](protocol.md): giao thức đo, tập sửa vs tập báo cáo, bộ đo đóng băng. Đọc trước khi chạy hoặc đọc kết quả.
- `reports/<ngày>/`: báo cáo từng lượt đo, xếp theo ngày chạy (2026-11-11 → 2026-11-25). Mỗi báo cáo ghi lệnh chạy, observer, kèm đường dẫn `eval/runs/<ngày>-.../`.

Khung báo cáo chuẩn (mẫu: [private-v2-official.md](reports/2026-11-25/private-v2-official.md)): 1 Tóm tắt · 2 Phạm vi (phần nào có / không trong lượt đo) · 3 Điều kiện · 4 Bảng A.6 · 5 Số đo M2 · 6 Nhóm ca · 7 Ca sai (≥ 10) · 8 Giới hạn · 9 Chạy lại.

Báo cáo mới: tạo `reports/<ngày>/<tên>-<ngày>.md`, ghi lệnh chạy và observer dùng (observer khác họ model với agent).
