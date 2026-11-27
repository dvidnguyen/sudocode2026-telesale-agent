# sudocode2026-telesale-agent

Agent telesale / call-center cho SUDO CODE 2026 vòng 1. Agent nhận diện khách, nhớ khách qua nhiều cuộc gọi, gọi tool của BTC, trả lời bám policy (RAG) và có guard chặn giá bịa hoặc lộ thông tin nội bộ. Một cuộc gọi đi qua `CallAgent` (`app.py`): `start_call` → `respond` (mỗi lượt) → `end_call`.

Mọi lệnh chạy từ thư mục gốc repo.

## 1. Yêu cầu

Hệ điều hành đang hỗ trợ:

- macOS chip Apple Silicon (M1 trở lên)
- Linux x86_64
- Windows x86_64

Công cụ:

- Python ≥ 3.11 và [uv](https://docs.astral.sh/uv/)
- Docker (đang chạy), để bật Postgres (memory) và Qdrant (RAG)
- Node ≥ 20.12 và pnpm (chỉ cho web UI)
- Khoảng 5 GB ổ đĩa (venv + model BGE-M3 ~2,3 GB tự tải lần đầu). Voice thêm ~2 GB (ASR + TTS)

<details>
<summary>Windows</summary>

Cài [Git for Windows](https://git-scm.com/download/win) và Docker Desktop. Chạy **mọi lệnh trong README bằng Git Bash** (không dùng PowerShell / CMD).

</details>

Mọi lệnh dùng cú pháp bash, giống nhau trên ba hệ điều hành; chỗ nào khác thì có menu xổ xuống ngay dưới lệnh.

## 2. Cài đặt và biến môi trường

```bash
bash scripts/install.sh      # .venv, thư viện Python, .env từ .env.example, Docker, bảng memory
```

Bật venv (làm lại ở mỗi terminal mới):

```bash
source .venv/bin/activate
```

<details>
<summary>Windows</summary>

```bash
source .venv/Scripts/activate
```

</details>

Cài thư viện RAG và web UI:

```bash
uv pip install "FlagEmbedding>=1.3.5,<2" "qdrant-client>=1.15,<2" fastembed pyvi   # RAG
pnpm --dir ui install        # web UI
```

Cấu hình nằm ở hai file ở thư mục gốc, không file nào được commit:

| File | Chứa gì | Ai ghi |
|---|---|---|
| `.env` | Key và cài đặt của gateway, agent và web UI, giống nhau trên mọi hệ điều hành (mẫu `.env.example`) | Bạn |
| `.env.voice` | Cài đặt voice theo máy: ASR, thiết bị, TTS, giọng | `scripts/setup_voice.sh` |

Trùng biến thì thứ tự ưu tiên khi chạy gateway: biến đã export trong shell, rồi `.env.voice`, rồi `.env`.

Điền `.env` (không dán key vào chat / PR):

| Biến | Ghi chú |
|---|---|
| `HARNESS_PROVIDER` | `openai`, `deepseek` hoặc `vllm`: model cho agent, observer, extractor |
| `OPENAI_API_KEY` / `DEEPSEEK_API_KEY` | key của provider đang dùng; model đặt bằng `OPENAI_MODEL` (mẫu `gpt-4o-mini`) / `DEEPSEEK_MODEL` |
| `OPENAI_MAX_OUTPUT_TOKENS` | mẫu `4000`; gpt-4o-mini tối đa 16384, đặt cao hơn thì agent chỉ xin lỗi |
| `HARNESS_POSTGRES_URI` | giá trị mẫu khớp `compose.yaml` |
| `AUTH_JWT_SECRET` | chỉ khi chạy web UI: tạo bằng lệnh dưới |
| `TYPESAFE_API_KEY`, `HARNESS_JUDGE` | tuỳ chọn: guard lớp 2 (Jev). Mẫu đặt `on`; không có key thì đặt `off` |

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Mỗi biến một dòng, không viết comment cùng dòng với giá trị. Kiểm tra đủ key và dịch vụ (không in key):

```bash
python scripts/check_env.py --ping
```

vLLM qua SSH tunnel, GPU Manager và các biến khác: [docs/commands.md](docs/commands.md).

## 3. Chạy từng phần

**3.1 Postgres + Qdrant và index RAG** (index 99 chunk chính sách, lần đầu vài phút vì tải BGE-M3):

```bash
docker compose up -d --wait
python -m core.knowledge.sparse_colbert.impl.indexer
```

**3.2 Call trên terminal** (tuỳ chọn; khách C001; gõ câu của khách, `/quit` để kết thúc và ghi memory):

```bash
harness-chat --phone 0984726714
```

**3.3 Web UI** (UI ở :3000, mỗi cái một terminal; sửa `.env` thì restart gateway):

```bash
pnpm --dir ui dev
```

Thử nhanh một cuộc qua UI → gateway → agent: `python scripts/smoke_e2e.py`.

**3.4 Server** port 8000:

```bash
harness-api
```

Chạy riêng `harness-api` không bật TTS và `whisper-server`. Cần gọi thoại thì dùng `run_voice.sh` (mục 3.5); nếu `.env.voice` đang đặt `ASR_BACKEND=whisper_cpp` mà không có `whisper-server`, mọi lượt thoại đều lỗi nhận giọng.

**3.5 Gọi thoại (voice)**: cài một lần, rồi bật cả TTS, gateway, ASR và UI:

```bash
bash scripts/setup_voice.sh --yes
bash scripts/run_voice.sh
```

`setup_voice.sh` ghi `.env.voice`; chạy lại thì giữ backend ASR, cài đặt `whisper.cpp` và công tắc prompt đang có (bản cũ lưu ở `.env.voice.bak`, dòng bạn tự thêm khác thì chép lại từ đó).

`setup_voice.sh` tự nhận máy và chọn cấu hình. Muốn chọn tay thì thêm `--profile`:

| Máy | `--profile` | ASR | TTS |
|---|---|---|---|
| macOS Apple Silicon | `mac` | GPU của Mac | CPU |
| Linux / Windows có card NVIDIA | `gpu` | CUDA | CUDA |
| Linux / Windows không có GPU | `cpu` (máy yếu: `cpu-low`) | CPU, chậm hơn | CPU |

<details>
<summary>Linux server có card NVIDIA, cài từ đầu</summary>

Một script lo cả công cụ hệ thống, venv, torch CUDA, Docker và voice (thay cho `install.sh` + `setup_voice.sh`):

```bash
bash scripts/setup_gpu.sh
```

</details>

<details>
<summary>ASR nhanh hơn bằng whisper.cpp (Mac: tự bật nếu đã cài)</summary>

Cùng model Whisper large-v3-turbo, chạy qua `whisper-server`. Đo trên MacBook M1 Pro: trung vị 809 ms so với 1437 ms mỗi câu, WER 9,1% so với 8,5% ([báo cáo](docs/eval/reports/2026-11-27-voice-latency.md)). Mới chạy trên macOS; Linux / Windows chưa thử (cần tự build `whisper-server` và đưa vào `PATH`).

Cài trước khi chạy `setup_voice.sh` lần đầu thì script tự chọn `whisper.cpp` và tự tải model (~1,6 GB):

```bash
brew install whisper-cpp
```

Máy đã setup bằng cách cũ thì chuyển một lần:

```bash
bash scripts/setup_voice.sh --yes --asr-backend whisper_cpp
```

Đã có sẵn file ggml thì thêm `--asr-cpp-model <đường dẫn>`. `run_voice.sh` tự bật `whisper-server` ở cổng 8012 (log `logs/voice/asr.log`). Backend này không dùng prompt từ vựng. Quay lại cách cũ: `bash scripts/setup_voice.sh --yes --asr-backend whisper_turbo`.

</details>

`run_voice.sh` đã bật cả UI (:3000) và gateway (:8000): **bỏ qua mục 3.3 và 3.4**, nếu đang chạy thì tắt trước để không trùng cổng (script có thể báo sẵn sàng trong khi bạn đang dùng tiến trình cũ). Vẫn cần `docker compose up -d --wait` (mục 3.1).

Mở `http://localhost:3000/call` , nhập SĐT, bấm Gọi. Muốn thử lớp xử lý giọng mới (server cắt lượt bằng DFN3 + Silero, `core/voice/stream`): mở `http://localhost:3000/test-console` → **Gọi thoại** → **Xử lý giọng đầu vào: Lớp mới (server)**, hoặc chọn **Lớp cũ (trình duyệt)** để so. `setup_voice.sh` đã tải sẵn hai model đó; thêm `VOICE_RECORD=true` vào `.env` nếu muốn mỗi cuộc gọi được ghi âm kèm số đo vào `data/voice_calls/`. Mọi profile dùng Whisper large-v3-turbo; không có `whisper.cpp` thì chạy qua `transformers`, kèm prompt theo domain (cấu hình ở `.env.voice`; máy CPU chạy chậm hơn). Test riêng ASR hoặc TTS, đo độ trễ, xử lý lỗi: [docs/architecture/voice/voicestream/README.md](docs/architecture/voice/voicestream/README.md).

**3.6 Test:**

```bash
python -m pytest -q
ruff check .
```

Test cần `.env` có key của provider đang dùng. Nhóm C.5 (`tests/test_c5*.py`, `tests/test_knowledge_gap.py`) cần thêm một database Postgres riêng để thử, không có thì báo lỗi `HARNESS_POSTGRES_URI is required`: đặt biến `C5_TEST_POSTGRES_URI` trong shell (test tạo schema tạm rồi xoá; không đọc từ `.env`).

```bash
docker compose exec postgres createdb -U telesale telesale_test
```

```bash
C5_TEST_POSTGRES_URI=postgresql://telesale:telesale@127.0.0.1:5432/telesale_test python -m pytest -q
```

## 4. Chạy theo yêu cầu của BTC

Đã bật venv (mục 2). Cần `.env` có provider + key, Postgres đang chạy; RAG tự bật khi có Qdrant + index (`--rag none` để tắt). Mỗi kịch bản chạy trên một schema Postgres riêng rồi xoá.

```bash
# 1. Chạy kịch bản ở hai cấu hình (có và không bộ nhớ), ra trace JSONL
python run_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --config full --out runs/full.jsonl
python run_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --config baseline_no_memory --out runs/baseline.jsonl

# 2. Chấm bằng script BTC (số chính thức)
python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --trace runs/full.jsonl --baseline runs/baseline.jsonl --out runs/report.json

# Hoặc chấm và in bảng A.6 kèm ngưỡng M1, số đo thêm, danh sách ca sai
python -m eval.runners.score --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --full runs/full.jsonl --baseline runs/baseline.jsonl --out runs/report.json
```

- **Chạy một vài kịch bản**: thêm `--only J093,J094`. Muốn chạy tập khác thì đổi `--scenarios` (ví dụ `eval/testsets/public`, tập team sửa lỗi; các tập và vai trò của chúng ở [docs/eval/how-to-run.md](docs/eval/how-to-run.md)).
- **Latency hợp lệ** cần `--parallel 1`; lượt chốt cuộc BTC thêm từ 11/2026 tắt bằng `--no-closing-turn`.
- **Audio private / D01–D04**: `PYTHONPATH=. python -m eval.runners.asr_hypotheses --asr-dir <thư mục có audio/ và ground_truth.json>` ghi `hypotheses.json`, rồi thêm `--asr <thư mục>` vào lệnh `reference_eval.py` ở trên (cần `bash scripts/setup_voice.sh --yes` để có ASR).
- **Bộ test ASR** (202 WAV, ~1 GB, không nằm trong git): `bash scripts/download_asr_audio.sh`; chạy và chấm ASR: `python -m eval.runners.run_asr`, `score_asr` (xem [docs/architecture/voice/asr-benchmark.md](docs/architecture/voice/asr-benchmark.md)).
- Giao thức đo (tập nào dùng để làm gì, quy tắc báo số): [docs/eval/protocol.md](docs/eval/protocol.md). Kết quả từng lượt: [docs/eval/reports/](docs/eval/reports/).

## 5. Tài liệu

Bắt đầu ở [docs/README.md](docs/README.md); muốn biết thư mục nào để làm gì thì mở [docs/REPO_GUIDE.md](docs/REPO_GUIDE.md).

| Cần đọc | Mở |
|---|---|
| Kiến trúc tổng thể, quyết định thiết kế | [docs/architecture/overview/README.md](docs/architecture/overview/README.md) |
| Thiết kế bộ nhớ | [docs/architecture/memory/README.md](docs/architecture/memory/README.md) |
| Một cuộc gọi chạy qua những bước nào | [docs/architecture/pipeline/pipeline.md](docs/architecture/pipeline/pipeline.md) |
| Từng chủ đề kiến trúc (input, identity, MCP, RAG, voice, kèm sơ đồ) | [docs/architecture/README.md](docs/architecture/README.md) |
| Audio, ASR, gọi thoại realtime | [docs/architecture/voice/](docs/architecture/voice/) |
| Chạy và đọc đánh giá | [docs/eval/](docs/eval/README.md) |
| Kế hoạch và tiến độ | [docs/plan-tracking/](docs/plan-tracking/README.md) |
| Lệnh chi tiết còn lại (harness-chat, simulator, feedback M1, Knowledge Gap Loop, vLLM) | [docs/commands.md](docs/commands.md) |

## Quy ước

- Dữ liệu nguồn bám `BTC-Data-Vong1-TEAMS/` (không sửa). Không đưa đáp án hay nhãn eval vào journey sheet.
- Không commit `.env`, `.env.voice`, log, cache hay file sinh tạm.
- Thêm hoặc đổi thư mục cấp 1-2 thì cập nhật `docs/REPO_GUIDE.md`.
