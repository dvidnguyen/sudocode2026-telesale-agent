# sudocode2026-telesale-agent

Agent telesale / call-center cho SUDO CODE 2026 vòng 1. Agent nhận diện khách, nhớ khách qua nhiều cuộc gọi, gọi tool của BTC, trả lời bám policy (RAG) và có guard chặn giá bịa hoặc lộ thông tin nội bộ. Một cuộc gọi đi qua `CallAgent` (`app.py`): `start_call` → `respond` (mỗi lượt) → `end_call`.

Mọi lệnh chạy từ thư mục gốc repo.

## 1. Yêu cầu

- macOS Apple Silicon, Linux x86_64 hoặc Windows x86_64 (Windows: chạy mọi lệnh bằng **Git Bash**, không dùng PowerShell / CMD)
- Python ≥ 3.11 và [uv](https://docs.astral.sh/uv/); Docker đang chạy; Node ≥ 20.12 và pnpm (cho web UI)
- Ổ đĩa trống khoảng 5 GB, thêm khoảng 2 GB nếu dùng voice

## 2. Cài đặt

```bash
bash scripts/install.sh      # .venv, thư viện, .env, Docker, bảng memory
uv pip install "FlagEmbedding>=1.3.5,<2" "qdrant-client>=1.15,<2" fastembed pyvi   # RAG
pnpm --dir ui install        # web UI
```

Điền `.env` (không commit, không dán key vào chat / PR; mỗi biến một dòng):

| Biến | Ghi chú |
|---|---|
| `HARNESS_PROVIDER` | `openai`, `deepseek` hoặc `vllm` |
| `OPENAI_API_KEY` / `DEEPSEEK_API_KEY` | key của provider đang dùng |
| `AUTH_JWT_SECRET` | cho web UI: `uv run --no-sync python -c "import secrets; print(secrets.token_hex(32))"` |
| `TYPESAFE_API_KEY`, `HARNESS_JUDGE` | tuỳ chọn: guard lớp 2; không có key thì đặt `HARNESS_JUDGE=off` |

Rồi tạo index chính sách (lần đầu vài phút vì tải model) và kiểm tra:

```bash
uv run --no-sync python -m core.knowledge.sparse_colbert.impl.indexer
uv run --no-sync python scripts/check_env.py --ping
```

Lệnh Python viết dạng `uv run --no-sync …` nên không cần bật venv.

## 3. Chạy

Bật Postgres + Qdrant trước: 

```bash
docker compose up -d --wait
```

### 3.1 Web UI + server (chat)

Mỗi lệnh một terminal:

```bash
uv run --no-sync harness-api   # server :8000
```

```bash
pnpm --dir ui dev              # UI :3000
```

Mở `http://localhost:3000`.

### 3.2 Muốn gọi thoại (voice)

Tắt hai lệnh ở mục 3.1 (nếu đang chạy), vì `run_voice.sh` tự bật cả UI và server.

**Bước 1, cài voice (một lần).**

Chỉ Mac: chạy lệnh này trước để nhận giọng nhanh hơn (Windows, Linux bỏ qua):

```bash
brew install whisper-cpp
```

Tất cả các máy os

```bash
bash scripts/setup_voice.sh --yes
```

**Bước 2, chạy (mỗi lần dùng):**

```bash
bash scripts/run_voice.sh
```

Mở `http://localhost:3000/call`. Bấm Ctrl-C để tắt. Cấu hình theo máy, GPU, `whisper.cpp`: [docs/commands.md](docs/commands.md).

### 3.3 Test

```bash
uv run --no-sync python -m pytest -q
uv run --no-sync ruff check .
```

Test C.5 và gọi trên terminal: [docs/commands.md](docs/commands.md).

## 4. Chạy theo yêu cầu của BTC

Đã cài xong (mục 2). Cần `.env` có provider + key, Postgres đang chạy; RAG tự bật khi có Qdrant + index (`--rag none` để tắt). Mỗi kịch bản chạy trên một schema Postgres riêng rồi xoá.

```bash
# 1. Chạy kịch bản ở hai cấu hình (có và không bộ nhớ), ra trace JSONL
uv run --no-sync python run_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --config full --out runs/full.jsonl
uv run --no-sync python run_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --config baseline_no_memory --out runs/baseline.jsonl

# 2. Chấm bằng script BTC (số chính thức)
uv run --no-sync python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --trace runs/full.jsonl --baseline runs/baseline.jsonl --out runs/report.json

# Hoặc chấm và in bảng A.6 kèm ngưỡng M1, số đo thêm, danh sách ca sai
uv run --no-sync python -m eval.runners.score --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --full runs/full.jsonl --baseline runs/baseline.jsonl --out runs/report.json
```

- **Chạy một vài kịch bản**: thêm `--only J093,J094`. Muốn chạy tập khác thì đổi `--scenarios` (ví dụ `eval/testsets/public`, tập team sửa lỗi; các tập và vai trò của chúng ở [docs/eval/how-to-run.md](docs/eval/how-to-run.md)).
- **Latency hợp lệ** cần `--parallel 1`; lượt chốt cuộc BTC thêm từ 11/2026 tắt bằng `--no-closing-turn`.
- **Audio private / D01–D04**: `PYTHONPATH=. uv run --no-sync python -m eval.runners.asr_hypotheses --asr-dir <thư mục có audio/ và ground_truth.json>` ghi `hypotheses.json`, rồi thêm `--asr <thư mục>` vào lệnh `reference_eval.py` ở trên (cần `bash scripts/setup_voice.sh --yes` để có ASR).
- **Bộ test ASR** (202 WAV, ~1 GB, không nằm trong git): `bash scripts/download_asr_audio.sh`; chạy và chấm ASR: `uv run --no-sync python -m eval.runners.run_asr`, `score_asr` (xem [docs/architecture/voice/asr-benchmark.md](docs/architecture/voice/asr-benchmark.md)).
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
| Lệnh chi tiết còn lại (voice, test C.5, harness-chat, simulator, feedback M1, Knowledge Gap Loop, vLLM) | [docs/commands.md](docs/commands.md) |

## Quy ước

- Dữ liệu nguồn bám `BTC-Data-Vong1-TEAMS/` (không sửa). Không đưa đáp án hay nhãn eval vào journey sheet.
- Không commit `.env`, `.env.voice`, log, cache hay file sinh tạm.
- Thêm hoặc đổi thư mục cấp 1-2 thì cập nhật `docs/REPO_GUIDE.md`.
