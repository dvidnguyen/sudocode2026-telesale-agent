# Voice stream: gọi thoại realtime với agent

Khách gọi bằng giọng nói trên web (`/call`), agent trả lời bằng giọng nói. Luồng: mic trình duyệt → VAD cắt câu → ASR local → `CallAgent` (giữ nguyên guard, PII, tool, memory) → đọc thành lời → TTS local → loa. Nhánh `feat/voice-call`.

- Kiến trúc, từng module dùng model / lib gì, checklist ca khó: [`kien-truc.md`](kien-truc.md)
- Plan phân tầng xử lý âm thanh và giữ lượt (L0 Audio In → L5 Ghi âm + Đo), các quyết định đã chốt, phase và test: [`phan-tang.md`](phan-tang.md)
- Chọn và tinh chỉnh model theo máy (profile, flag, `.env.voice`): [`kien-truc.md` mục 4](kien-truc.md#4-chọn-và-tinh-chỉnh-theo-máy)

## 1. Chạy (tối giản)

Điều kiện: đã cài theo README gốc (`.venv`, `.env`, `docker compose up -d --wait`). Chạy từ thư mục gốc repo.

**Cài một lần** (tự quét máy, chọn model, tải về `models/voice/`, ghi `.env.voice`; `--help` xem các cờ `--profile`, `--asr`, `--device`, `--tts`):

```bash
bash scripts/setup_voice.sh --yes
```

Mặc định mọi profile (GPU NVIDIA, Mac, CPU) dùng Whisper large-v3-turbo + prompt theo domain (`ASR_PROMPT_ENABLED=true`); máy CPU chạy chậm hơn. Đây là model ASR duy nhất (PhoWhisper đã gỡ ngày 26/11).

**Chạy cả cuộc gọi** (TTS :8011 → gateway :8000 → nạp ASR → UI :3000; Ctrl-C tắt hết, log ở `logs/voice/`):

```bash
bash scripts/run_voice.sh
```

Mở `http://localhost:3000/call` (dùng `localhost`, đeo tai nghe), nhập SĐT `0984726714`, bấm **Gọi**, cho phép micro.

**Test riêng ASR** (không cần Docker, TTS, UI; lần đầu nạp model ~15 s):

```bash
set -a; . ./.env.voice; set +a
.venv/bin/python -c "from core.asr.service import ASRService; r = ASRService().transcribe(open('data/asr_team/audio/S209.wav','rb').read()); print(r.status, r.raw_text)"
```

**Test riêng TTS**: `bash scripts/run_voice.sh --no-ui`, rồi `curl -s http://127.0.0.1:8011/health`.

**Đo độ trễ máy mình** (khi đang chạy): `.venv/bin/python scripts/bench_voice.py` (TTS: chunk đầu, RTF; ASR: thời gian mỗi câu, phần còn lại trong ngân sách TTFA 2,5 s).

### 1.1 Chẩn đoán ASR / TTS

`docker compose` chỉ bật Postgres và Qdrant. ASR chạy trong môi trường Python của gateway; TTS VieNeu là server riêng ở cổng `8011`. Hai container `healthy` không có nghĩa gọi thoại đã sẵn sàng.

- `ASR lỗi: audio_dependency_missing`: gateway không import được PyAV (`av`). Cài extra ASR vào **đúng venv đang chạy gateway**, rồi khởi động lại gateway. Trên Windows:
  ```powershell
  uv pip install --python .venv/Scripts/python.exe -e ".[asr]"
  .venv/Scripts/python.exe -c "import av; print(av.__version__)"
  ```
  Trên Linux/macOS, thay `.venv/Scripts/python.exe` bằng `.venv/bin/python`.
- Kiểm tra `GET /voice/health`, gọi `POST /voice/warmup` để nạp model, rồi gọi lại endpoint warmup để đọc lỗi/kết quả tác vụ. `asr.loaded=true` chỉ được đặt sau lần nhận dạng thành công, không phải sau một lần thử bị lỗi. Lần đầu vẫn cần tải đủ model ASR.
- `tts.ok=false`: kiểm tra backend, model và server VieNeu tại `VOICE_TTS_URL` (mặc định `http://127.0.0.1:8011`). Nếu chưa có `models/voice/VieNeu-TTS` và `.env.voice`, phần cài voice chưa hoàn tất; bật lại Docker không bổ sung những thành phần này.

## 2. Hiện trạng so với yêu cầu đề bài

Nguồn yêu cầu: đề bài PDF (C.1, C.2, điểm thưởng), `BTC-Data-Vong1-TEAMS/DIEU-CHINH-DE.md` mục 1, `eval/huong-dan-do-latency.md`, `GIAI-DAP-MENTOR.md`. Cập nhật 2026-11-17.

Cách đọc cột **Kết luận**:

- **Đạt**: có số đo, số đạt chỉ tiêu.
- **Chưa đạt**: có số đo, số chưa tới chỉ tiêu.
- **Chưa đo**: đã làm nhưng chưa có số, nên chưa biết đạt hay không.
- **Một phần**: làm được một phần của yêu cầu.
- **Chưa làm**: chưa có code.

**Tóm tắt:** đạt 4 / 16 dòng (Call Brief, ASR M1, dataset audio, xử lý ASR rác). Chỉ tiêu chính của voice M2 là TTFA p95 ≤ 2,5 s: đo 28/11: TTFA p95 3,63 s, **chưa đạt**; 68/108 lượt (63%) trong 2,5 s; 2 cuộc cùng lúc không lỗi ([báo cáo](../../../eval/bao-cao-danh-gia.md)).

### 2.1 Bắt buộc ở M2 (voice gần real-time)

| # | Yêu cầu của đề | Chỉ tiêu | Hiện tại | Kết luận | Code ở đâu · việc tiếp |
|---|---|---|---|---|---|
| 1 | Chế độ voice gần real-time (C.2) | Khách nói, agent đáp bằng tiếng, liên tục trong một cuộc gọi | Chạy end-to-end khi gửi audio thẳng vào API. Trang `/call` chạy tới bước agent bắt máy. **Chưa thử với mic thật** | Một phần | `core/voice/`, `gateway/voice_routes.py`, `ui/app/call/` · A.13 |
| 2 | TTFA (C.2, `DIEU-CHINH-DE.md`) | p95 ≤ 2,5 s. Tính từ lúc khách ngừng nói tới byte audio đầu tiên, đo ở backend, ≥ 100 lượt, bỏ 3 lượt đầu, ghi `latency.ttfa_ms` | Mỗi lượt đã tính `ttfa_ms` / `ttfa_content_ms` (sự kiện `done`, bảng bên phải trang `/call`). `eval/runners/run_voice.py` đo 28/11: p95 3,63 s, 108 lượt, 2 cuộc cùng lúc | Chưa đạt | B.9 runner p95 · B.2–B.4 (cắt câu, ASR) · B.7 (LLM) |
| 3 | Call Brief (C.2) | ≤ 3 s | p95 58–71 ms ở kênh chat (`docs/eval/reports/2026-11-16/c5-m1-eval-2026-11-16.md`, `main-public-sample-2026-11-16.md`). Voice dùng cùng `start_call` | Đạt (số đo ở kênh chat) | `app.py: start_call` · không cần làm thêm |
| 4 | Số phiên đồng thời khi demo (C.2) | ≥ 2 | Chưa thử 2 cuộc cùng lúc. Dự đoán sẽ chậm: ASR chạy một câu một lúc, TTS CPU 1 luồng | Chưa đo | B.5 |
| 5 | Xử lý khách ngắt lời / barge-in (C.2 harness) | Khách nói khi agent đang nói → agent dừng, xử lý câu mới | Công tắc "Cho ngắt lời" (mặc định tắt, cần tai nghe): khách nói đè thì agent dừng, câu đã lưu cắt còn phần đã nghe (25/11). Chưa thử mic thật | Một phần | B.1 |
| 6 | ASR xử lý theo luồng / streaming (C.1) | Nhận dạng trong lúc khách nói | Đợi hết câu mới nhận dạng cả câu; không có kết quả từng phần | Một phần | `core/voice/asr.py` · B.4 |
| 7 | Sửa lỗi ASR bằng từ điển tên sản phẩm (C.1) | "Xiao Mi" → Xiaomi, "sai z eo" → size L | Chỉ khớp nguyên văn `lexicon.json`. ASR bắt đúng tên sản phẩm 48 % (`asr-benchmark.md`). Gặp thật: "AirPure X" → "ép bia ếch", agent không lên được đơn hoặc đoán sai | Chưa đạt | `core/speech/itn.py`, `lexicon.json` · B.6 |
| 8 | Xử lý audio nhiễu khi gọi (C.1) | ASR / VAD vẫn chạy được khi có nhiễu | Chưa thử với audio nhiễu | Chưa đo | B.8 |
| 9 | Dataset: audio có nhiễu (C.1) | ≥ 20 % số cuộc có audio | 0 % (`docs/plan-tracking/m1/c1-du-lieu-tieng-viet.md` mục E) | Chưa đạt | kế hoạch C.1 mục D.6 · B.8 |
| 10 | Dataset: số cuộc có audio, vùng miền (C.1) | ≥ 100 cuộc / ≥ 3 giờ, 3 miền | 202 cuộc, 182,2 phút, Bắc + Nam + Trung (`docs/architecture/voice/audio.md` mục 9) | Đạt | `data/asr_team/` |
| 11 | Tách người nói agent / khách (C.1) | Biết câu nào của ai | Khi gọi live không cần (tiếng khách và agent đi hai đường riêng). Cho dataset: có đáp án `segments.json`, chưa có model tách | Chưa làm (phần dataset) | kế hoạch C.1 |

### 2.2 Bắt buộc ở M1 (vẫn áp dụng cho voice)

| # | Yêu cầu của đề | Chỉ tiêu | Hiện tại | Kết luận | Code ở đâu · việc tiếp |
|---|---|---|---|---|---|
| 12 | ASR local + WER/CER (C.1) | Chạy local, báo WER/CER trên ≥ 20 file | Whisper Turbo local (model duy nhất từ 26/11). Số WER/CER của Turbo đúng cấu hình đang chạy **chưa đo** (runner: `eval/runners/run_asr.py --config core-whisper-turbo-prompt`) | Chờ đo Turbo | `core/asr/` |
| 13 | ASR trả ra rác thì hệ thống nói gì (C.2 xử lý lỗi) | Có câu đáp hợp lý | ASR rỗng / câu ảo / chuỗi "......" → "Dạ, em chưa nghe rõ, … nói lại giúp em được không ạ?", không gọi agent. Có test đơn vị; chưa đo tỉ lệ trên audio thật | Đạt (chưa đo tỉ lệ) | `core/voice/asr.py: clean`, `phrases.py` |

### 2.3 Điểm thưởng (tối đa +5 %, chỉ tính khi M1 hoàn chỉnh)

| # | Yêu cầu của đề | Hiện tại | Kết luận | Việc tiếp |
|---|---|---|---|---|
| 14 | Voicebot nói real-time mượt, có xử lý khách ngắt lời | Phụ thuộc dòng 2, 4 (chưa đo) và dòng 5 (barge-in chưa làm) | Chưa làm | B.1, B.2–B.5, B.7 |
| 15 | Voiceprint: nhận diện khách gọi từ số lạ; hai người dùng chung một SĐT | Chưa có | Chưa làm | B.10 |
| 16 | Toàn bộ hệ thống (kể cả LLM) chạy local, phần cứng phổ thông | ASR và TTS đã local. LLM vẫn qua API | Một phần | B.13 |

Ràng buộc:

- ASR **bắt buộc local ở M1** (`GIAI-DAP-MENTOR.md`, câu "STT local hay API?"). Đề không ghi M2 có bắt buộc local không (**chưa xác minh**), nên team giữ ASR local.
- Đề nhắc hai lần: "M1 không cần voice, đừng dồn cả 4 tuần vào ghép voice pipeline".

## 3. Việc tiếp theo

Danh sách ca khó, kèm vì sao và sửa ở đâu: [`kien-truc.md` mục 5](kien-truc.md#5-checklist-tiến-độ) (B.1–B.15). Ưu tiên để lên M2: runner đo TTFA p95 (B.9), thử mic thật (A.13), rồi giảm độ trễ (B.2–B.4, B.7) và barge-in (B.1).
