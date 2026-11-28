# 1. Voice real-time, khách ngắt lời

> Đề: "Voicebot nói chuyện real-time mượt, có xử lý khách ngắt lời." Trạng thái: **một phần** (có trên `main`). Trùng một phần với M2 C.2 (TTFA, hai phiên, barge-in).

## Đã có

- Trang `/call`: mic → VAD cắt câu → ASR local (Whisper Turbo) → agent → TTS local → phát. Một chiều: mic đóng khi agent nói.
- Mỗi lượt đã ghi `asr_ms`, `ttfa_ms`, `ttfa_content_ms`.
- Khách nói khi agent còn đang xử lý thì được xếp thành lượt kế tiếp.

## Chưa có (cập nhật 2026-11-28)

| Việc | Mã ở `kien-truc.md` |
|---|---|
| Thử bằng mic thật | A.13 |
| Giảm TTFA p95 tới 2,5 s (đo 28/11: TTFA p95 3,63 s, **chưa đạt**; 68/108 lượt (63%) trong 2,5 s; 2 cuộc cùng lúc không lỗi) | B.9 |
| Giảm độ trễ khi hai phiên chạy cùng lúc (đã chạy 28/11, không lỗi; ASR xử lý lần lượt) | B.5 |
| Thử ngắt lời bằng mic thật (code xong 25/11, mới thử với ASR / TTS giả) | B.1 |
| Cắt câu tốt hơn, ASR theo luồng, LLM nhanh hơn | B.2, B.3, B.4, B.7 |

Chi tiết và chỗ sửa: [voicestream](../../architecture/voice/voicestream/README.md), [kien-truc.md](../../architecture/voice/voicestream/kien-truc.md).

## Điểm khó của ngắt lời

Câu đã lưu phải được **cắt còn phần khách thật sự nghe**. Nếu không, agent đang đọc giá thì bị ngắt, nhưng memory vẫn ghi là đã báo giá. Không hủy graph giữa chừng: để lượt chạy xong rồi cắt. Cần mic mở khi đang phát, nên phải khử tiếng vọng hoặc bắt đeo tai nghe.

## Việc, theo thứ tự

- [ ] Thử mic thật, ghi lỗi
- [x] Runner TTFA p95 (`eval/runners/run_voice.py`): chạy 28/11, số trong báo cáo
- [x] Hai phiên cùng lúc, đo TTFA (28/11)
- [ ] Giảm độ trễ tới ngưỡng
- [~] Ngắt lời: code xong, chưa thử mic thật

**Xong khi:** p95 ≤ 2,5 s có lệnh chạy lại; hai cuộc cùng lúc chạy được; demo ngắt lời mà lịch sử cuộc gọi chỉ giữ phần đã đọc.
