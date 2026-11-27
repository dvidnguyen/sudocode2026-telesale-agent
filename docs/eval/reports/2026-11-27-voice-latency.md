# Giảm thời gian chờ khi gọi thoại, 2026-11-27

Máy: MacBook Pro M1 Pro 32 GB, đang tải nặng (swap 6–8 GB). Audio là giọng TTS, **chưa phải người thật**. Chưa commit gì.

## Kết quả chính

Thời gian từ lúc khách ngừng nói đến tiếng đầu tiên (TTFA), trung vị 10 lượt trên stack thật (`WS /voice/stream`):

| Cấu hình | ASR (chờ sau khi chốt lượt) | TTFA | Tới nội dung thật |
|---|---|---|---|
| A. `transformers`, tắt prompt, không chạy sớm (mốc) | 1225 ms | **3,81 s** | 3,87 s |
| B. A + chạy ASR sớm | 842 ms | 3,50 s | 3,97 s |
| C. `whisper.cpp` nửa ngữ cảnh (768) + chạy sớm | 0 ms | 2,35 s | 2,66 s |
| **D. `whisper.cpp` đủ ngữ cảnh + chạy sớm (đang dùng)** | 372–374 ms | **2,30–2,56 s** (2 lần) | 2,69–2,86 s |

- Mốc A đã tắt prompt. Trước đó (prompt bật), bảng đo từ UI của người test: ASR 1,4–2,2 s, TTFA 2,6–5,0 s.
- Mỗi cấu hình chỉ 10 lượt (D 20 lượt), LLM dao động lớn: coi chênh lệch dưới 0,3 s ở TTFA là nhiễu. Cột ASR ổn định hơn.
- Code agent (router, tool, playbook) được session khác sửa trong lúc đo, nên **không so nội dung câu trả lời giữa A–D**.
- Lượt gọi nhiều tool vẫn mất 5–7 s tới nội dung thật (câu đệm che phần đầu).
- Ngưỡng im lặng 0,7 s giữ nguyên.

## Độ chính xác ASR

40 câu khách (tối đa 4 câu mỗi phiên, `data/asr_team`, TTS sạch, 727 từ), WER sau chuẩn hoá:

| Backend | WER | Trung vị | p90 | Lớn nhất |
|---|---|---|---|---|
| `transformers`, có prompt (cũ) | 8,0% | 1524 ms | 2178 ms | 3014 ms |
| `transformers`, tắt prompt | 8,5% | 1437 ms | 2017 ms | 2765 ms |
| **`whisper.cpp`, đủ ngữ cảnh** | 9,1% | 809 ms | 903 ms | 1031 ms |
| `whisper.cpp`, 768 | 10,2% | 429 ms | 521 ms | 3441 ms |

Đọc bảng này cần lưu ý:

- Trên 40 câu nguyên vẹn, prompt chỉ làm chậm khoảng 90 ms ở trung vị và WER còn **tốt hơn** một chút (8,0% so với 8,5%); không câu nào ra kiểu "đăng ký kênh". Mức chậm 0,6–2 s và câu bịa chỉ thấy ở 3 đoạn cắt ngang giữa câu từ `D01.wav`, nên tác hại của prompt nhỏ hơn con số đó gợi ý.
- `whisper_cpp` **không gửi prompt từ vựng**: `ASR_PROMPT_ENABLED` không còn tác dụng, tên thương hiệu không được gợi ý.
- 9,1% so với 8,5% là khoảng 4 từ trên 727, nằm trong nhiễu.

Vì sao không bật 768: câu ngắn bị chép sai. "Alo em ơi" thành "Anh lùi em ơi" (agent hỏi lại khách), "Con …" thành "Còn …"; đủ ngữ cảnh thì đúng. Muốn đổi lấy khoảng 0,3 s: `ASR_CPP_AUDIO_CTX=768`.

## Vì sao chậm (trước khi sửa)

1. Encoder Whisper qua `transformers` tốn khoảng 740 ms mỗi lượt, câu dài ngắn như nhau.
2. Prompt từ vựng làm đoạn 1,5 s và 3 s chậm thêm 0,6–2 s và chép ra câu bịa ("đăng ký kênh…"). Đo trên 3 đoạn cắt từ `D01.wav`.
3. ASR chỉ bắt đầu sau khi đã chờ đủ 0,7 s im lặng.
4. LLM ra câu đầu 0,8–2,4 s (`gpt-4.1-mini`, đo riêng, không RAG / memory).

