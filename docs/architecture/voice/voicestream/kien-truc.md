# Voice stream: kiến trúc, module, checklist

> Tài liệu kỹ thuật cho người làm tiếp. Cách chạy và hiện trạng so với đề: [`README.md`](README.md). Luồng một lượt chat (agent bên trong): `docs/architecture/pipeline/pipeline.md`.
>
> **Phần VAD, hết lượt, barge-in và audio nhiễu đang được thiết kế lại theo tầng:** [`phan-tang.md`](phan-tang.md) (2026-11-26). Bảng dưới vẫn đúng với code hiện tại. Hướng làm tiếp của B.1, B.2, B.3, B.8 theo `phan-tang.md`.

## 1. Toàn cảnh

![Gọi thoại — toàn cảnh](voice-overview.svg)

Sơ đồ sinh bằng `python docs/architecture/voice/voicestream/diagrams.py docs/architecture/voice/voicestream` (cùng kit `docs/architecture/overview/svgkit.py` với `pipeline/`).

```
 Trình duyệt (ui/app/call)                Gateway (harness-api :8000)          core/voice (VoiceRuntime)                       Dịch vụ local
 ─────────────────────────                ───────────────────────────          ─────────────────────────                       ─────────────
 mic ─► AudioWorklet 20 ms ─► VAD ──WAV──► POST /calls/{id}/voice/turn ───────► 1 ASR một câu (Whisper Turbo) ─────┐
        (im 700 ms = hết lượt)                                                  2 CallAgent.respond_stream ◄───────┘ ◄──► LLM API · Postgres · Qdrant · MCP
                                                                                  │ từng câu (đã qua guard)
                                                                                3 câu harness (chờ lâu / khách chen)
                                                                                4 spoken (TN) ─► TTS stream ─────────────► VieNeu-TTS (process riêng :8011)
 loa ◄─ PcmPlayer ◄──── SSE: transcript · say · audio · turn · done ◄──────────────┘
 (mic đóng khi agent nói)
 khách nói khi agent còn xử lý ──WAV──► POST /calls/{id}/voice/interject ─────► ASR → pending + 1 câu đáp → lượt kế tiếp
```

## 2. Từng module: làm gì, dùng gì

