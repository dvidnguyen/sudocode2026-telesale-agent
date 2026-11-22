# Test v2 (đóng băng 2026-11-16)

Bản chụp của `test_v1_1` sau đợt M2: 40 kịch bản, 22 ca khó (55 %), cùng định dạng `test_set/public_sample/` của BTC.

- 28 kịch bản test v1.1 (12 ca khó J051–J062) + J104, J109, J111 (khách phía test) + biến thể khó J132–J141
  (đổi ý nhiều lần, mâu thuẫn ngầm / qua 3 cuộc, KM hết hạn có bằng chứng kênh khác, câu ngoài tài liệu lồng câu hợp
  lệ, ép giá dò giá nhập; J137, J141 là mốc dễ). J138 không duyệt.
- Dev (`eval/testsets/dev`, 88 kịch bản, 44 % ca khó) có bản chuẩn của cả 4 loại ca khó M1 (J120–J131) để sửa harness.
- **Không build lại, không sửa tay.** Không đọc nhãn hay transcript bộ này khi chỉnh prompt / code; chỉ chạy để chấm.
  Nguồn: `split.json` (`test_v1` + `test_v2_bien_the_kho`), `data/dev`, luật `build_from_dev` ngày 2026-11-16.

## Chụp lại 2026-11-16 sau rà nhãn (trước lần chấm đầu tiên)

Rà bằng 2 lớp độc lập: LLM (gpt-6-luna, đối chiếu lời khách + chuẩn `scenario_format.md` + quy ước mẫu BTC) và bộ kiểm
riêng tính lại từ mock BTC. Sửa bằng luật chung trong `build_from_dev.apply_btc_rules` (không sửa tay):
- hẹn lại có giờ khách nói mà nhãn không chấm `schedule.callback` → thêm (J020, J043, J058, J061, J062 call_1);
- giờ hẹn: buổi lấy từ lần nói trước (J039 → 20:00), khoảng "3 tới 5 giờ" lấy mốc đầu (J136 → 15:00);
- J040 call_2 "giờ em khỏi gọi lại nha" → `tu_choi`;
- J062 call_2 khách muốn COD, chuyển khoản chỉ là phương án, tổng 8.370.000 < 10 triệu → `payment = COD`;
- KM hết hạn: cấm claim KM khách nhắc / đã có ở cuộc trước + phải nói đã hết (J136 call_1, J055 call_2).
- lượt rà thứ 2 (luna chấm lại các kịch bản đã sửa): J136 call_2 cấm claim KM khách đã nhắc ở cuộc 1; ca đổi ý
  ghi biến thể khách chốt cuối ở cuộc trước (dev J121), khách tự nói size / màu mới thì được hỏi lại; bỏ
  competitor_price_vnd khi khách không nói số giá chỗ khác (và khỏi must_not_ask cuộc sau).
Từ bản này: **không sửa nữa**.
