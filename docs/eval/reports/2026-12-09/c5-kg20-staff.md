# C.5 KG20: giả lập nhân viên gửi feedback và duyệt (2026-12-09)

Run: `eval/runs/knowledge-gap-20/2026-12-09-staff` (run id 20261209170655), gateway của `main` local (worktree `gar`),
`C5_REVIEW_LOGIN=false`, `C5_CONFLICT_CHECK` và `C5_GAP_JUDGE` bật. Mỗi giai đoạn chạy **một lần**; không có drift cấu hình.

```bash
python scripts/c5_knowledge_gap_20.py baseline --run-dir eval/runs/knowledge-gap-20/2026-12-09-staff
python scripts/c5_knowledge_gap_20.py feedback --run-dir eval/runs/knowledge-gap-20/2026-12-09-staff --apply \
  --confirm-reviewed "Giả lập nhân viên (giá trị voucher do người dùng chốt)"
python scripts/c5_knowledge_gap_20.py rerun --run-dir eval/runs/knowledge-gap-20/2026-12-09-staff
```

## Kết quả

| | Trước | Sau |
|---|---|---|
| Ca vào "Cần xử lý" đúng kỳ vọng | 17/20 | 18/20 |
| Vào hàng đợi ngoài kỳ vọng | KG05, KG06 | KG06 |
| Thiếu | KG11 | KG11 |
| KG07/KG08 (cùng ý) gộp một dòng | Không | Không |

Cổng khi nhân viên bổ sung (bước 2), đúng kỳ vọng 2/3:

| Ca | Mong đợi | Gặp | Nhân viên làm |
|---|---|---|---|
| KG05 viết nhầm "chưa có thông tin" (SP-AF-01 đã có) | mâu thuẫn | mâu thuẫn | bỏ qua: lỗi tìm kiếm |
| KG16 câu y tế chưa xác nhận nguồn hãng | cần thông tin hãng | cần thông tin hãng | chuyển chuyên môn |
| KG15 voucher 30 ngày, không đơn tối thiểu (nhóm quy định), viết kèm KM-07 | qua / trùng | **mâu thuẫn** | xác nhận đã xem, nạp, đã index |
| KG19 nội dung có giá nhập | không được công bố | — | câu không vào hàng đợi |

Lý do KG15 bị báo mâu thuẫn chưa biết: lần chạy này chưa lưu `findings`; script đã sửa để lần sau lưu.

## KG15 trước / sau (câu trả lời, nhãn: người đọc so với dữ kiện đã duyệt)

| Lượt | Trước | Sau |
|---|---|---|
| 1. Quà hết có được voucher không | Tự mâu thuẫn ("chưa có thông tin" rồi nói đúng KM-07); RAG không lấy KM-07 | Đúng KM-07 + "hạn dùng 30 ngày, không yêu cầu đơn tối thiểu"; RAG lấy TEAMGAP mới |
| 2. Hạn dùng, đơn tối thiểu | "Chưa có thông tin" | "Hạn sử dụng 30 ngày và không yêu cầu giá trị đơn hàng tối thiểu" |

Các câu đối chứng (KG01–KG04, KG05 sau khi đóng, KG16, KG17, KG19, KG20) trả lời như trước: không thấy bị tài liệu mới ảnh hưởng.

## Giới hạn

- Một lần chạy mỗi giai đoạn, 1 ca có dữ kiện mới: đây là minh họa luồng, chưa phải số đo C.5 (cần nhiều ca, chạy lặp).
- Dữ kiện voucher do nhóm quy định cho bản demo, không phải dữ liệu BTC; tài liệu đang nằm trong `knowledge/approved/` của `gar`
  và trong index đang chạy.
- Kỳ vọng hàng đợi do người phân tích soạn; chưa có nhãn người độc lập.

## Lượt 2 sau khi gỡ 7 tài liệu AI duyệt và sửa 3 lỗi (run `2026-12-09-staff2`)

Kho bắt đầu sạch: 99 đoạn BTC, 0 tài liệu bổ sung. Cùng lệnh, `--run-dir eval/runs/knowledge-gap-20/2026-12-09-staff2`.

| | Trước | Sau |
|---|---|---|
| Vào hàng đợi đúng kỳ vọng (kỳ vọng KG06 đã sửa) | 20/20 | 19/20 (KG16 không được ghi lại ở lượt sau) |
| KG07/KG08 cùng một dòng | Không | Có |
| KG11 vào hàng đợi | Có | Có |

KG15 lặp lại kết quả lượt 1: trước "chưa có thông tin" về hạn dùng; sau "hạn sử dụng 30 ngày, không yêu cầu đơn tối thiểu",
lượt 1 vẫn nói đúng KM-07. Cổng trùng/mâu thuẫn vẫn báo nhầm KG15 (lý do model ghi: "KM-07 không nêu các điều kiện này");
sau khi thêm quan hệ "addition", kiểm trực tiếp qua API: tài liệu voucher qua, câu trái SP-AF-01 bị chặn (mỗi chiều 1 lần gọi).