| Module | File | Làm gì | Model · framework · lib |
|---|---|---|---|
| Thu âm | `ui/lib/voice/mic.ts` | `getUserMedia` (bật khử vọng, khử ồn, tự chỉnh âm lượng), AudioWorklet lấy khung 20 ms, hạ mẫu xuống 16 kHz, đóng gói WAV PCM16 | Web Audio API · AudioWorklet (viết inline, không thêm package) |
| VAD + hết lượt (v1) | `ui/lib/voice/mic.ts` | Năng lượng RMS so với nền ồn tự cập nhật (ngưỡng = max(3,5 × nền, 0,012)); 3 khung có tiếng = bắt đầu; im ≥ 700 ms = hết lượt; bỏ cụm < 250 ms; tối đa 30 s; giữ 300 ms trước khi nói | tự viết. Đích: Silero VAD + model hết câu (B.2, B.3) |
| Phát tiếng | `ui/lib/voice/player.ts` | Nối các chunk PCM 24 kHz liền nhau; báo lúc bắt đầu / hết tiếng để đóng / mở mic | Web Audio `AudioBufferSourceNode` |
| Trang gọi | `ui/app/call/page.tsx`, `ui/components/voice/voice-call-screen.tsx` | Trang phía khách: nhập SĐT + ngày gọi → **Gọi** (voice) hoặc **Nhắn tin**; bong bóng chat, trạng thái (Đang nghe / Khách nói / Agent xử lý / Agent nói), bảng ASR / TTFA mỗi lượt, gõ chữ trong lúc gọi | Next.js 16 · React 19 · Tailwind v4 · shadcn (Base UI) · `lucide-react` |
| API voice | `gateway/voice_routes.py` | `POST /calls/{id}/voice/turn` (WAV → SSE), `/voice/interject` (JSON), `/voice/pickup` (SSE), `GET /voice/health`, `POST /voice/warmup`; ghi lượt vào registry như `/turns`; không có logic AI | FastAPI `StreamingResponse` (SSE), cùng auth `optional_user` |
| Điều phối | `core/voice/runtime.py` | Một lượt: ASR → producer (`respond_stream`) ∥ consumer (TTS) qua `_SpeakQueue`; câu chờ khi > 2 s chưa có câu; câu khách chen → `pending` → lượt kế trong cùng stream; đo `asr_ms`, `ttfa_ms`, `ttfa_content_ms` | asyncio |
| ASR một câu | `core/voice/asr.py` (bọc `core/asr`) | Nạp model một lần, chạy trong thread, một câu một lúc; giới hạn token theo độ dài câu; bỏ câu ảo ("cảm ơn các bạn đã theo dõi"), bỏ chuỗi "......" | **Whisper large-v3-turbo** (model ASR duy nhất; `models/voice/asr/whisper-large-v3-turbo`) · `transformers` pipeline + `torch` · `ASR_DEVICE=auto` (GPU Mac MPS) hoặc `cpu` · PyAV giải mã |
| Agent | `app.py: CallAgent.respond_stream` | **Giữ nguyên**: ITN → che PII → graph LangGraph → guard từng câu → câu chờ khi lượt cần tool → observe nền | LangGraph · LLM qua API (`HARNESS_PROVIDER`) · MCP · Postgres · Qdrant |
| Câu của harness | `core/voice/phrases.py` | Bắt máy; chờ lâu (theo chủ đề: giá / hàng / đơn / chính sách); khách chen ("alo, lâu vậy" → trấn an, thêm ý → ghi nhận); nghe không rõ. Xưng hô theo `customer.honorific` (chưa biết thì "mình"), ≤ 1 câu / lượt, không lặp liền | luật + `core.agent.normalize.fold` |
| Đọc thành lời | `core/voice/spoken.py` | `[ADDRESS_n]` / `[PHONE_n]` → lời; `****6628` → "đuôi sáu sáu hai tám"; bỏ markdown / gạch đầu dòng; "KM" → "khuyến mãi"; số, mã, tên đọc bằng TN giọng Bắc | `core.speech.tn` + `lexicon.json` (cùng bộ dùng để làm dataset audio) |
| TTS | `core/voice/tts.py` | Gọi `POST /v1/audio/speech` stream PCM; cache cả câu cho câu cố định; TTS lỗi thì cuộc gọi tiếp tục bằng chữ (`tts_error`) | **VieNeu-TTS v3 Turbo** (process riêng, venv `../VieNeu-TTS`, `python -m apps.openai_speech`) · ONNX Runtime (CPU) hoặc PyTorch (GPU NVIDIA) · giọng mặc định **Xuân Vĩnh** (Bắc, cùng giọng agent của dataset) · `httpx` |

Vì sao từng lựa chọn:

- **Không dùng LiveKit / Pipecat ở v1.** Môi trường là mô phỏng, không có tổng đài (`GIAI-DAP-MENTOR.md` câu 3). Turn detector của LiveKit (`MultilingualModel`) không thấy có tiếng Việt: danh sách 14 ngôn ngữ lấy từ trang package, **chưa đối chiếu với bảng trong docs chính thức**. Còn nếu bỏ `respond_stream` để dùng LLM node của framework thì mất guard / PII / câu chờ, và phá luật "gateway chỉ gọi `CallAgent`". HTTP + SSE thì dùng lại được auth, proxy `/api/gw/`* và cách stream của UI hiện có (`ui/CLAUDE.md`: SSE, không WebSocket).
- **Whisper large-v3-turbo**, kèm prompt theo domain (mặc định từ PR 54, 24/11). PhoWhisper đã bị gỡ khỏi code ngày 2026-11-26 (số cũ của nó chỉ còn trong `asr-benchmark.md` làm lịch sử). Turbo không stream, nên v1 cắt theo câu.
- **VieNeu-TTS.** Có server stream sẵn, chạy local trên CPU, và cùng giọng với dataset audio. Đặt process riêng để venv của agent không phải cài thêm thư viện của nó.

## 3. Một lượt thoại

![Một lượt thoại](voice-turn.svg)

### 3.1 Sự kiện SSE của `POST /calls/{id}/voice/turn`

