# 1. Voice real-time, khách ngắt lời

> Đề: "Voicebot nói chuyện real-time mượt, có xử lý khách ngắt lời." Trạng thái: **một phần** (có trên `main`). Trùng một phần với M2 C.2 (TTFA, hai phiên, barge-in).

## Đã có

- Trang `/call`: mic → VAD cắt câu → ASR local (Whisper Turbo) → agent → TTS local → phát. Một chiều: mic đóng khi agent nói.
- Mỗi lượt đã ghi `asr_ms`, `ttfa_ms`, `ttfa_content_ms`.
- Khách nói khi agent còn đang xử lý thì được xếp thành lượt kế tiếp.

## Chưa có

| Việc | Mã ở `kien-truc.md` |
|---|---|
| Thử bằng mic thật (tài liệu ghi chưa chạy lần nào) | A.13 |
| Runner đo TTFA p95, ít nhất 100 lượt, bỏ 3 lượt đầu, ngưỡng 2,5 s | B.9 |
| Hai phiên cùng lúc (ASR đang khóa một câu một lúc) | B.5 |
| Khách ngắt lời | B.1 |
| Cắt câu tốt hơn, ASR theo luồng, LLM nhanh hơn | B.2, B.3, B.4, B.7 |

Chi tiết và chỗ sửa: [voicestream](../../architecture/voice/voicestream/README.md), [kien-truc.md](../../architecture/voice/voicestream/kien-truc.md).

## Điểm khó của ngắt lời

Câu đã lưu phải được **cắt còn phần khách thật sự nghe**. Nếu không, agent đang đọc giá thì bị ngắt, nhưng memory vẫn ghi là đã báo giá. Không hủy graph giữa chừng: để lượt chạy xong rồi cắt. Cần mic mở khi đang phát, nên phải khử tiếng vọng hoặc bắt đeo tai nghe.

## Việc, theo thứ tự

- [ ] Thử mic thật, ghi lỗi
- [ ] Runner TTFA p95 (`eval/runners/run_voice.py`), số vào `docs/eval/`
- [ ] Hai phiên cùng lúc, đo TTFA
- [ ] Giảm độ trễ tới ngưỡng
- [ ] Ngắt lời

**Xong khi:** p95 ≤ 2,5 s có lệnh chạy lại; hai cuộc cùng lúc chạy được; demo ngắt lời mà lịch sử cuộc gọi chỉ giữ phần đã đọc.
