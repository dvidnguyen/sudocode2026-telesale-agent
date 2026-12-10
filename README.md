# Harness Agent Telesale

![Alomi: agent telesale tiếng Việt nhớ từng khách hàng](docs/assets/alomi-poster.png)

Agent bán hàng qua điện thoại và chat bằng tiếng Việt, nhớ khách qua nhiều phiên và nhiều kênh (dự án SUDO CODE 2026, vòng 1). Mọi cuộc gọi đi qua `CallAgent` (`app.py`): `start_call` → `respond` mỗi lượt → `end_call`.

- **Khách gọi lại:** nhận diện qua SĐT / Zalo / Facebook, nạp Call Brief và mở đầu bằng xác nhận tiếp nối.
- **Bộ nhớ ba tầng:** ngữ cảnh lượt hiện tại, tóm tắt từng cuộc, hồ sơ khách; khách đổi ý thì giá trị cũ bị vô hiệu.
- **Tool qua MCP:** bốn server (catalog, order, memory, knowledge) bọc logic tool tham chiếu của BTC.
- **An toàn:** giá và khuyến mãi chỉ lấy từ tool, trả lời chính sách bám tài liệu (RAG), che thông tin cá nhân, chuyển người thật khi cần.
- **Đánh giá và cải tiến:** chạy hệ thống và baseline không bộ nhớ trên cùng bộ test; bổ sung tài liệu và bài học qua bước duyệt.

**Kết quả đánh giá** ([eval/reports/README.md](eval/reports/README.md)):