| `type` | Field | Ý nghĩa |
|---|---|---|
| `transcript` | `text`, `asr_ms`, `audio_s`, `queued?` | ASR nghe được gì (`text: ""` = không rõ). `queued: true` = câu khách chen, nay thành lượt mới |
| `say` | `text`, `kind` | Câu sắp đọc. `kind`: `agent` · `filler` (câu chờ của harness khi lượt cần tool) · `hold` (chờ > 2 s) · `ack` (đáp câu chen) · `pickup` · `unclear` |
| `audio` | `pcm` (base64 s16le mono), `sr` | Tiếng của câu `say` vừa rồi, theo thứ tự |
| `tts_error` | `message` | TTS không chạy: cuộc gọi tiếp tục bằng chữ |
| `turn` | `row` | Lượt agent đã lưu (giống `done.turn` của `/turns`, thêm `channel_mode: "voice"`) |
| `done` | `latency` | `asr_ms`, `first_audio_ms`, `first_content_audio_ms`, `speech_end_lag_ms`, `ttfa_ms`, `ttfa_content_ms` |
| `error` | `error` | Lượt hỏng (stream luôn kết thúc bằng một sự kiện client hiểu được) |

### 3.2 Đo TTFA

- Mốc bắt đầu là **khung cuối còn tiếng** của khách, theo đúng định nghĩa "người dùng dừng nói" của BTC. Trình duyệt gửi `x-speech-end-lag-ms` = khoảng từ mốc đó tới lúc gửi (gồm 700 ms im lặng để cắt câu). Server cộng khoảng này với thời gian từ lúc nhận request tới chunk audio đầu tiên.
- `ttfa_ms` tính cả câu chờ / câu đáp, giống `ttft_ms` của chat. `ttfa_content_ms` chỉ tính câu trả lời thật. Báo cả hai để câu chờ không che lượt chậm.
- Trang `/call` hiện thêm số đo phía client trong bảng bên phải.

### 3.3 Câu harness tự nói (không spam)

| Lúc | Điều kiện | Ví dụ (khách là "chị") |
|---|---|---|
| Bắt máy | khi mở cuộc gọi | "Dạ, em nghe ạ." / "Dạ alo, em nghe đây ạ." |
| Chờ lâu | > `VOICE_HOLD_AFTER_S` (2 s) mà agent chưa ra câu nào, chưa nói câu harness nào ở lượt này | hỏi giá → "Dạ, chị đợi em xíu, em xem giá cho chị ạ."; hỏi hàng → "…em xem bên em còn hàng không ạ." |
| Khách nói chen | agent còn xử lý, câu trả lời thật chưa bắt đầu đọc, lượt này chưa nói câu harness nào | "alo / lâu vậy / còn đó không" → "Dạ em vẫn đây ạ, em đang kiểm tra trên hệ thống, chị chờ em thêm chút nhé."; thêm ý → "Dạ vâng, em ghi nhận thêm ạ." |
| Nghe không rõ | ASR rỗng / câu ảo / toàn dấu chấm | "Dạ, em chưa nghe rõ, chị nói lại giúp em được không ạ?" (không gọi agent) |

Câu chờ khi lượt cần tool (`prompts.FILLER_LINES`, chọn theo việc: tra cứu / đơn / gọi lại / chờ, ví dụ "Để em xem lịch cho mình nhé.") là câu **của agent, có sẵn từ trước**: voice đọc ra như mọi câu khác. Câu khách nói chen **không bị bỏ**: nó thành lượt kế tiếp, nên agent sẽ trả lời đúng ý đó.

## 4. Chọn và tinh chỉnh theo máy

Cách chạy: `docs/commands.md` mục "Voice: cấu hình theo máy". Phần này giải thích các lựa chọn của `setup_voice.sh`.

### 4.1 Chọn theo máy: `--profile`

| Profile | Dò tự động khi | ASR | TTS | Hợp với |
|---|---|---|---|---|
| `gpu` | có `nvidia-smi` | Whisper Turbo trên CUDA | VieNeu PyTorch / CUDA (`uv sync --extra cuda`) | máy có card NVIDIA |
| `mac` | macOS Apple Silicon | Whisper Turbo trên GPU Mac (`ASR_DEVICE=auto` → MPS) | VieNeu ONNX CPU fp32 | MacBook M-series |
| `cpu` | các máy còn lại | Whisper Turbo trên CPU | VieNeu ONNX, **int8 nếu CPU có VNNI**, không thì fp32 | laptop / desktop không card rời |
| `cpu-low` | (chọn tay) | Whisper Turbo trên CPU | như `cpu` | máy yếu, ít RAM |

Không truyền `--profile` thì script tự dò rồi in ra profile đã chọn.

int8 của VieNeu chỉ bật khi dò thấy VNNI (Intel từ Ice Lake / Alder Lake, AMD Zen 4). Theo tác giả, CPU không có VNNI chạy int8 sẽ đọc lắp và sai.

