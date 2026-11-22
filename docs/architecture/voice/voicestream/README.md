# Voice stream: gọi thoại realtime với agent

Khách gọi bằng giọng nói trên web (`/call`), agent trả lời bằng giọng nói. Luồng: mic trình duyệt → VAD cắt câu → ASR local → `CallAgent` (giữ nguyên guard, PII, tool, memory) → đọc thành lời → TTS local → loa. Nhánh `feat/voice-call`.

- Kiến trúc, từng module dùng model / lib gì, checklist ca khó: [`kien-truc.md`](kien-truc.md)
- Chọn và tinh chỉnh model theo máy (profile, flag, `.env.voice`): [`kien-truc.md` mục 4](kien-truc.md#4-chọn-và-tinh-chỉnh-theo-máy)

## 1. Chạy

Làm phần cài đặt của README gốc trước (`bash scripts/install.sh`, gói RAG, `.env`, Docker). Sau đó chạy lần lượt từng lệnh dưới đây từ thư mục gốc repo. Mỗi khối là một lệnh, dán vào terminal là chạy được.

**Bước 1. Cài voice** (lần đầu, hoặc khi muốn đổi model):

```bash
bash scripts/setup_voice.sh
```

Script làm các việc sau:
- Quét máy và in ra: hệ điều hành, CPU (có VNNI không), RAM, card NVIDIA, Apple Silicon. Từ đó đề xuất một profile.
- Hỏi lần lượt, mỗi câu là một danh sách đánh số; Enter là lấy mặc định (mục ghi `[mặc định]`):
  1. **Cấu hình máy:** `gpu` / `mac` / `cpu` / `cpu-low` / `custom`.
  2. Nếu chọn `custom`: **model ASR** (4 model có sẵn hoặc **Other**), **thiết bị** (`auto` / `cpu` / `cuda`), **TTS** (`onnx-fp32` / `onnx-int8` / `pytorch-fp32` / `none`).
  3. **Giọng agent:** 6 giọng có sẵn hoặc **Other**.
- **Other** cho phép tự nhập:
  - ở model ASR: một repo Hugging Face (ví dụ `vinai/PhoWhisper-large`, `Systran/faster-whisper-medium`) hoặc đường dẫn tới thư mục model đã có trên máy, rồi chọn loại model (`phowhisper` = checkpoint transformers, `faster_whisper` = checkpoint CTranslate2);
  - ở giọng: tên bất kỳ trong `GET :8011/v1/voices`.
- In ra cấu hình sẽ cài, kèm **lệnh tương đương** để chạy lại không cần hỏi, rồi hỏi `Tiếp tục? [Y/n]`.
- Cài thư viện ASR (`.[asr]`) vào `.venv`.
- Tải model ASR vào `models/voice/asr/`.
- Clone + cài VieNeu-TTS vào `models/voice/VieNeu-TTS` và tải trước model TTS.
- Chạy `pnpm install` cho UI.
- Ghi lựa chọn vào **`.env.voice`**.

`models/` và `.env.voice` nằm trong `.gitignore`: mỗi máy một bản, không commit. Chạy lại an toàn, cái gì đã có thì bỏ qua.

Chạy không hỏi (CI, script, hoặc chép "lệnh tương đương" từ máy khác): thêm flag. Có flag là script không hỏi; ép hỏi thì thêm `--interactive`. Ví dụ:

```bash
bash scripts/setup_voice.sh --yes --profile cpu
```

**Bước 2. Bật cả hệ thống** (mỗi lần làm việc):

```bash
bash scripts/run_voice.sh
```

Script đọc `.env.voice` rồi bật lần lượt: TTS (:8011) → gateway (:8000) → nạp model ASR → UI (:3000).
- Log ở `logs/voice/`. Ctrl-C tắt cả ba.
- Cờ: `--no-ui`, `--no-tts`, `--port 8000`.
- Postgres + Qdrant phải đang chạy (`docker compose up -d --wait`).

**Bước 3. Gọi thử:** mở `http://localhost:3000/call`, nhập SĐT (ví dụ `0984726714` = chị Hoa, C001), bấm **Gọi**, cho phép micro. Nên đeo tai nghe.
- Phải dùng `localhost`, không dùng `127.0.0.1`: Next dev chặn HMR từ origin lạ nên trang không chạy JS.
- Trình duyệt chỉ cho dùng mic ở `localhost` hoặc HTTPS.

**Bước 4. Đo máy mình** (khi bước 2 đang chạy, mở terminal khác):

```bash
.venv/bin/python scripts/bench_voice.py
```

Lệnh này đo trên chính máy:
- TTS: thời gian ra chunk audio đầu, RTF.
- ASR: thời gian mỗi câu, và phần còn lại trong ngân sách TTFA 2,5 s để chia cho LLM + TTS.

Còn lại dưới 1000 ms thì chạy lại bước 1 với profile nhẹ hơn.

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

**Tóm tắt:** đạt 4 / 16 dòng (Call Brief, ASR M1, dataset audio, xử lý ASR rác). Chỉ tiêu chính của voice M2 là TTFA p95 ≤ 2,5 s: **chưa đo** theo cách của BTC (chưa có runner p95).

### 2.1 Bắt buộc ở M2 (voice gần real-time)

| # | Yêu cầu của đề | Chỉ tiêu | Hiện tại | Kết luận | Code ở đâu · việc tiếp |
|---|---|---|---|---|---|
| 1 | Chế độ voice gần real-time (C.2) | Khách nói, agent đáp bằng tiếng, liên tục trong một cuộc gọi | Chạy end-to-end khi gửi audio thẳng vào API. Trang `/call` chạy tới bước agent bắt máy. **Chưa thử với mic thật** | Một phần | `core/voice/`, `gateway/voice_routes.py`, `ui/app/call/` · A.13 |
| 2 | TTFA (C.2, `DIEU-CHINH-DE.md`) | p95 ≤ 2,5 s. Tính từ lúc khách ngừng nói tới byte audio đầu tiên, đo ở backend, ≥ 100 lượt, bỏ 3 lượt đầu, ghi `latency.ttfa_ms` | Mỗi lượt đã tính `ttfa_ms` / `ttfa_content_ms` (sự kiện `done`, bảng bên phải trang `/call`). Chưa có runner chạy ≥ 100 lượt để ra p95 | Chưa đo | B.9 runner p95 · B.2–B.4 (cắt câu, ASR) · B.7 (LLM) |
| 3 | Call Brief (C.2) | ≤ 3 s | p95 58–71 ms ở kênh chat (`docs/eval/reports/2026-11-16/c5-m1-eval-2026-11-16.md`, `main-public-sample-2026-11-16.md`). Voice dùng cùng `start_call` | Đạt (số đo ở kênh chat) | `app.py: start_call` · không cần làm thêm |
| 4 | Số phiên đồng thời khi demo (C.2) | ≥ 2 | Chưa thử 2 cuộc cùng lúc. Dự đoán sẽ chậm: ASR chạy một câu một lúc, TTS CPU 1 luồng | Chưa đo | B.5 |
| 5 | Xử lý khách ngắt lời / barge-in (C.2 harness) | Khách nói khi agent đang nói → agent dừng, xử lý câu mới | Mic đóng khi agent nói, nên khách không ngắt được. Khách nói **khi agent còn xử lý** (chưa có tiếng) thì đã xử lý được (A.8) | Chưa làm | B.1 |
| 6 | ASR xử lý theo luồng / streaming (C.1) | Nhận dạng trong lúc khách nói | Đợi hết câu mới nhận dạng cả câu; không có kết quả từng phần | Một phần | `core/voice/asr.py` · B.4 |
| 7 | Sửa lỗi ASR bằng từ điển tên sản phẩm (C.1) | "Xiao Mi" → Xiaomi, "sai z eo" → size L | Chỉ khớp nguyên văn `lexicon.json`. ASR bắt đúng tên sản phẩm 48 % (`asr-benchmark.md`). Gặp thật: "AirPure X" → "ép bia ếch", agent không lên được đơn hoặc đoán sai | Chưa đạt | `core/speech/itn.py`, `lexicon.json` · B.6 |
| 8 | Xử lý audio nhiễu khi gọi (C.1) | ASR / VAD vẫn chạy được khi có nhiễu | Chưa thử với audio nhiễu | Chưa đo | B.8 |
| 9 | Dataset: audio có nhiễu (C.1) | ≥ 20 % số cuộc có audio | 0 % (`docs/plan-tracking/m1/c1-du-lieu-tieng-viet.md` mục E) | Chưa đạt | kế hoạch C.1 mục D.6 · B.8 |
| 10 | Dataset: số cuộc có audio, vùng miền (C.1) | ≥ 100 cuộc / ≥ 3 giờ, 3 miền | 202 cuộc, 182,2 phút, Bắc + Nam + Trung (`docs/architecture/voice/audio.md` mục 9) | Đạt | `data/asr_team/` |
| 11 | Tách người nói agent / khách (C.1) | Biết câu nào của ai | Khi gọi live không cần (tiếng khách và agent đi hai đường riêng). Cho dataset: có đáp án `segments.json`, chưa có model tách | Chưa làm (phần dataset) | kế hoạch C.1 |

### 2.2 Bắt buộc ở M1 (vẫn áp dụng cho voice)

| # | Yêu cầu của đề | Chỉ tiêu | Hiện tại | Kết luận | Code ở đâu · việc tiếp |
|---|---|---|---|---|---|
| 12 | ASR local + WER/CER (C.1) | Chạy local, báo WER/CER trên ≥ 20 file | PhoWhisper-small local, 43 file, WER 7,6 % (`asr-benchmark.md`) | Đạt | `core/asr/` |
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
