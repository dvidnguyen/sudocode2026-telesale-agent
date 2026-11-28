# Voice agent

![Voice agent](voice.png)

Sơ đồ vẽ một lượt gọi thoại theo đường server mới (tầng L0–L2 trong [voicestream/phan-tang.md](voicestream/phan-tang.md)).

- **Customer mic** gửi audio qua WebSocket.
- **Audio front-end** tách hai nhánh:
  - **raw audio** đi thẳng vào ASR: audio đã khử ồn làm ASR nghe tệ hơn (WER 22,6% so với 15,8%).
  - **VAD branch** dùng audio đã khử ồn: DFN3 → Silero VAD → Endpointer. Endpointer báo **end of turn** để ASR chốt câu.
- **ASR** chạy local: Whisper large-v3-turbo qua whisper.cpp.
- **CallAgent** giữ nguyên harness (PII, tool, guard, bộ nhớ), trả từng câu ngay khi câu đó qua guard.
- **Speak** chạy local: đổi câu thành lời đọc (số, mã, địa chỉ), rồi TTS VieNeu.
- **Harness phrases**: câu chờ khi xử lý lâu, câu đáp khi khách chen ngang.

| Đọc thêm | Nội dung |
|---|---|
| [voicestream/README.md](voicestream/README.md) | Cách chạy, hiện trạng so với đề |
| [voicestream/kien-truc.md](voicestream/kien-truc.md) | Từng module, model, sự kiện SSE |
| [voicestream/phan-tang.md](voicestream/phan-tang.md) | Sáu tầng xử lý âm thanh và giữ lượt |
| [audio.md](audio.md), [asr-benchmark.md](asr-benchmark.md) | Đầu vào audio, số đo ASR |

Sửa sơ đồ: mở `voice.drawio` bằng draw.io, xuất lại `voice.png` (`drawio -x -f png -s 1.5 -b 20 -o voice.png voice.drawio`).
