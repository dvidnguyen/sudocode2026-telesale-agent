# sudocode2026-telesale-agent

Agent telesale / call-center cho SUDO CODE 2026 vòng 1. Agent nhận diện khách, nhớ khách qua nhiều cuộc gọi, gọi tool của BTC, trả lời bám policy (RAG) và có guard chặn giá bịa hoặc lộ thông tin nội bộ.

Một cuộc gọi đi qua `CallAgent` (`app.py`) theo 3 bước: `start_call` → `respond` (mỗi lượt) → `end_call`.

## Các phần trong repo

| Đường dẫn | Công dụng |
|---|---|
| `app.py` | `CallAgent`: lắp DB, graph và tools lại với nhau. Quản lý vòng đời một cuộc gọi |
| `gateway/cli.py` | Chat với agent trên terminal (`harness-chat`) |
| `core/identity/` | Biết ai đang nói: tra CRM lúc bắt máy, theo dõi lại từng lượt (chung SĐT, khách tự đọc số) |
| `core/loop/` | LangGraph: `perceive → retrieve → turn → tools ⇄ agent → guard`, prompt, 10 tool, guardrail |
| `core/memory/` | Long-term memory trên Postgres. Gồm Call Brief lúc bắt máy và consolidate lúc kết thúc cuộc |
| `core/rag_sparse_colbert/` | RAG policy đang dùng: BM25 + ColBERT rerank (BGE-M3) trên Qdrant |
| `core/rag_dense/`, `rag_hybric*/` | Các biến thể RAG đã thử, dùng để so sánh (`eval/reports/rag_comparison_report.md`) |
| `config/` | Đọc `.env`, cấu hình LLM provider |
| `contracts/schemas/` | Schema dùng chung: call_brief, handoff_brief, tools, trace_log |
| `BTC-Data-Vong1-TEAMS/` | Dữ liệu và mock tools của BTC (**không sửa**) và simulator sinh hội thoại (`simulator/`) |
| `docs/architecture/` | Thiết kế hiện hành: `harness-graph.md`, `identity.md`, `rag.md` |
| `eval/` | Báo cáo đánh giá RAG |
| `tests/`, `core/*/tests/` | Test cấp app và test của từng module |
| `AgentHarness/` | MVP cũ, không còn dùng (`run_eval.py` vẫn trỏ vào đây, xem Lưu ý) |

## Cài đặt

Cần Python ≥ 3.11, [uv](https://docs.astral.sh/uv/) và Docker.

```bash
# 1. Môi trường Python + thư viện chính (agent, test, simulator)
uv venv .venv --python ">=3.11"
uv pip install --python .venv/bin/python -e '.[dev]'

# 2. Thư viện RAG (chỉ cần khi bật RAG)
uv pip install --python .venv/bin/python "FlagEmbedding>=1.3.5,<2" "qdrant-client>=1.15,<2" fastembed pyvi

# 3. Biến môi trường: điền DEEPSEEK_API_KEY, các giá trị khác đã có mặc định
cp .env.example .env

# 4. Postgres: short-term (checkpoint) + long-term memory. Bảng được tạo khi agent chạy lần đầu
docker compose -f docker-compose.yml up -d --wait
```

Bật RAG (tùy chọn):

```bash
docker compose -f compose.yaml up -d --wait                 # Qdrant
.venv/bin/python -m core.rag_sparse_colbert.impl.ingest     # chia chunk từ policy/
.venv/bin/python -m core.rag_sparse_colbert.impl.indexer    # encode BGE-M3, ghi vào Qdrant (lần đầu tải model)
```

## Chạy

```bash
.venv/bin/pytest -q          # test, không cần API key
.venv/bin/harness-chat --help
```

`harness-chat` mở một cuộc gọi. Gõ câu của khách, gõ `/quit` để kết thúc. Khi thoát, `end_call` ghi cuộc gọi vào long-term memory.

```bash
# Khách quen gọi hotline (C001), chưa bật RAG
.venv/bin/harness-chat --phone 0984726714 --rag none

# Khách có lịch sử trong CRM (C031): agent mở đầu bằng Call Brief
.venv/bin/harness-chat --phone 0985003703 --rag none

# Hai người dùng chung một số (C034 Loan / C035 Dung): agent phải hỏi đang nói với ai
.venv/bin/harness-chat --phone 0958421083 --rag none

# Nhắn qua kênh Zalo / Facebook
.venv/bin/harness-chat --zalo-id zalo_hoa73 --rag none
.venv/bin/harness-chat --fb-id fb.hoa.479 --rag none

# Khách mới (số không có trong CRM), bật RAG (mặc định sparse_colbert, cần Qdrant + index)
.venv/bin/harness-chat --phone 0912345678
```

Các tùy chọn khác:
- `--on 2026-10-15`: ngày cuộc gọi. Mặc định là ngày tham chiếu của BTC. Giá, KM và tồn kho được tính theo ngày này.
- `--session-id <id>`: dùng lại một id để tiếp tục cuộc gọi đó từ checkpoint.
- Muốn thử khách quay lại: chạy cùng một SĐT hai lần, mỗi lần một session mới. Lần thứ hai agent nhận Call Brief từ lần thứ nhất.

Simulator sinh dữ liệu: xem `docs/simulator/run_120_conversations.md` (`sim-sample`, `sim-preflight`, `sim-batch`).

## Lưu ý (2026-11-06)

- `run_eval.py` (entry point BTC yêu cầu) và `harness-api` còn trỏ vào `AgentHarness`, hiện bị lỗi `ModuleNotFoundError`.
- `scripts/install.sh` đang lỗi. `docker compose up` không có `-f` sẽ chọn `compose.yaml` (Qdrant) thay vì Postgres, và bước tạo bảng còn import `core.loop.stores` (đã đổi thành `core.memory.connect`). Hãy cài theo các bước ở trên.
- `requirements.txt` không cài được (`fsspec` xung đột với `FlagEmbedding`). Bước 2 ở trên chỉ cài những gói RAG thật sự cần.

## Quy ước

- Dữ liệu nguồn bám `BTC-Data-Vong1-TEAMS/` (catalog, policy, schemas). Không đưa đáp án hay nhãn eval vào journey sheet.
- Không commit `.env`, log, cache hay file sinh tạm.
- Thêm hoặc đổi thư mục cấp 1-2 thì cập nhật bảng "Các phần trong repo".