### 4.2 Đổi riêng từng phần: flag

Flag đè lên profile. Ví dụ:

```bash
bash scripts/setup_voice.sh --profile cpu
bash scripts/setup_voice.sh --device cpu --tts-precision int8
bash scripts/setup_voice.sh --tts none
bash scripts/setup_voice.sh --tts-voice "Ngọc Huyền"
```

ASR qua `whisper.cpp` (`--asr-backend whisper_cpp`): `docs/commands.md` mục "Voice: cấu hình theo máy". Chạy lại script giữ backend đang ghi trong `.env.voice`.

Dòng 1: máy không GPU (Turbo trên CPU, chậm hơn). Dòng 3: không có TTS, agent trả lời bằng chữ.

| Flag | Giá trị |
|---|---|
| `--asr` | `whisper-turbo` (model ASR duy nhất) |
| `--asr-model` | thư mục local (hoặc repo Hugging Face) chứa bản Whisper large-v3-turbo |
| `--device` | `auto` (CUDA → GPU Mac → CPU), `cpu`, `cuda` |
| `--tts` | `vieneu`, `none` |
| `--tts-backend` | `onnx` (CPU), `pytorch` (NVIDIA) |
| `--tts-precision` | `fp32`, `int8` (chỉ CPU có VNNI) |
| `--tts-voice` | giọng VieNeu (`GET :8011/v1/voices`), mặc định `Xuân Vĩnh` |
| `--no-ui` | bỏ `pnpm install` |
| `--yes` / `--interactive` | không hỏi / ép hỏi menu |

### 4.3 Tinh chỉnh thêm: sửa `.env.voice`

`.env.voice` là file KEY=VALUE, được đọc chồng lên `.env`. Sửa xong thì chạy lại `run_voice.sh`, không cần chạy lại setup (trừ khi đổi sang model chưa tải).

| Biến | Mặc định | Tác dụng |
|---|---|---|
| `ASR_BACKEND` / `ASR_MODEL_NAME` / `ASR_DEVICE` | theo profile | model và thiết bị ASR (`core/asr/config.py`) |
| `ASR_COMPUTE_TYPE` | `float16` (GPU), `float32` (CPU) | kiểu số khi chạy Turbo |
| `ASR_BEAM_SIZE` | 1 | beam lớn chính xác hơn nhưng chậm hơn |
| `ASR_MAX_NEW_TOKENS` | 0 = voice tự giới hạn theo độ dài câu | chặn model sinh lan man |
| `VOICE_TTS_VOICE` | `Xuân Vĩnh` | giọng agent |
| `VOICE_TTS_SAMPLE_RATE` | 24000 | 16000 thì nhẹ hơn khi truyền, tiếng kém hơn |
| `VOICE_EARLY_ASR` | true | đường server: chạy ASR khi khách im `VOICE_MAYBE_END_MS`, dùng nếu khách không nói tiếp |
| `VOICE_HOLD_AFTER_S` | 2.0 | bao lâu chưa có câu nào thì nói câu chờ |
| `VIENEU_BACKEND` / `VIENEU_PRECISION` | theo profile | xem 4.1 |
| `VIENEU_MAX_STREAMS` | CPU 1 (int8: 2), GPU 16 | số luồng TTS cùng lúc (dùng khi thử ≥ 2 cuộc gọi) |

Thời gian im để cắt câu (700 ms) và ngưỡng VAD nằm ở trình duyệt: `ui/lib/voice/mic.ts` (`silenceMs`, ngưỡng trong `frame`).

### 4.4 Chạy tay (không dùng script)

Terminal 1, TTS (venv của VieNeu): `cd models/voice/VieNeu-TTS` rồi `VIENEU_BACKEND=onnx PORT=8011 .venv/bin/python -m apps.openai_speech`.

Terminal 2, gateway: `set -a; . ./.env.voice; set +a` rồi `PYTHONPATH=. .venv/bin/python -c "from gateway.api import main; main()"`. Dùng `PYTHONPATH=.` để một git worktree chạy đúng code của nó, không nạp nhầm bản editable của checkout khác.

Terminal 3: `pnpm --dir ui dev`.

Test: `.venv/bin/python -m pytest -q core/voice` (agent / ASR / TTS giả, không cần dịch vụ).

## 5. Checklist tiến độ

