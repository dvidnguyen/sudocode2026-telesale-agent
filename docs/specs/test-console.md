# Spec: Test Console (site `/test-console`)

Trạng thái: bản v1, làm theo trao đổi 2026-11-24. Site **riêng cho tester**, tách khỏi site vận hành của sale / QA / quản lý (`/conversations`, `/trace`…). Không có sidebar, không có thao tác quản trị; chỉ dựng một cuộc gọi thử, chat và nhìn bên trong hệ thống.

## Vì sao có

Trang Hội thoại cho nhắn thử, nhưng đó là màn của người vận hành. Tester cần chọn đầu vào nhanh (kênh nào, SĐT nào, lấy CRM ra sao), đổi model để so sánh và thấy từng bước agent đi qua, thay vì nhập tay và chuyển qua 3 trang.

## Bố cục (3 cột)

| Cột | Nội dung |
|---|---|
| Trái, Thiết lập | **Kênh** (Hotline / Zalo OA / Fanpage, tự chọn loại ID `phone` / `zalo_id` / `fb_id`). **Khách là ai**: chọn khách trong CRM seed của BTC (lọc theo kênh), hoặc nhập tay / bấm "Mới" để sinh định danh chưa từng gọi. **Ngày gọi** (mặc định `2026-10-15`). **Model LLM** của agent + công tắc memory, RAG. **Model ASR** + thử nghe một file WAV. Nút **Bắt đầu chat** |
| Giữa, Chat | Khung chat stream như trang Hội thoại. "Kết thúc & ghi memory" = `end_call` |
| Phải | Tab **Các bước**, **Memory**, **Call Brief** |

## Tab "Các bước"

Mỗi lượt khách là một khối; mỗi node của graph là một dòng đến theo thời gian thực: `perceive → retrieve → route → turn → tools ⇄ agent → guard` (`approve` khi bật Jev). Mỗi dòng có thời gian từ bước trước và tóm tắt đã che PII: số token PII bị che, câu truy vấn RAG và các chunk lấy được, intent, tool + tham số + kết quả, guard sửa gì.

## Tab "Memory"

Bốn giai đoạn theo thứ tự thời gian, để tester thấy memory được lưu thế nào:

1. **Hồ sơ trước cuộc gọi** (`GET /customers/{id}`), trống với khách mới.
2. **Ghi nhận trong cuộc**: fact mà bước observe rút ra mỗi lượt (`GET /calls/{id}/trace`, lấy sau `done`, không chặn chat). Chưa vào memory dài hạn.
3. **Khi kết thúc**: `ConsolidateResult` (outcome, số writes), dùng lại `EndCallSummary`.
4. **Hồ sơ sau**, đánh dấu fact **mới** / **đổi** so với trước.

## API thêm

| Method | Path | Việc |
|---|---|---|
| GET | `/console/options` | kênh, 50 khách CRM seed (không có field nhạy cảm ngoài định danh của chính seed), ngày mặc định, trạng thái ASR |
| POST | `/console/fresh-identity` `{kind}` | định danh không có trong CRM và chưa có trong `new_customers` của memory |
| POST | `/console/reset-memory` `{identity}` | xóa memory mà các lần test trước ghi cho người gọi này (hồ sơ, lịch sử cuộc gọi, yêu cầu xóa QT-06; số nhập tay thì bỏ luôn dòng `new_customers`). Tìm khách giống `start_call`; SĐT dùng chung nhiều khách CRM thì reset cả nhóm. Khác `DELETE /customers/{id}`: không giữ dòng `forgotten`, nên khách CRM nạp lại dữ liệu seed BTC |
| GET / PUT | `/console/asr` | xem model ASR (chỉ còn `whisper_turbo`); 409 `voice_call_open` nếu còn cuộc voice mở; model nạp ở lần nghe đầu |
| POST | `/console/asr/test` | một WAV → chữ nghe được, `asr_ms`, `audio_s` |
| POST | `/calls/{id}/turns?steps=1` | như `/turns` nhưng thêm event `data: {"step": {node, ms, at_ms, …}}` |

Phía `CallAgent` chỉ thêm một móc nhỏ: `step_sinks[session_id]` được gọi với `(node, update)` ở nhánh `updates` của `_stream`. Không đổi chỗ nào `yield`.

## Lưu ý khi test

- **Reset memory trước mỗi ca cần khách "sạch".** Nút **Reset memory** dưới ô chọn khách (có hỏi xác nhận, khóa khi đang trong cuộc): khách CRM quay về đúng dữ liệu seed của BTC, số nhập tay thành khách gọi lần đầu. Transcript ở trang Hội thoại vẫn giữ. Nhiều người test chung một gateway thì báo nhau trước khi reset khách đang được người khác test.
- **Số đã gọi là khách cũ.** `start_call` map một SĐT từng gọi về `customer_id` cũ (`new_customers`). Ca "SĐT chưa có hồ sơ" phải dùng nút **Mới**, không dùng lại số.
- **Đổi LLM áp cho mọi cuộc mới** của gateway (`PUT /runtime`), cuộc đang mở chạy nốt. Trang Models cũng thấy thay đổi này.
- **Đổi ASR** nạp lại model (~40 giây lần đầu) và ảnh hưởng mọi cuộc voice.
- **Cách test: Chat | Gọi thoại** ở cột Thiết lập. Gọi thoại dùng chung phần xử lý với `/call` (`components/voice/use-voice-call.ts`): vòng tròn đại diện agent (đang nghe: nở theo giọng khách; đang xử lý: cung xoay; đang nói: rung theo âm lượng tiếng agent), lời hai bên bên dưới, bật / tắt mic, cho ngắt lời. Tab Các bước chỉ có thời gian mỗi lượt vì đường voice của gateway chưa gửi bước graph.
- Trang `/call` giữ cho khách khi demo. Ở chế độ Chat có nút mic ở ô chat: chữ hiện dần trong ô khi đang nói (mỗi lần nghỉ 0,5 giây chốt một câu qua `/console/asr/test`; ASR nhanh hơn 2 giây thì có chữ tạm màu xám), sóng giọng dưới ô, bấm mic lần nữa để dừng rồi mới gửi. Trên Mac Apple Silicon đặt `ASR_DEVICE=auto` để chạy GPU; thử file WAV vẫn ở cột Thiết lập.

## Chưa làm

Nối Google Sheet ca test (đọc ca, ghi Pass / Fail), preset nạp sẵn ngữ cảnh từng ca.
