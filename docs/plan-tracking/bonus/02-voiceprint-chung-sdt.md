# 2. Nhận diện bằng giọng nói, hai người chung số

> Đề: "Nhận diện khách qua giọng nói (voiceprint) khi gọi từ số lạ · xử lý được ca hai người dùng chung một số điện thoại." Trạng thái: voiceprint **chưa làm**; chung số **một phần**, xử lý bằng lời nói.

## Đã có (chung số, không dùng giọng)

- Số có hai khách trong CRM thì trạng thái `ambiguous`: agent hỏi một câu để phân biệt, không đưa lịch sử của ai vào prompt. Code: `core/identity` ([tài liệu](../../architecture/identity/README.md)).
- Ca J035: cuộc 3 khách nói "chị Dung đây" thì memory ghi vào C035, không ghi C034.
- Còn lỗi: có lần J035 cuộc 3 không lên đơn, danh tính vẫn `ambiguous` nên không ghi memory ([báo cáo](../../eval/reports/2026-11-24/c1-memory.md)).

## Voiceprint: hướng làm

1. Lấy vector giọng của khách từ các câu đã nói (model nhúng giọng có sẵn, ví dụ ECAPA-TDNN; **chưa chọn, chưa kiểm với tiếng Việt qua điện thoại**).
2. Lưu theo `customer_id`, chỉ khi khách đã được xác định bằng cách khác.
3. Cuộc sau: so giọng với các hồ sơ, đưa vào `core/identity` như **một nguồn bằng chứng** có điểm số. Không tự quyết định một mình: điểm giữa hai ngưỡng thì hỏi lại.
4. Số lạ: giọng khớp hồ sơ nào đủ cao thì hỏi xác nhận tên trước khi nạp lịch sử.

## Rủi ro phải nêu

- Giọng là dữ liệu sinh trắc: cần đồng ý, nằm trong phạm vi xóa QT-06, không gửi ra ngoài.
- Audio của đội là TTS với 6 giọng khách (mỗi miền hai giọng), nên đo nhận diện trên đó sẽ **đẹp giả**. Phải ghi rõ, hoặc thu giọng thành viên team có đồng ý.
- Nhận nhầm người nguy hiểm hơn không nhận ra: đo tỉ lệ nhận nhầm trước.

## Việc

- [ ] Sửa ca J035 (phần chung số, không cần giọng)
- [ ] Chọn model, đo tỉ lệ nhận nhầm / bỏ sót trên audio có sẵn
- [ ] Lưu vector, thêm nguồn bằng chứng, đưa vào xóa QT-06
- [ ] Hai kịch bản demo: số lạ và hai người chung số

**Xong khi:** hai kịch bản chạy được, có bảng tỉ lệ nhận nhầm kèm cách thu giọng.