## Đã sửa

| Việc | File |
|---|---|
| Tắt prompt ASR (chỉ máy này) | `.env.voice` |
| Chạy ASR sớm khi khách im 0,3 s; khách nói tiếp thì bỏ bản chép; mỗi lúc tối đa một bản sớm; không chạy khi agent đang xử lý lượt trước. `VOICE_EARLY_ASR=false` để tắt | `core/voice/stream/`, `core/voice/runtime.py`, `gateway/voice_stream_routes.py` |
| Backend `whisper_cpp` (gọi `whisper-server`), bỏ ghi chú không phải lời nói như `[BLANK_AUDIO]`; `run_voice.sh` tự bật server | `core/asr/whisper_cpp.py`, `core/asr/config.py`, `scripts/run_voice.sh` |
| Câu đệm theo việc, bớt "Dạ", không chèn khi khách đang thắc mắc; đặt lịch gọi lại chỉ khi có giờ (session riêng) | xem `CHANGELOG.md`, [báo cáo câu đệm](2026-11-27-filler-cue.md) |

Chạy ASR sớm **chỉ có ở đường "Lớp mới (server)"** của Test Console. Trang `/call` dùng VAD trên trình duyệt: hưởng `whisper.cpp`, không hưởng phần chạy sớm.

## Kiểm tra

- `ruff check .` sạch.
- `pytest -q`: 995 qua, 1 bỏ qua; 85 test C.5 / `knowledge_gap` lỗi vì thiếu `C5_TEST_POSTGRES_URI`. Chạy lại nhóm này với một database tạm (đã xoá sau khi chạy): 109 qua.
- Cả luồng (D, 20 lượt): không có lỗi lượt trong log gateway. Câu có nghỉ 0,5 s giữa chừng ("ủa nhưng mà … nói lại đi") vẫn là một lượt và chép đủ.
- Đoạn chỉ có im lặng hoặc nhiễu: `whisper.cpp` trả chuỗi rỗng.
- **Chưa thử:** người thật nói qua mic, ngắt lời khi đang dùng chạy sớm, Windows / Linux với `whisper.cpp`.

## Còn tồn tại

1. "AirPure Y" bị chép thành "LTOI" / "LTOE" ở các lượt cả luồng (giọng TTS; cả `transformers` tắt prompt). Cần thử giọng thật; nếu vẫn sai thì sửa tên sản phẩm sau ASR.
2. Xưng hô sai: khách xưng "chị", agent gọi "anh", có lượt agent tự xưng "Chị rất vui khi được giúp chị".
3. "Chưa nghe rõ giá, nói lại đi" có lượt agent trả lời mình là trợ lý ảo thay vì nói lại.
4. Test Console chỉ hiện thời gian chờ ASR sau khi chốt lượt (có thể gần 0), không phải thời gian chạy model.
5. `scripts/setup_voice.sh` ghi đè `.env.voice`, đưa máy về `transformers` và bật lại prompt.

## Khởi động

Bật voice bằng `bash scripts/run_voice.sh` (script bật cả `whisper-server`). Chạy riêng `harness-api` thì **không có** `whisper-server`: mọi lượt thoại lỗi ASR ("chưa nghe rõ"). Khi đó tự bật server ở cổng 8012 hoặc đặt `ASR_BACKEND=whisper_turbo`.

## Chạy lại

```bash
bash scripts/run_voice.sh
PYTHONPATH=. .venv/bin/python experiments/audio_frontend/bench_backend.py --turns 40
.venv/bin/python experiments/audio_frontend/bench_turns.py --label <tên>   # cần stack đang chạy
```

`.env.voice` cho `whisper.cpp` (macOS: `brew install whisper-cpp`, tải `ggml-large-v3-turbo.bin`):

```
ASR_BACKEND=whisper_cpp
ASR_CPP_MODEL=<đường dẫn>/ggml-large-v3-turbo.bin
ASR_CPP_URL=http://127.0.0.1:8012
ASR_CPP_AUDIO_CTX=0
```

Quay lại cách cũ: `ASR_BACKEND=whisper_turbo`.

Số liệu thô: `data/noise/bench/backend_results.json`, `data/noise/bench/turns/*.json` (không commit). Các cuộc thử dùng SĐT giả `0951000222`, không bấm kết thúc cuộc.
