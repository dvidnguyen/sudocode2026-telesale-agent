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
| `TYPESAFE_API_KEY` | guard lớp 2 (Jev), có trong cấu hình đo (mục 4.1); không có key thì Jev bỏ qua, chạy web UI thì đặt `HARNESS_JUDGE=off` |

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

Đã cài xong (mục 2), Postgres + Qdrant đang chạy (`docker compose up -d --wait`), index chính sách đã tạo. Mỗi kịch bản chạy trên một schema Postgres riêng rồi xoá, nên baseline thật sự không có bộ nhớ.

### 4.1 Cấu hình hệ thống khi đo

Số trong báo cáo đo **đúng hệ thống như khi chạy thật**, cấu hình ghi trong [`config/runtime.json`](config/runtime.json) (cùng nội dung với cấu hình gateway dùng). Đặt `HARNESS_RUNTIME=config/runtime.json` thì `run_eval.py` dựng agent theo file này thay vì theo `.env`:

| Thành phần | Giá trị |
|---|---|
| Agent | `openai/gpt-4.1-mini` |
| Decider (nhận diện khách), observer (trích câu hỏi / claim cho trace), extractor (ghi bộ nhớ cuối cuộc) | `openai/gpt-4o-mini` |
| Guard lớp 2 (TypeSafe Jev `jev-1.14.0`) | verify `shadow` (chỉ ghi), approve `on` (chặn tạo đơn / chuyển máy / xoá dữ liệu không có căn cứ) |
| RAG chính sách | `sparse_colbert` qua MCP |
| Câu chờ trước tool, bộ nhớ dài hạn | bật (`baseline_no_memory` chỉ tắt bộ nhớ, mọi thứ khác giống hệt) |
| Bài học C.5 | tắt (`HARNESS_LESSONS` không đặt) |

`.env` cần `OPENAI_API_KEY` và `TYPESAFE_API_KEY`. Không có `TYPESAFE_API_KEY` thì Jev không chặn được gì (mỗi lần gọi lỗi, agent chạy tiếp), kết quả sẽ khác số báo cáo ở các ca tạo đơn.

### 4.2 Hai cấu hình, chấm bằng script BTC

```bash
export HARNESS_RUNTIME=config/runtime.json
S=BTC-Data-Vong1-TEAMS/test_set/public_sample          # bộ ẩn: thư mục kịch bản của BTC
uv run --no-sync python run_eval.py --scenarios $S --config full --parallel 1 --out runs/full.jsonl
uv run --no-sync python run_eval.py --scenarios $S --config baseline_no_memory --parallel 1 --out runs/baseline.jsonl

# Số chính thức: script của BTC
uv run --no-sync python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios $S --trace runs/full.jsonl --baseline runs/baseline.jsonl --out runs/report.json
# Thêm: bảng A.6 kèm ngưỡng M1, Tool-Call Accuracy, độ trễ, danh sách ca sai; chi phí mỗi cuộc
uv run --no-sync python -m eval.runners.score --scenarios $S --full runs/full.jsonl --baseline runs/baseline.jsonl --out runs/report.json --md runs/report.md
uv run --no-sync python -m eval.runners.cost runs/full.jsonl --price-in 0.40 --price-out 1.60 --price-cached 0.10 --md runs/cost.md
```

- `--parallel 1` để độ trễ hợp lệ (chạy song song làm TTFT / total tăng). Lượt chốt cuộc BTC thêm từ 11/2026 luôn chạy; `--no-closing-turn` để tắt.
- Log đầu mỗi lượt in dòng `== runtime=… roles=… judge verify=shadow approve=on`: kiểm dòng này để chắc đang đo đúng cấu hình.
- Chạy vài kịch bản: thêm `--only J093,J094`. Các tập của đội và vai trò: [docs/eval/how-to-run.md](docs/eval/how-to-run.md).

### 4.3 ASR trên audio của BTC (WER, CER, entity)

ASR chạy local bằng **whisper.cpp** (`whisper-server`, model Whisper large-v3-turbo ggml). Bộ rút entity gọi `openai/gpt-4.1-mini` một lần mỗi hội thoại (cần `OPENAI_API_KEY`; `--entities rules` để chạy không cần mạng, ít khóa hơn).

```bash
# 1. Cài một lần: whisper-server (macOS: brew install whisper-cpp; Linux / Windows: build https://github.com/ggml-org/whisper.cpp)
bash scripts/setup_voice.sh --yes --asr-backend whisper_cpp      # tải model ggml (~1,6 GB), ghi .env.voice
# 2. Bật ASR (đường dẫn model nằm trong .env.voice, ASR_CPP_MODEL)
whisper-server -m <ASR_CPP_MODEL> -l vi -bs 1 -bo 1 -sns --host 127.0.0.1 --port 8012 &
# 3. Thư mục <dir> có audio/<id>.wav và ground_truth.json → <dir>/hypotheses.json
PYTHONPATH=. uv run --no-sync python -m eval.runners.asr_hypotheses --asr-dir <dir>
# 4. Chấm: thêm --asr <dir> vào lệnh reference_eval.py ở mục 4.2
uv run --no-sync python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios $S --trace runs/full.jsonl --asr <dir>
```

File của đội cho D01–D04: `data/asr_btc/hypotheses.json` (WER 11,1%, CER 5,5%, entity 86,2%: [báo cáo ASR](docs/eval/reports/2026-11-28/asr-whisper-cpp.md)).

- **Bộ test ASR của đội** (202 WAV, ~1 GB, không nằm trong git): `bash scripts/download_asr_audio.sh`; chạy và chấm: `uv run --no-sync python -m eval.runners.run_asr`, `score_asr` ([docs/architecture/voice/asr-benchmark.md](docs/architecture/voice/asr-benchmark.md)).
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
