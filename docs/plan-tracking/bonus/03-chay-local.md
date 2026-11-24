# 3. Chạy toàn bộ trên máy local

> Đề: "Chạy được toàn bộ hệ thống (kể cả LLM) trên máy local với phần cứng phổ thông." Trạng thái: **một phần**, còn LLM.

## Thành phần

| Thành phần | Đang chạy ở đâu |
|---|---|
| ASR (Whisper Turbo), TTS (VieNeu) | Local |
| Embedding BGE-M3, Qdrant, Postgres | Local |
| LLM agent, observer, extractor, decider | API (OpenAI / DeepSeek), hoặc vLLM qua SSH tới máy GPU **khác** |
| Jev (guard lớp 2) | Dịch vụ ngoài; mặc định tắt (`HARNESS_JUDGE=off`) |
| LLM-judge khi chấm | API; chỉ dùng lúc đo |

Provider `vllm` nhận mọi endpoint kiểu OpenAI (`VLLM_BASE_URL`, `VLLM_MODEL`), nên có thể trỏ sang Ollama hoặc llama.cpp trên máy. **Chưa thử.**

## Hướng làm

1. Trỏ provider `vllm` sang Ollama local, model họ Qwen cỡ 7–8B (kiểm tool calling trước, vì agent phụ thuộc tool).
2. Chạy một cuộc có tool: báo giá, kiểm kho, lên đơn.
3. Đo trên một nhóm nhỏ kịch bản `public`: TSR, HR giá, TTFT, RAM / VRAM. Model nhỏ dễ gọi sai tool nên phải đo trước khi nói "chạy được".
4. Ghi cấu hình tối thiểu và lệnh chạy vào README.

## Việc

- [ ] Thử Ollama + Qwen với tool calling
- [ ] Đo 10 kịch bản, so với model API (cùng bộ, cùng lệnh)
- [ ] Đo RAM / TTFA trên máy CPU thường (B.15 ở `kien-truc.md`)
- [ ] Lệnh "chạy toàn bộ local" trong README

**Xong khi:** tắt mạng ngoài vẫn gọi được một cuộc trọn vẹn và có bảng so với model API.