### A. Khung realtime v1 (xong 2026-11-17)

- [x] A.1 Trang khách `/call`: gọi voice hoặc nhắn tin, cùng một cuộc gọi; hiện trong inbox nhân viên
- [x] A.2 Mic + VAD năng lượng + cắt câu WAV 16 kHz trên trình duyệt
- [x] A.3 `POST /calls/{id}/voice/turn` → SSE; lượt ghi vào registry / Trace như chat
- [x] A.4 ASR local một câu (lúc đầu PhoWhisper-small, nay Whisper large-v3-turbo), nạp trước bằng `/voice/warmup`; giới hạn token theo độ dài câu; lọc câu ảo / chuỗi dấu chấm
- [x] A.5 `respond_stream` giữ nguyên; từng câu → đọc thành lời (TN + token PII + bỏ markdown) → VieNeu stream
- [x] A.6 Phát PCM nối liền; half-duplex (mic đóng khi agent nói, mở lại sau 300 ms)
- [x] A.7 Câu harness theo ngữ cảnh: bắt máy, chờ lâu, khách chen, nghe không rõ (≤ 1 câu / lượt, không lặp)
- [x] A.8 Khách nói khi agent còn xử lý → đáp ngắn + thành lượt kế tiếp, không mất lời
- [x] A.9 Đo `asr_ms`, `ttfa_ms`, `ttfa_content_ms` mỗi lượt (SSE `done` + bảng trên UI)
- [x] A.10 TTS lỗi → cuộc gọi tiếp tục bằng chữ
- [x] A.11 Test đơn vị `core/voice/tests` (14 test) + smoke E2E với audio thật qua API
- [x] A.12 Trang `/call` qua trình duyệt headless (puppeteer + Brave, 2026-11-17): mở cuộc, warmup ASR (hỏi trạng thái), bắt máy, phát câu chào, trạng thái về "Đang nghe". Mic ẩn danh (`--use-file-for-fake-audio-capture`) **không chạy được** vì trình duyệt do puppeteer mở không chạy luồng audio (AudioWorklet chỉ nhận 2 khung, kể cả khi có cửa sổ)
- [ ] A.13 **Thử bằng mic thật** (loa ngoài và tai nghe), ghi lỗi gặp phải. Đường mic → VAD → `/voice/turn` mới chạy trong test đơn vị phía server, **chưa chạy với mic thật lần nào**

### B. Ca khó (cho người nhận tiếp)

Mỗi mục ghi: vì sao cần, gợi ý cách làm, sửa ở đâu.

- [~] **B.1 Barge-in (khách ngắt khi agent đang nói)**, M2 + điểm thưởng. Làm 2026-11-25: công tắc "Cho ngắt lời" ở `/call` (cần tai nghe), `POST /calls/{id}/voice/barge`, `VoiceRuntime.barge`, `CallAgent.cut_reply`. **Chưa thử mic thật.** Giá lấy từ tool trong lượt bị ngắt vẫn được memory ghi là đã báo.
  - Cần mic mở trong lúc phát tiếng, AEC đủ tốt hoặc bắt buộc tai nghe, và VAD đủ chắc để không ngắt vì tiếng của chính agent.
  - Khi ngắt: client dừng phát, báo server câu nào đọc tới đâu.
  - Server **sửa message đã lưu thành phần khách thực sự nghe**. Nếu không, guard / RQR / consolidate sẽ coi như khách đã nghe giá; ví dụ agent đang đọc giá thì bị ngắt, nhưng vẫn ghi `price_quoted`.
  - Không hủy graph giữa chừng: để lượt chạy xong rồi cắt phần chưa đọc.
  - Sửa ở: `player.ts` (vị trí đang phát), `runtime.py`, một hàm mới trong `app.py` để cắt message cuối.
- [~] **B.2 Silero VAD thay VAD năng lượng.** Đã chốt DFN3 + `silero_gate` chạy ở server (`core/voice/frontend.py`, report 2026-11-26), **chưa nối vào cuộc gọi**. Không sửa ở `mic.ts` nữa: xem L0 / L1 trong [`phan-tang.md`](phan-tang.md).
- [ ] **B.3 Model hết câu thay timer 700 ms cố định.** Đã chuyển sang L2 của [`phan-tang.md`](phan-tang.md): v1 chỉ theo im lặng với hai ngưỡng, luật trên chữ và model để sau (mục 5).
  - Ứng viên: Smart Turn v3 (theo âm thanh, danh sách ngôn ngữ có tiếng Việt, **chưa kiểm độ chính xác**).
  - Hoặc luật trên transcript: câu kết bằng "mà / với / là / thì", đọc dở SĐT / địa chỉ → chờ thêm; kết bằng "ạ / không / nhé / ?" → cắt sớm 300 ms.
  - Đo: số lần cắt nhầm khi khách chỉ ngừng giữa câu, và mức giảm `speech_end_lag_ms`.
