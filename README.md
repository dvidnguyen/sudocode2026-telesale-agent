# sudocode2026-telesale-agent

Agent telesale / call-center cho SUDO CODE 2026 vòng 1. Agent nhận diện khách, nhớ khách qua nhiều cuộc gọi, gọi tool của BTC, trả lời bám policy (RAG) và có guard chặn giá bịa hoặc lộ thông tin nội bộ.

Một cuộc gọi đi qua `CallAgent` (`app.py`) theo 3 bước: `start_call` → `respond` (mỗi lượt) → `end_call`.

Đọc tiếp: luồng xử lý đầy đủ `docs/architecture/pipeline.md` · MCP `docs/architecture/mcp.md` · audio từ kịch bản + bộ test ASR `docs/architecture/audio.md` · đầu vào audio + text `docs/architecture/input-pipeline.md` · so sánh ASR `docs/architecture/asr-benchmark.md` · cấu trúc repo `docs/REPO_GUIDE.md` · kế hoạch và tiến độ M1 `docs/plan-m1/`.

## Cài đặt và chạy

Hệ thống gồm core (agent `CallAgent`, MCP servers, memory trên Postgres, RAG trên Qdrant) và web UI (Next.js) gọi core qua gateway `harness-api`. Postgres và Qdrant chạy bằng Docker (`compose.yaml`).

### 1. Yêu cầu