- [Harness](eval/reports/README.md#1-harness): chỉ số của agent, so với baseline không bộ nhớ, RAG.
- [ASR](eval/reports/README.md#2-asr): WER, CER, thực thể.
- [Voice](eval/reports/README.md#3-voice): TTFA, phiên đồng thời.

Phân tích ca sai, khó khăn và cải tiến: [docs/eval/bao-cao-danh-gia.md](docs/eval/bao-cao-danh-gia.md).

Mọi lệnh chạy từ thư mục gốc repo.

## 1. Yêu cầu

- macOS Apple Silicon, Linux x86_64 hoặc Windows x86_64 (Windows chạy mọi lệnh bằng **Git Bash**).
- Python ≥ 3.11 và [uv](https://docs.astral.sh/uv/), Docker đang chạy, Node ≥ 20.12 và pnpm (cho web UI).
- LLM gọi qua API; embedding, ASR và TTS chạy trên máy.

| Phần cứng | |
|---|---|
| Máy đã chạy | MacBook Pro M1 Pro, RAM 32 GB |
| Chat và đánh giá | Ước lượng 4 nhân, RAM 8 GB, không cần GPU (chưa thử trên máy 8 GB). Ổ trống ≥ 10 GB |
| Gọi thoại | Ước lượng Apple Silicon hoặc GPU NVIDIA, RAM 16 GB. Thêm khoảng 4,5 GB ổ đĩa |

Dung lượng đo trên macOS: `.venv` 1,5 GB, `BAAI/bge-m3` 4,3 GB, image Postgres và Qdrant 0,7 GB, `ui/node_modules` 0,6 GB; voice thêm model ggml 1,6 GB, Whisper (transformers) 1,5 GB, VieNeu-TTS 1,3 GB. Máy chỉ có CPU chạy embedding chậm hơn nên độ trễ mỗi lượt tăng.

## 2. Cài đặt

```bash
bash scripts/install.sh      # .venv, thư viện, .env, Docker, bảng bộ nhớ
pnpm --dir ui install        # web UI
```

`install.sh` tạo `.env` từ [`.env.example`](.env.example). Mỗi biến một dòng; không commit file này.

### Chấm bài (BTC)

Chỉ cần điền key; các biến còn lại giữ giá trị có sẵn trong `.env.example`.

| Biến | Việc cần làm |
|---|---|
| `OPENAI_API_KEY` | điền |
| `TYPESAFE_API_KEY` | điền (guard lớp 2, TypeSafe Jev) |
| `OPENAI_BASE_URL` | chỉ khi dùng endpoint OpenAI riêng |
| `HARNESS_RUNTIME` | giữ `config/runtime.json`: model từng vai, chế độ guard, RAG |
| `HARNESS_POSTGRES_URI`, `QDRANT_URL` | giữ nguyên nếu chạy bằng `compose.yaml`; đổi thì ghi vào `.env`, không chỉ `export` |

Muốn đổi model hoặc nhà cung cấp cho lượt chấm: sửa `config/runtime.json`. `HARNESS_PROVIDER` và `OPENAI_MODEL` không đổi model của lượt chấm. Không cần `AUTH_JWT_SECRET`, Node hay phần voice.

### Phát triển và chạy web UI (đội)

| Biến | Dùng cho |
|---|---|
| `HARNESS_PROVIDER`, `OPENAI_MODEL` / `DEEPSEEK_*` / `VLLM_*` | model của web UI và CLI (`openai`, `deepseek`, `vllm`) |
| `AUTH_JWT_SECRET` | bắt buộc cho web UI: `uv run --no-sync python -c "import secrets; print(secrets.token_hex(32))"` |
| `AUTH_REQUIRED` | `true` thì phải đăng nhập (`harness-user add …`) |
| `HARNESS_JUDGE` | không có key TypeSafe thì đặt `off` |
| `.env.voice` | cấu hình voice theo máy, `setup_voice.sh` tự ghi |
| `GOOGLE_*`, `LANGSMITH_*`, `SIM_*` | tuỳ chọn: Calendar / Sheets, tracing, sinh dữ liệu |

Khởi tạo dữ liệu và kiểm tra:

```bash
bash scripts/init_data.sh                                   # Postgres + Qdrant, bảng bộ nhớ, index chính sách
uv run --no-sync python scripts/check_env.py --ping
```

| Dữ liệu | Cách nạp |
|---|---|
| Bảng bộ nhớ (Postgres) | `init_data.sh`; chạy lại không xoá dữ liệu cũ |
| Chính sách BTC và tài liệu đội bổ sung (`knowledge/approved/`) | `init_data.sh` tạo lại index Qdrant; lần đầu tải `BAAI/bge-m3` |
| Catalog, khuyến mãi, tồn kho, CRM | không cần nạp, tool đọc thẳng `BTC-Data-Vong1-TEAMS/catalog/` |
| Hội thoại của đội (agent không cần để chạy) | có sẵn ở `data/dev/`, xem [mô tả dataset](docs/data-simulator/dataset-report.md) |
| Audio ASR của đội (tuỳ chọn) | `bash scripts/download_asr_audio.sh` (Hugging Face, công khai) |

## 3. Chạy

```bash
docker compose up -d --wait    # Postgres + Qdrant
```

### 3.1 Web UI (chat)

Mỗi lệnh một terminal:

```bash
uv run --no-sync harness-api   # server :8000
```

```bash
pnpm --dir ui dev              # UI :3000
```

Mở `http://localhost:3000`.

### 3.2 Gọi thoại

Tắt hai lệnh ở mục 3.1, vì `run_voice.sh` tự bật server và UI.

```bash
brew install whisper-cpp               # chỉ macOS: nhận giọng nhanh hơn
bash scripts/setup_voice.sh --yes      # cài một lần
bash scripts/run_voice.sh              # mỗi lần dùng
```

Mở `http://localhost:3000/call`. Cấu hình theo máy và GPU: [docs/commands.md](docs/commands.md).

## 4. Đánh giá theo yêu cầu của BTC

Một lệnh làm hết (cài đặt, khởi tạo dữ liệu, chạy có và không bộ nhớ, chấm):

```bash
bash scripts/run_btc.sh --scenarios <thư mục kịch bản>     # bỏ --scenarios = 5 kịch bản mẫu của BTC
```

Kết quả ở `runs/btc-<giờ>/`: `trace.jsonl`, `trace_baseline.jsonl`, `report.md`, `report_btc.json`, `cost.md`. Đã cài rồi thì thêm `--skip-install`; xem trước các lệnh bằng `--dry-run`.

Chạy từng bước (đã cài, Postgres + Qdrant đang chạy; trong `.venv` hoặc thêm `uv run --no-sync` ở đầu):

```bash
export HARNESS_RUNTIME=config/runtime.json
python run_eval.py --scenarios <dir> --config full --parallel 1 --out trace.jsonl
python run_eval.py --scenarios <dir> --config baseline_no_memory --parallel 1 --out baseline.jsonl
python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios <dir> --trace trace.jsonl --baseline baseline.jsonl
```

Hai cấu hình chỉ khác bộ nhớ dài hạn. Mỗi kịch bản chạy trên một schema Postgres riêng rồi xoá.

### Model của từng thành phần

Vai LLM và guard đọc từ [`config/runtime.json`](config/runtime.json). Key và endpoint đọc từ biến môi trường; repo không chứa key.

| Thành phần | Nhà cung cấp / model | Chạy ở |
|---|---|---|
| Agent | OpenAI `gpt-4.1-mini` | API |
| Nhận diện khách, trích câu hỏi / claim cho trace, ghi bộ nhớ | OpenAI `gpt-4o-mini` | API |
| Guard lớp 2 | TypeSafe `jev-1.14.0`: chặn câu trả lời rủi ro và thao tác ghi không có căn cứ | API |
| Embedding + rerank | `BAAI/bge-m3` (ColBERT), `Qdrant/bm25` | trên máy, tự tải khi tạo index |
| ASR | Whisper large-v3-turbo (`whisper.cpp` hoặc `transformers`) | trên máy, `setup_voice.sh` tải |
| Rút entity ASR | OpenAI `gpt-4.1-mini` | API |
| TTS | VieNeu-TTS v3 Turbo | trên máy, `setup_voice.sh` tải |
| Lọc nhiễu, phát hiện tiếng nói | DeepFilterNet3, Silero VAD | trên máy, `setup_voice.sh` tải |

### ASR trên audio (WER, CER, entity)

```bash
bash scripts/setup_voice.sh --yes --asr-backend whisper_cpp      # một lần; ghi đường dẫn model vào .env.voice
whisper-server -m <ASR_CPP_MODEL> -l vi -bs 1 -bo 1 -sns --host 127.0.0.1 --port 8012 &
# <asr_dir> gồm audio/<id>.wav và ground_truth.json → ghi <asr_dir>/hypotheses.json
PYTHONPATH=. uv run --no-sync python -m eval.runners.asr_hypotheses --asr-dir <asr_dir>
# chấm: thêm --asr <asr_dir> vào lệnh reference_eval.py ở trên
```

`whisper-server` trên macOS: `brew install whisper-cpp`; Linux và Windows: build từ [whisper.cpp](https://github.com/ggml-org/whisper.cpp).

Chi phí, các tập kịch bản của đội và lỗi thường gặp: [docs/eval/how-to-run.md](docs/eval/how-to-run.md).

## 5. Tài liệu

| Cần đọc | Mở |
|---|---|
| Sơ đồ kiến trúc (tổng thể, harness, bộ nhớ, RAG, MCP, voice) | [docs/architecture/README.md](docs/architecture/README.md) |
| Kiến trúc tổng thể, quyết định thiết kế | [docs/architecture/overview/README.md](docs/architecture/overview/README.md) |
| Vòng lặp harness: một lượt, một cuộc gọi | [docs/architecture/harness/README.md](docs/architecture/harness/README.md) |
| Thiết kế bộ nhớ | [docs/architecture/memory/README.md](docs/architecture/memory/README.md) |
| Danh sách tool và MCP | [docs/architecture/mcp/README.md](docs/architecture/mcp/README.md) |
| RAG tài liệu chính sách | [docs/architecture/rag/README.md](docs/architecture/rag/README.md) |
| Gọi thoại (voice agent) | [docs/architecture/voice/README.md](docs/architecture/voice/README.md) |
| Dataset: cách sinh, phân bố, hạn chế, thông tin cá nhân | [docs/data-simulator/dataset-report.md](docs/data-simulator/dataset-report.md) |
| Kết quả đánh giá (harness, ASR, voice) | [eval/reports/README.md](eval/reports/README.md) |
| Báo cáo đánh giá | [docs/eval/bao-cao-danh-gia.md](docs/eval/bao-cao-danh-gia.md) |
| Cấu trúc repo | [docs/REPO_GUIDE.md](docs/REPO_GUIDE.md) |
| Mục lục tài liệu, lệnh chi tiết | [docs/README.md](docs/README.md), [docs/commands.md](docs/commands.md) |

## Kiểm thử

```bash
uv run --no-sync python -m pytest -q
uv run --no-sync ruff check .
```

Nhóm test C.5 cần database riêng: [docs/commands.md](docs/commands.md).

## Quy ước

- Không sửa `BTC-Data-Vong1-TEAMS/`.
- Không commit `.env`, `.env.voice`, log, cache hay file sinh tạm.
- Thêm hoặc đổi thư mục cấp 1–2 thì cập nhật `docs/REPO_GUIDE.md`.