- [ ] **B.4 ASR nhanh hơn / theo luồng.**
  - Bỏ timestamp khi không cần, greedy thay beam.
  - Chạy ASR từng phần ngay khi VAD thấy im (trước khi hết 700 ms), hết timer là có chữ.
  - Thử whisper.cpp Metal hoặc model stream tiếng Việt (Zipformer: cần kiểm có bản stream thật không).
  - Số tham chiếu offline: `asr-benchmark.md` mục 3.4.
- [ ] **B.5 ≥ 2 phiên đồng thời.** Đo bằng `run_voice --calls 2`.
  - ASR hiện khóa một câu một lúc; TTS CPU `max_streams 1` (int8 được 2).
  - Cần hàng đợi + đo TTFA khi 2 cuộc nói cùng lúc; cân nhắc `VIENEU_PRECISION=int8` (chưa thử) hoặc chạy 2 worker ASR.
- [ ] **B.6 Sửa lỗi ASR bằng từ điển tên sản phẩm** (M2 C.1). Gặp thật: "AirPure X" → "ép bia ếch", agent không tìm ra sản phẩm và không lên được đơn. Thêm alias vào `core/speech/lexicon.json` + so khớp gần đúng trong ITN.
- [ ] **B.7 LLM nhanh hơn cho voice.**
  - Prompt riêng kênh voice: câu ngắn, không liệt kê dài, đưa tổng trước, chi tiết khi khách hỏi. Ví dụ lượt khách hỏi 4 món + tổng + ngân sách trong trace LangSmith 2026-11-17, đọc ra sẽ rất dài.
  - Model nhỏ hơn cho lượt không tool.
  - Kiểm `_join` (lượt sau đợi bước observe của lượt trước) có lọt vào TTFA khi khách đáp nhanh không.
- [~] **B.8 Audio nhiễu.** Bench khử noise + VAD đã xong (report 2026-11-26). ASR nghe audio gốc vì DFN3 làm méo âm. Làm tiếp theo L0 của [`phan-tang.md`](phan-tang.md).
  - Dataset M2 cần ≥ 20 % audio có nhiễu.
  - Live: kiểm VAD + ASR với tiếng đường phố / sóng yếu, ngưỡng nền ồn của `mic.ts`.
- [~] **B.9 Runner đo TTFA p95.** Đã viết `eval/runners/run_voice.py` (2026-11-25, có `--calls 2`), chạy 28/11: p95 3,63 s, chưa đạt 2,5 s. Mô tả gốc: Phát lại phần nói của khách trong bộ audio của team (cắt theo `segments.json`) qua `/voice/turn` theo đúng nhịp thời gian thật, ≥ 100 lượt, bỏ 3 lượt đầu, ghi `latency.ttfa_ms` vào trace, chấm bằng `reference_eval.py`. Đặt ở `eval/runners/run_voice.py`, số ghi vào `docs/eval/`.
- [ ] **B.10 Voiceprint** (điểm thưởng): nhận diện khách bằng giọng khi gọi từ số lạ, tách hai người dùng chung SĐT. Nối vào `core/identity` như một nguồn evidence.
- [ ] **B.11 Đọc lời tốt hơn.**
  - Mã KM đang bị đánh vần từng chữ ("gờ i ép tê…"): thêm cách đọc vào lexicon hoặc đọc theo tên KM.
  - `[ADDRESS_n]` đang đọc "địa chỉ mình đã cho em": đọc địa chỉ thật khi cần xác nhận đơn (cần `pii.speak` như nhánh chat).