- Python ≥ 3.11 và [uv](https://docs.astral.sh/uv/)
- Docker (Docker Desktop phải đang chạy)
- Node ≥ 20 và pnpm (chỉ cần cho web UI)
- Khoảng 5 GB ổ đĩa: venv và model BGE-M3 của RAG (~2,3 GB, tự tải lần đầu)

### 2. Cài thư viện

Mọi lệnh trong README chạy từ thư mục gốc repo. Mỗi dòng trong khối lệnh là một lệnh chạy được: dán cả khối hay từng dòng đều được. Khối lệnh không có comment vì zsh (shell mặc định của macOS) không coi `#` là comment khi dán vào terminal, phần sau `#` thành tham số và lệnh lỗi.

1. Tạo `.venv`, cài thư viện Python (`-e '.[dev]'`), tạo `.env` từ `.env.example`, bật Postgres + Qdrant bằng Docker và tạo bảng memory:

   ```bash
   bash scripts/install.sh
   ```

2. Thư viện RAG:

   ```bash
   uv pip install --python .venv/bin/python "FlagEmbedding>=1.3.5,<2" "qdrant-client>=1.15,<2" fastembed pyvi
   ```

3. Thư viện web UI (`--dir ui` chạy trong `ui/`, không cần `cd`):

   ```bash
   pnpm --dir ui install
   ```

`install.sh --no-db` chỉ cài Python, `--test` chạy pytest sau khi cài. Không có `uv` thì script dùng `python -m venv` + pip.

### 3. Biến môi trường

Có hai file: `.env` ở gốc repo (core, `install.sh` đã tạo từ `.env.example`) và `ui/.env.local` (web UI). Cả hai đã nằm trong `.gitignore`. Không commit key và không dán key vào issue hay PR. Tạo `ui/.env.local`:

```bash
cp ui/.env.example ui/.env.local
```

| Biến (`.env`) | Cần khi | Ghi chú |
|---|---|---|
| `HARNESS_PROVIDER` | luôn luôn | `deepseek` hoặc `openai`: model cho agent, observer, extractor và bước ghi memory cuối cuộc |
| `DEEPSEEK_API_KEY` / `OPENAI_API_KEY` | luôn luôn | key của provider đã chọn ở trên; model đặt bằng `DEEPSEEK_MODEL` / `OPENAI_MODEL` |
| `HARNESS_POSTGRES_URI` | luôn luôn | giá trị mẫu đã khớp `compose.yaml` |
| `HARNESS_RAG` | tuỳ chọn | `sparse_colbert` (mặc định, cần Qdrant + index) hoặc `none` |
| `TYPESAFE_API_KEY`, `HARNESS_JUDGE` | tuỳ chọn | guard lớp 2 bằng Jev; mặc định `HARNESS_JUDGE=off` thì không cần key |
| `AUTH_JWT_SECRET` | chạy web UI | `openssl rand -hex 32`; chép cùng giá trị sang `ui/.env.local` |

`ui/.env.local` cần ba biến: `API_URL=http://localhost:8000` (địa chỉ gateway), `AUTH_JWT_SECRET` (giống `.env`), `AUTH_REQUIRED=false` (`true` = phải đăng nhập; tạo tài khoản bằng `.venv/bin/harness-user add --username … --email … --role supervisor`).

Hai lưu ý khi sửa `.env`:
- Mỗi biến chỉ khai một dòng. Nếu một biến xuất hiện hai lần, dòng đầu tiên được dùng.
- Không viết comment cùng dòng với giá trị, vì phần comment sẽ bị đọc thành giá trị.

Kiểm tra môi trường trước khi chạy:

```bash
.venv/bin/python scripts/check_env.py --ping
```

Script không in giá trị key nào. Nó kiểm tra:
- Công cụ đã cài đủ chưa.
- Hai file env: secret hai bên có khớp không, có biến khai trùng dòng hoặc comment cùng dòng không.
- Provider đang được dùng đã có key chưa; `--ping` gọi thử provider bằng cách liệt kê model, không tốn token.
- Postgres, Qdrant, index RAG.

Thiếu gì thì script in cách sửa và trả exit code 1.

### 4. Khởi tạo dữ liệu

- **Postgres + Qdrant**: `docker compose up -d --wait`. `install.sh` đã chạy lệnh này lần đầu. Bảng short-term (checkpoint) và long-term memory được tạo khi cài hoặc khi agent chạy lần đầu.
- **Index RAG chính sách** (99 chunk từ `BTC-Data-Vong1-TEAMS/policy/` vào Qdrant). Lần đầu mất vài phút vì phải tải BGE-M3:

  ```bash
  .venv/bin/python -m core.rag_sparse_colbert.impl.indexer
  ```

  File `chunks.jsonl` đã có trong repo; khi sửa policy thì chạy `.venv/bin/python -m core.rag_sparse_colbert.impl.ingest` trước rồi index lại.
- **Catalog, CRM, KM, tồn kho**: đọc thẳng từ gói BTC qua mock tool (`mcp_servers/catalog/`), không cần seed.

### 5. Chạy core

1. Bật Postgres + Qdrant (bỏ qua nếu đang chạy):

   ```bash
   docker compose up -d --wait
   ```

2. Chạy test, không cần API key:

   ```bash
   .venv/bin/pytest -q
   ```

3. Một cuộc gọi trên terminal với khách C001. Gõ câu của khách, gõ `/quit` để kết thúc và ghi memory:

   ```bash
   .venv/bin/harness-chat --phone 0984726714
   ```

4. Lệnh chấm của BTC: chạy kịch bản ở hai cấu hình, ra trace JSONL (chi tiết ở mục "Đánh giá"):

   ```bash
   .venv/bin/python run_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --config full --out runs/full.jsonl
   .venv/bin/python run_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --config baseline_no_memory --out runs/baseline.jsonl
   ```

   Dạng `python run_eval.py …` trong README của BTC chạy giống hệt sau khi `source .venv/bin/activate`.

### 6. Chạy web UI

Gateway và web UI mỗi cái giữ một terminal, cả hai mở ở thư mục gốc repo.

1. Terminal 1, gateway ở http://127.0.0.1:8000. Đợi dòng `Uvicorn running` (khoảng 20–40 s để nạp BGE-M3); lệnh giữ terminal, không trả lại dấu nhắc:

   ```bash
   docker compose up -d --wait
   .venv/bin/harness-api
   ```

2. Terminal 2, web UI ở http://localhost:3000:

   ```bash
   pnpm --dir ui dev
   ```

3. Tuỳ chọn, terminal 3: chạy thử một cuộc qua UI → gateway → agent (bắt đầu cuộc, 2 lượt stream, kết thúc, trace), tốn vài lượt gọi LLM:

   ```bash
   .venv/bin/python scripts/smoke_e2e.py
   ```

Có những trang sau: Hội thoại (inbox, chat stream, Call Brief, dòng thời gian bộ nhớ), Trace, Tri thức, Models. Sửa `.env` thì phải restart `harness-api`; sửa `ui/.env.local` thì phải restart `pnpm dev`.

Trang Models cho chọn model theo từng vai và lưu lựa chọn vào Postgres. Với gateway, lựa chọn này được ưu tiên hơn `.env`. `run_eval.py` và `harness-chat` thì chỉ đọc `.env`.

### Tải audio bộ test ASR (tuỳ chọn)

Chỉ cần khi chạy hoặc chấm ASR: 202 file WAV (VieNeu-TTS), khoảng 1050 MB, không nằm trong git mà ở
dataset Hugging Face public [`dvidnguyen/sudocode2026-asr-audio`](https://huggingface.co/datasets/dvidnguyen/sudocode2026-asr-audio).
Không cần tài khoản hay token:

```bash
bash scripts/download_asr_audio.sh
```

Script đặt file vào `data/asr_team/audio/`, cạnh `ground_truth.json` và các file
`Sxxx.segments.json`, rồi kiểm đủ số file theo `manifest.jsonl`; chạy lại thì bỏ qua file đã có. Revision mặc định
`dd82195` khớp với đáp án hiện tại (các bản cũ `0380ead`, `51d427f`, ZeroTTS `7d087c0` không còn khớp). Bộ thứ hai
`data/asr_btc/` (D01–D04 của BTC, đáp án theo kịch bản thu âm) lấy audio từ thư mục `D01-04` cạnh repo. Cách tạo lại audio: `docs/architecture/audio.md` mục 8; chạy và chấm ASR:
`docs/architecture/asr-benchmark.md`.

## Các phần trong repo

| Đường dẫn | Công dụng |
|---|---|
| `app.py` | `CallAgent`: lắp DB, graph và tools lại với nhau. Quản lý vòng đời một cuộc gọi |
| `gateway/cli.py` | Chat với agent trên terminal (`harness-chat`) |
| `gateway/api.py` + `*_routes.py` | Gateway FastAPI cho web UI (`harness-api`): đăng nhập, cuộc gọi (SSE từng câu), trace, timeline bộ nhớ, Models, Tri thức; chỉ bọc `CallAgent` |
| `ui/` | Web UI Next.js: Hội thoại (inbox + Call Brief + dòng thời gian), Trace, Tri thức, Models (`ui/CLAUDE.md`) |
| `core/identity/` | Biết ai đang nói: tra CRM lúc bắt máy, theo dõi lại từng lượt (chung SĐT, khách tự đọc số) |
| `core/loop/` | LangGraph: `perceive → retrieve → turn → tools ⇄ agent → guard`, prompt, 10 tool, guardrail. `pii.py`: vault che SĐT / địa chỉ trước khi vào model và checkpoint. `observe.py`: trích xuất theo lượt (intent, questions, claims, facts) chạy nền sau mỗi câu trả lời |
| `core/loop/judge/` | Guard lớp 2 bằng Jev (TypeSafe): duyệt tool trước khi gọi, kiểm câu trả lời sau lượt; `HARNESS_JUDGE*` |
| `core/auth/`, `core/llm_registry/`, `core/kb/` | Tài khoản nhân sự (`harness-user`); danh mục model + vai → model của trang Models; metadata 99 chunk chính sách của trang Tri thức |
| `mcp_servers/` | Hai MCP server (C.3): `catalog/` bọc tool BTC, `memory/` bọc long-term memory; CLI tự spawn qua stdio |
| `core/mcp/` | Client MCP của harness (`MCPClient`), proxy giữ dáng cũ cho brief / identity, danh sách server local |
| `core/memory/` | Long-term memory trên Postgres. Gồm Call Brief lúc bắt máy, consolidate lúc kết thúc cuộc (trả `memory_writes` theo BTC) và `sweep.py` đóng cuộc bị lỗi trích xuất |
| `core/rag_sparse_colbert/` | RAG policy đang dùng: BM25 + ColBERT rerank (BGE-M3) trên Qdrant |
| `core/rag_hybric_colbert/` | RAG dự phòng (`--rag hybrid_colbert`); `core/rag_eval.py` chấm retrieval chung cho mọi bản |
| `experiments/` | Bản đã thử, không chạy trong agent: RAG dense / hybrid RRF, playground chuẩn hóa (`experiments/README.md`) |
| `config/` | Đọc `.env`, cấu hình LLM provider |
| `BTC-Data-Vong1-TEAMS/` | Gói BTC phát: dữ liệu, policy, schema, mock tools, script chấm (**không sửa**, gói mới thì chép đè) |
| `data/` | Data team tự tạo: kế hoạch journey, `dev/` (308 hội thoại đã sinh), `new_customers.json` (15 khách team tạo), `asr_team/` (`data/README.md`) |
| `simulator/` | Sinh hội thoại C-A từ journey (`sim-batch`, `sim-sample`), audio + ground truth ASR (`simulator/audio/`) |
| `docs/architecture/` | Thiết kế hiện hành: `harness-graph.md`, `identity.md`, `rag.md`, `audio.md`, `input-pipeline.md`, `asr-benchmark.md` |
| `core/speech/` | Chuẩn hóa trước TTS: số, mã, tên → lời đọc theo miền (`lexicon.json`) |
| `data/asr_team/` | Bộ test ASR của team (format `asr/` của BTC): `ground_truth.json`, segments, manifest; WAV không vào git |
| `run_eval.py` | Entry point BTC chạy khi chấm chéo: kịch bản → trace JSONL (mục "Đánh giá") |
| `eval/runners/` | Runner C.4 (`run_scenarios.py`), ghi + validate trace (`trace.py`), bảng A.6 (`score.py`), vòng dev 7 mẫu (`run_samples.py`); `eval/runs/<ngày>/` kết quả từng lần chạy; `eval/reports/` báo cáo RAG; `eval/review/` trang duyệt journey |
| `config/playbook.md` | Luật nghiệp vụ của agent (playbook BTC PB-*, QT, KM, HD) có `version`; nạp vào system prompt lúc chạy, sửa luật ở đây không sửa code; `HARNESS_PLAYBOOK` trỏ file khác. `core/loop/prompts.py` chỉ giữ khung (vai, cách nói, cơ chế câu chờ, token PII) |
| `eval/testsets/` | Kịch bản gán nhãn format BTC sinh từ `data/dev`: `test_v1/` (30 kịch bản đóng băng, gồm 12 ca khó) và `dev/` (32 kịch bản để chỉnh). `split.json` tiêu chí chia, `build_from_dev.py` sinh lại + `--check`, `overrides.json` nhãn tay có bằng chứng, `review.py` trang duyệt nhãn (`review_state.json`) |
| `scripts/` | `install.sh` (cài + Docker + tạo bảng), `check_env.py` (đủ key / dịch vụ chưa), `smoke_e2e.py` (một cuộc qua UI), `download_asr_audio.sh` |
| `tests/`, `core/*/tests/` | Test cấp app và test của từng module |

## Thêm về harness-chat và simulator

`harness-chat` mở một cuộc gọi. Gõ câu của khách, gõ `/quit` để kết thúc. Khi thoát, `end_call` ghi cuộc gọi vào long-term memory.

- Khách quen gọi hotline (C001), chưa bật RAG:

  ```bash
  .venv/bin/harness-chat --phone 0984726714 --rag none
  ```

- Khách có lịch sử trong CRM (C031): agent mở đầu bằng Call Brief:

  ```bash
  .venv/bin/harness-chat --phone 0985003703 --rag none
  ```

- Hai người dùng chung một số (C034 Loan / C035 Dung): agent phải hỏi đang nói với ai:

  ```bash
  .venv/bin/harness-chat --phone 0958421083 --rag none
  ```

- Nhắn qua kênh Zalo hoặc Facebook (mỗi lệnh một cuộc):

  ```bash
  .venv/bin/harness-chat --zalo-id zalo_hoa73 --rag none
  ```

  ```bash
  .venv/bin/harness-chat --fb-id fb.hoa.479 --rag none
  ```

- Khách mới (số không có trong CRM), bật RAG (mặc định sparse_colbert, cần Qdrant + index):

  ```bash
  .venv/bin/harness-chat --phone 0912345678
  ```

Các tùy chọn khác:
- `--on 2026-10-15`: ngày cuộc gọi. Mặc định là ngày tham chiếu của BTC. Giá, KM và tồn kho được tính theo ngày này.
- `--session-id <id>`: dùng lại một id để tiếp tục cuộc gọi đó từ checkpoint.
- Muốn thử khách quay lại: chạy cùng một SĐT hai lần, mỗi lần một session mới. Lần thứ hai agent nhận Call Brief từ lần thứ nhất.

Simulator sinh dữ liệu: xem `docs/simulator/run_120_conversations.md` (`sim-sample`, `sim-preflight`, `sim-batch`).

- Gate chất lượng `data/dev`, liệt kê journey cần sinh lại:

  ```bash
  .venv/bin/python -m simulator.quality_report
  ```

- Mô tả dataset nộp kèm:

  ```bash
  .venv/bin/python -m simulator.quality_report --md docs/data/dataset_report.md
  ```

- Sinh lại đúng các journey được chỉ định:

  ```bash
  .venv/bin/sim-batch --journeys J008,J030 --redo
  ```

Bổ sung journey (ca khó) có người duyệt trước khi sinh:

1. Dựng và kiểm 12 journey nháp (`data/journey_drafts.json`):

   ```bash
   .venv/bin/python -m simulator.journey_drafts check
   ```

2. Trang duyệt ở http://127.0.0.1:8765, lưu vào `eval/review/journeys.json` (giữ terminal):

   ```bash
   .venv/bin/python eval/review/server.py
   ```

3. Đưa journey **đã duyệt** vào `customer_journey_final.csv`:

   ```bash
   .venv/bin/python -m simulator.journey_drafts promote
   ```

4. Sinh hội thoại cho journey vừa đưa vào:

   ```bash
   .venv/bin/sim-batch --journeys J051,J052 --redo
   ```

Kế hoạch và tình trạng M1 theo từng mục đề: `docs/plan-m1/`.

## Nhập feedback M1

Sau khi cuộc gọi kết thúc và evaluator đã xuất report, người vận hành chạy import tường minh; harness/C.4 chưa tự gọi chức năng này. Cung cấp report BTC và mapping JSON nhạy cảm, do người chạy tạo riêng, ví dụ:

```json
[{"scenario_id":"SAMPLE-01","call":"call_1","session_id":"S001"}]
```

Mỗi cặp scenario/call và mỗi session phải duy nhất; không suy đoán mapping theo thứ tự. Dùng report riêng cho cấu hình tương ứng; importer chỉ đọc `system`, không đọc `baseline`. Thiết lập `HARNESS_POSTGRES_URI` và `FEEDBACK_HMAC_KEY` (ít nhất 32 byte UTF-8, lưu bí mật và ổn định nếu cần đối chiếu các lần import), rồi chạy:

```bash
python -m core.feedback --report report.json --mapping mapping.json --run-id RUN-01 --out feedback.json --synthetic-or-consented
```

Cờ xác nhận dữ liệu giả lập hoặc được phép xử lý là trách nhiệm người vận hành, không phải bằng chứng kỹ thuật về sự đồng ý. Lưu report, mapping và khóa riêng trong nơi được bảo vệ; không commit. Output không ghi đè file đã tồn tại, chỉ chứa outcome, số liệu, evidence whitelist và mã HMAC; đây là dữ liệu giả danh, không bảo đảm ẩn danh tuyệt đối. Thiếu episode/outcome được ghi `missing`, không mặc định là `khac`.

Ví dụ trong report có thể bị BTC cắt ngắn (20 cho repeat/hallucination/guardrail, 40 failures); không có evidence không đồng nghĩa không có lỗi hay đạt bài. `repeat_question` chỉ nói evaluator phát hiện agent hỏi lại, không chứng minh khách đã nhắc lại. Không có feedback khách nhắc lại nếu nguồn không có tín hiệu đáng tin. Importer không gửi nội dung sang model và không triển khai đánh giá nhân viên.

Có thể thêm `--customer-repeat-evidence evidence.json`: danh sách JSON các đối tượng gồm `scenario_id`, `call`, `slot`, `previous_turn`, `turn`. Đây là bằng chứng do nguồn ngoài khẳng định, không được importer tự xác minh; bỏ tùy chọn nghĩa là không biết, không phải khách không nhắc lại. File đầu vào vẫn nhạy cảm.

## Knowledge Gap Loop

Chạy tại thư mục repo; cần artifact `feedback.json` từ bước trên và `session_ref` của cuộc gọi trong artifact. Chỉ nhập nội dung đã được phép xử lý và đã xóa PII; kiểm tra thủ công cả tên, địa chỉ và dữ liệu định danh khác vì regex không bảo đảm phát hiện hết. Tránh đưa dữ liệu nhạy cảm vào tham số dòng lệnh, lịch sử shell hoặc log.

```bash
python -m core.knowledge_gap propose --feedback feedback.json --id G1 --session-ref <session_ref> --question "Câu hỏi đã ẩn danh?" --redacted-and-authorized
python -m core.knowledge_gap review --id G1 --category knowledge_gap --rationale "Đã xác nhận thiếu kiến thức" --reviewer QA --answer "Nội dung đã duyệt" --source "Nguồn có thẩm quyền" --redacted-and-authorized
python -m core.knowledge_gap publish --id G1
python -m core.rag_sparse_colbert.impl.ingest
python -m core.rag_sparse_colbert.impl.indexer
python -m core.knowledge_gap check
```

Các phân loại khác: `retrieval`, `tool`, `unclear`, `handoff`; chúng không được publish thành kiến thức. `review` ghi nhận xác nhận của người vận hành, không tự xác thực nguồn hay quyền truy cập. `publish` tạo Markdown trong `knowledge/approved/` và case truy hồi trong `eval/testsets/knowledge_regression/`, không ghi đè; database `knowledge/gaps.sqlite` là dữ liệu nhạy cảm và được gitignore. `check` chỉ kiểm tra chunk được truy hồi, không đánh giá câu trả lời của agent. Ingest/index yêu cầu các phụ thuộc RAG, Qdrant và model; indexer hiện **xóa và tạo lại collection**. Candidate, duyệt, reindex và chạy regression vẫn do người vận hành thực hiện; chưa có vòng đánh giá trước/sau tự động.
## Đánh giá (chấm chéo theo BTC)

Lệnh BTC chạy khi chấm (`BTC-Data-Vong1-TEAMS/README.md`, "Quy trình chấm chéo"). Cần `.env` có `HARNESS_PROVIDER` và key của provider đó, Postgres đang chạy (`docker compose up -d --wait`); RAG tự bật khi có Qdrant + index, không có thì chạy không tài liệu và ghi rõ trong log (`--rag none` để tắt hẳn).

`python` dưới đây là Python của `.venv` (`source .venv/bin/activate` trước, hoặc thay bằng `.venv/bin/python`).

1. Chạy bộ kịch bản ở hai cấu hình, ra trace JSONL đúng `schemas/trace_log.schema.json` (mỗi lượt một dòng):

   ```bash
   python run_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --config full --out runs/full.jsonl
   python run_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --config baseline_no_memory --out runs/baseline.jsonl
   ```

2. Chấm bằng script BTC (con số chính thức):

   ```bash
   python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --trace runs/full.jsonl --baseline runs/baseline.jsonl --out runs/report.json
   ```

   Hoặc chấm và in bảng A.6 dạng markdown kèm ngưỡng M1, số đo thêm và danh sách ca sai (gọi đúng script BTC bên trong; ghi thêm `runs/report.md`):

   ```bash
   python -m eval.runners.score --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --full runs/full.jsonl --baseline runs/baseline.jsonl --out runs/report.json
   ```

Bộ test riêng của team nằm ở `eval/testsets/test_v1/` (30 kịch bản, 74 cuộc, 381 lượt khách; 12 ca khó J051–J062). Thay `BTC-Data-Vong1-TEAMS/test_set/public_sample` bằng `eval/testsets/test_v1` trong các lệnh trên. Bộ này **đóng băng sau khi duyệt**: chỉ chạy để chấm vòng 0 / vòng 1, không đọc nhãn hay transcript khi chỉnh prompt / code; muốn thử nghiệm thì dùng `eval/testsets/dev/` (32 kịch bản còn lại) hoặc 7 mẫu BTC.

Theo gói cập nhật BTC 11/2026 (`mock_tools.py`, `reference_eval.py`, `tools.schema.json` chép đè vào `BTC-Data-Vong1-TEAMS/`): sau lượt khách cuối của mỗi cuộc, runner gửi thêm **một lượt agent với `customer_text` rỗng** để agent đọc lại đơn và gọi `order.create` (`--no-closing-turn` để tắt; harness thay chuỗi rỗng bằng `CLOSING_CUE` trong `core/loop/prompts.py`). Trace ghi `tool_calls[].result` nên script chấm nhận mã đơn tạo ở cuộc trước. Đơn từ 2 máy lọc không khí: agent báo giá bằng `pricing__quote_order` rồi tạo một đơn `order__create(lines=[...])`.

- Sinh lại `test_v1/` + `dev/` từ `data/dev`, catalog, CRM (nhãn kèm bằng chứng `_evidence`):

  ```bash
  .venv/bin/python -m eval.testsets.build_from_dev
  ```

- Kiểm `test_v1` trên đĩa có khớp bản build không (CI của bộ đóng băng):

  ```bash
  .venv/bin/python -m eval.testsets.build_from_dev --check
  ```

- Duyệt nhãn ở http://127.0.0.1:8766, lưu vào `eval/testsets/review_state.json` (giữ terminal):

  ```bash
  .venv/bin/python -m eval.testsets.review
  ```

Nhãn lấy từ transcript dev (lời khách, tool dev agent đã gọi), sự thật ngày gọi tính bằng mock tool của BTC (giá, KM, tồn kho), hồ sơ CRM (`seed_history` nằm trong `call_1` theo `scenario_format.md`); `callback_at` chỉ là fact khi khách nêu giờ và không từ chối hẹn. Nhãn tay (12 ca khó + vài ca thường) trong `overrides.json`, mỗi mục ghi `_why`; `order_id` của đơn tạo lúc chạy ghi bằng chuỗi giữ chỗ, script BTC 11/2026 đối chiếu với mã `order.create` trả về ở cuộc trước. Tiêu chí chọn 30/32 ở `eval/testsets/split.json`.

Mỗi kịch bản chạy trên một schema Postgres riêng (bộ nhớ trống, mock tool sạch) rồi xoá; `baseline_no_memory` là `CallAgent(memory_enabled=False)`, cùng model và tham số. Trace ghi từ ranh giới harness: `ttft_ms` là lúc câu đầu tiên tới khách (có thể là câu chờ trước khi gọi tool), `_ttft_content_ms` là câu đầu sau khi có kết quả tool. Các field bắt đầu bằng `_` là của team, script BTC bỏ qua. Vòng dev trên 7 mẫu BTC: `eval/runners/run_samples.py eval/runs/<ngày>` chạy cả hai cấu hình và chấm luôn.

## Quy ước

- Dữ liệu nguồn bám `BTC-Data-Vong1-TEAMS/` (catalog, policy, schemas). Không đưa đáp án hay nhãn eval vào journey sheet.
- Không commit `.env`, log, cache hay file sinh tạm.
- Thêm hoặc đổi thư mục cấp 1-2 thì cập nhật bảng "Các phần trong repo".