- [ ] **B.12 Không im lặng / khách im lâu.** Khách im > N giây sau câu hỏi của agent → nhắc nhẹ một lần, rồi chào kết thúc. Đề M1 hỏi "hệ thống nói gì" khi có lỗi.
- [ ] **B.14 Guard thay câu giữa chừng.**
  - Ở chat, khi guard rút một câu đang stream, `respond_stream` gửi câu thay sau một dòng mới (`\n`).
  - Ở voice, khách đã **nghe** phần trước, rồi nghe tiếp câu thay. Gặp thật ở smoke test: "…đúng không ạ. ạ, hiện em vẫn giữ…".
  - Cần quyết: giữ tới khi guard xong mới đọc câu có số (chậm hơn), hay nói một câu nối ("Dạ em xin đính chính…") trước câu thay.
  - Sửa ở `core/voice/runtime.py` (`_produce`) + `app.py`.
- [ ] **B.15 Máy không GPU / máy yếu.**
  - Đã có `setup_voice.sh` (profile + flag), `run_voice.sh`, `bench_voice.py` (README mục 1).
  - Còn thiếu: đo RAM và TTFA trên một máy CPU thường; kiểm profile `gpu` trên máy NVIDIA (**chưa chạy lần nào**); ghi cấu hình tối thiểu.
- [ ] **B.13 LLM local** (điểm thưởng "chạy toàn bộ local"): thử Qwen / Vistral qua Ollama cho vai agent, đo chất lượng bằng runner hiện có trước khi bật cho voice.

## 6. Muốn sửa thì vào đâu

| Muốn | File |
|---|---|
| Đổi ngưỡng VAD, thời gian im để cắt câu | Hiện tại: `ui/lib/voice/mic.ts` (`silenceMs`, ngưỡng trong `frame`). Sắp chuyển về server: `core/voice/stream/` theo [`phan-tang.md`](phan-tang.md) |
| Câu chờ / câu đáp khi khách chen / bắt máy | `core/voice/phrases.py` + test `core/voice/tests/test_voice.py` |
| Đọc số, mã, tên sai | `core/speech/tn.py`, `core/speech/lexicon.json`; phần riêng của voice ở `core/voice/spoken.py` |
| Đổi giọng, URL TTS | `VOICE_TTS_VOICE`, `VOICE_TTS_URL` (danh sách giọng: `GET :8011/v1/voices`) |
| Đổi model / thiết bị ASR | `ASR_BACKEND`, `ASR_MODEL_NAME`, `ASR_DEVICE` (`core/asr/config.py`) |
| Luồng một lượt voice, thứ tự câu, đo latency | `core/voice/runtime.py` |
| Thêm endpoint voice | `gateway/voice_routes.py` |
| Giao diện gọi | `ui/components/voice/voice-call-screen.tsx` |
| Sơ đồ | `docs/architecture/voice/voicestream/diagrams.py` rồi chạy lại lệnh ở mục 1 |

## Nguồn

- Đề bài: `BTC-Data-Vong1-TEAMS/SUDO CODE 2026 - Đề Bài Dự Án Cuối Kì.pdf` (C.1, C.2, điểm thưởng), `DIEU-CHINH-DE.md` mục 1, `eval/huong-dan-do-latency.md`, `GIAI-DAP-MENTOR.md`.
- Khóa DeepLearning.AI "Building AI Voice Agents for Production" (LiveKit, RealAvatar, ElevenLabs): <https://www.deeplearning.ai/courses/building-ai-voice-agents-for-production>. Ảnh chụp các slide (thành phần, độ trễ, turn detection, context manager, interrupt handler) ở trang Notion của team "Voice Agent".
- LiveKit turn detector: <https://docs.livekit.io/agents/logic/turns/turn-detector.md>; danh sách ngôn ngữ của package `livekit-plugins-turn-detector` 1.3.3: <https://socket.dev/pypi/package/livekit-plugins-turn-detector/overview/1.3.3> (chưa đối chiếu với bảng trong docs chính thức).
- Smart Turn v3 (Pipecat / Daily): <https://www.daily.co/blog/announcing-smart-turn-v3-with-cpu-inference-in-just-12ms/>, <https://github.com/pipecat-ai/smart-turn> (tiếng Việt nằm trong danh sách ngôn ngữ của v3; độ chính xác tiếng Việt chưa kiểm).
- VieNeu-TTS: <https://github.com/pnnbao97/VieNeu-TTS>, `docs/streaming.md` trong repo đó (số TTFA CPU / GPU do tác giả công bố). Số của team đo lại ở mục 5.
- ASR: `docs/architecture/voice/asr-benchmark.md` (Whisper Turbo là mặc định từ 24/11; số trong file này phần lớn là PhoWhisper-small).
