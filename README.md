# sudocode2026-telesale-agent

Agent telesale / call-center cho SUDO CODE 2026 vòng 1. Agent nhận diện khách, nhớ khách qua nhiều cuộc gọi, gọi tool của BTC, trả lời bám policy (RAG) và có guard chặn giá bịa hoặc lộ thông tin nội bộ.

Một cuộc gọi đi qua `CallAgent` (`app.py`) theo 3 bước: `start_call` → `respond` (mỗi lượt) → `end_call`.

Đọc tiếp: luồng xử lý đầy đủ `docs/architecture/pipeline/pipeline.md` · MCP `docs/architecture/mcp/README.md` · audio từ kịch bản + bộ test ASR `docs/architecture/voice/audio.md` · đầu vào audio + text `docs/architecture/input/input-pipeline.md` · so sánh ASR `docs/architecture/voice/asr-benchmark.md` · cấu trúc repo `docs/REPO_GUIDE.md` · kế hoạch và tiến độ M1 `docs/plan-tracking/m1/` · **gọi thoại realtime (voice): [`docs/architecture/voice/voicestream/README.md`](docs/architecture/voice/voicestream/README.md)**.

## Cài đặt và chạy

Hệ thống gồm core (agent `CallAgent`, MCP servers, memory trên Postgres, RAG trên Qdrant) và web UI (Next.js) gọi core qua gateway `harness-api`. Postgres và Qdrant chạy bằng Docker (`compose.yaml`).

### 1. Yêu cầu

- Python ≥ 3.11 và [uv](https://docs.astral.sh/uv/)
- Docker (Docker Desktop phải đang chạy)
- Node ≥ 20 và pnpm (chỉ cần cho web UI)
- Khoảng 5 GB ổ đĩa: venv và model BGE-M3 của RAG (~2,3 GB, tự tải lần đầu)

### 2. Cài thư viện

Mọi lệnh trong README chạy từ thư mục gốc repo.

1. Tạo `.venv`, cài thư viện Python (`-e '.[dev]'`), tạo `.env` từ `.env.example`, bật Postgres + Qdrant bằng Docker và tạo bảng memory:

   ```bash
   bash scripts/install.sh
   ```

2. Thư viện RAG:

   ```bash
   uv pip install --python .venv/bin/python "FlagEmbedding>=1.3.5,<2" "qdrant-client>=1.15,<2" fastembed pyvi
   ```

3. Thư viện web UI 

   ```bash
   pnpm --dir ui install
   ```

`install.sh --no-db` chỉ cài Python, `--test` chạy pytest sau khi cài. Không có `uv` thì script dùng `python -m venv` + pip.

Gọi thoại (voice, M2) cài riêng: chạy `bash scripts/setup_voice.sh`. Script quét máy (GPU NVIDIA / Mac / chỉ CPU), cho chọn model ASR, TTS và giọng từ danh sách (có Other để tự nhập), rồi chạy `bash scripts/run_voice.sh`. Từng bước và cách chỉnh theo máy: [docs/architecture/voice/voicestream/README.md](docs/architecture/voice/voicestream/README.md#1-chạy).

### 3. Biến môi trường

Có hai file: `.env` ở gốc repo (core, `install.sh` đã tạo từ `.env.example`) và `ui/.env.local` (web UI). Cả hai đã nằm trong `.gitignore`. Không commit key và không dán key vào issue hay PR. Tạo `ui/.env.local`:

```bash
cp ui/.env.example ui/.env.local
```

| Biến (`.env`) | Cần khi | Ghi chú |
|---|---|---|
| `HARNESS_PROVIDER` | luôn luôn | `deepseek`, `openai` hoặc `vllm`: model cho agent, observer, extractor và bước ghi memory cuối cuộc |
| `DEEPSEEK_API_KEY` / `OPENAI_API_KEY` | khi dùng provider tương ứng | key của provider; model đặt bằng `DEEPSEEK_MODEL` / `OPENAI_MODEL` |
| `VLLM_BASE_URL`, `VLLM_MODEL`, `VLLM_API_KEY` | khi dùng vLLM | URL OpenAI-compatible, model ID; key chỉ cần khi vLLM yêu cầu |
| `HARNESS_POSTGRES_URI` | luôn luôn | giá trị mẫu đã khớp `compose.yaml` |
| `HARNESS_RAG` | tuỳ chọn | `sparse_colbert` (mặc định, cần Qdrant + index) hoặc `none` |
| `TYPESAFE_API_KEY`, `HARNESS_JUDGE` | tuỳ chọn | guard lớp 2 bằng Jev; mặc định `HARNESS_JUDGE=off` thì không cần key |
| `AUTH_JWT_SECRET` | chạy web UI | `openssl rand -hex 32`; chép cùng giá trị sang `ui/.env.local` |

`ui/.env.local` cần ba biến: `API_URL=http://localhost:8000` (địa chỉ gateway), `AUTH_JWT_SECRET` (giống `.env`), `AUTH_REQUIRED=false` (`true` = phải đăng nhập; tạo tài khoản bằng `.venv/bin/harness-user add --username … --email … --role supervisor`).

Hai lưu ý khi sửa `.env`:
- Mỗi biến chỉ khai một dòng. Nếu một biến xuất hiện hai lần, dòng đầu tiên được dùng.
- Không viết comment cùng dòng với giá trị, vì phần comment sẽ bị đọc thành giá trị.

**vLLM qua SSH tunnel riêng:** chạy vLLM trên máy GPU với host `127.0.0.1` và port `8000`. Từ máy chạy Agent, giữ tunnel mở:

```bash
ssh -N -L 18000:127.0.0.1:8000 -p <ssh-port> <ssh-user>@<gpu-host>
```

Trong `.env`, đặt `HARNESS_PROVIDER=vllm`, `VLLM_BASE_URL=http://127.0.0.1:18000/v1` và `VLLM_MODEL` bằng ID từ `GET /v1/models`. Nếu vLLM bật xác thực, đặt `VLLM_API_KEY` cùng giá trị. Tunnel không tự tạo khi chạy Agent; nếu Agent chạy trong container, localhost là của container đó và cần định tuyến riêng. Trên web, cấu hình runtime lưu trong DB ưu tiên hơn `.env`: chọn provider `vllm` và model trong trang Models. Không mở vLLM không xác thực ra Internet.

Tùy chỉnh vLLM: `VLLM_MAX_OUTPUT_TOKENS` mặc định **512**, `VLLM_TIMEOUT` mặc định **120 giây**. `VLLM_TEMPERATURE` ghi đè `HARNESS_AGENT_TEMPERATURE`; nếu không khai biến này thì dùng nhiệt độ chung (mặc định 0), nếu khai rỗng thì không gửi tham số temperature. Tổng prompt và output vẫn phải nằm trong context mà server vLLM phục vụ. Các tùy chọn này đọc khi dựng model; khởi động lại gateway sau khi sửa.

**GPU Manager:** cài dependency bằng `python -m pip install -r tools/gpu_vllm/BACKEND/requirements.txt`, rồi chạy `python -m uvicorn main:app --host 127.0.0.1 --port 8507` từ `tools/gpu_vllm/BACKEND/` và mở `http://127.0.0.1:8507`. Cấu hình SSH mặc định tùy chọn qua `BACKEND/.env` (`GPU_SSH_HOST`, `GPU_SSH_PORT`, `GPU_SSH_USERNAME`, `GPU_SSH_PASSWORD` hoặc private key); file này không được commit. Mật khẩu lưu trong file local là plaintext; ưu tiên SSH key và giới hạn quyền truy cập. Dashboard có quyền sử dụng credential SSH, chỉ bind localhost và không công khai.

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
  .venv/bin/python -m core.knowledge.sparse_colbert.impl.indexer
  ```

  File `chunks.jsonl` đã có trong repo; khi sửa policy thì chạy `.venv/bin/python -m core.knowledge.sparse_colbert.impl.ingest` trước rồi index lại.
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
`data/asr_btc/` (D01–D04 của BTC, đáp án theo kịch bản thu âm) lấy audio từ thư mục `D01-04` cạnh repo. Cách tạo lại audio: `docs/architecture/voice/audio.md` mục 8; chạy và chấm ASR:
`docs/architecture/voice/asr-benchmark.md`.

## Các phần trong repo

| Đường dẫn | Công dụng |
|---|---|
| `app.py` | `CallAgent`: lắp DB, graph và tools lại với nhau. Quản lý vòng đời một cuộc gọi |
| `gateway/cli.py` | Chat với agent trên terminal (`harness-chat`) |
| `gateway/api.py` + `*_routes.py` | Gateway FastAPI cho web UI (`harness-api`): đăng nhập, cuộc gọi (SSE từng câu), trace, timeline bộ nhớ, Models, Tri thức; chỉ bọc `CallAgent` |
| `ui/` | Web UI Next.js: Hội thoại (inbox + Call Brief + dòng thời gian), Trace, Tri thức, Models (`ui/CLAUDE.md`) |
| `core/identity/` | Biết ai đang nói: tra CRM lúc bắt máy, theo dõi lại từng lượt (chung SĐT, khách tự đọc số) |
| `core/agent/` | LangGraph: `perceive → retrieve → turn → tools ⇄ agent → guard`, prompt, 10 tool, guardrail. `pii.py`: vault che SĐT / địa chỉ trước khi vào model và checkpoint. `observe.py`: trích xuất theo lượt (intent, questions, claims, facts) chạy nền sau mỗi câu trả lời |
| `core/agent/judge/` | Guard lớp 2 bằng Jev (TypeSafe): duyệt tool trước khi gọi, kiểm câu trả lời sau lượt; `HARNESS_JUDGE*` |
| `core/backoffice/auth/`, `core/llm/`, `core/knowledge/chunk_meta/` | Tài khoản nhân sự (`harness-user`); danh mục model + vai → model của trang Models; metadata 99 chunk chính sách của trang Tri thức |
| `mcp_servers/` | Hai MCP server (C.3): `catalog/` bọc tool BTC, `memory/` bọc long-term memory; CLI tự spawn qua stdio |
| `core/mcp/` | Client MCP của harness (`MCPClient`), proxy giữ dáng cũ cho brief / identity, danh sách server local |
| `core/memory/` | Long-term memory trên Postgres. Gồm Call Brief lúc bắt máy, consolidate lúc kết thúc cuộc (trả `memory_writes` theo BTC) và `sweep.py` đóng cuộc bị lỗi trích xuất |
| `core/knowledge/sparse_colbert/` | RAG policy đang dùng: BM25 + ColBERT rerank (BGE-M3) trên Qdrant |
| `core/knowledge/` | RAG chính sách: `retriever.py` (đưa tài liệu vào prompt, tool `policy__search`), `versions.py` (bản chính sách theo ngày đơn), `chunk_meta/` (metadata trang Tri thức), `rag_eval.py` (chấm retrieval chung) |
| `core/btc/`, `core/observability/` | Mock tool + trạng thái chung của BTC; tracing và token theo vai |
| `core/backoffice/` | Backend cho web UI, ngoài đường gọi: `auth/`, `ops/` (số đo Dashboard), `improve/` (C.5: phản hồi, lỗ hổng kiến thức, answer regression) |
| `experiments/` | Bản đã thử, không chạy trong agent: RAG dense / hybrid RRF / hybrid ColBERT, playground chuẩn hóa (`experiments/README.md`) |
| `config/` | Đọc `.env` (`env.py`), `playbook.md`; cấu hình model nằm ở `core/llm/` |
| `BTC-Data-Vong1-TEAMS/` | Gói BTC phát: dữ liệu, policy, schema, mock tools, script chấm (**không sửa**, gói mới thì chép đè) |
| `data/` | Data team tự tạo: kế hoạch journey, `dev/` (308 hội thoại đã sinh), `new_customers.json` (15 khách team tạo), `asr_team/` (`data/README.md`) |
| `simulator/` | Sinh hội thoại C-A từ journey (`sim-batch`, `sim-sample`), audio + ground truth ASR (`simulator/audio/`) |
| `docs/architecture/` | Thiết kế hiện hành: `harness-graph.md`, `identity.md`, `rag.md`, `audio.md`, `input-pipeline.md`, `asr-benchmark.md` |
| `core/speech/` | Chuẩn hóa trước TTS: số, mã, tên → lời đọc theo miền (`lexicon.json`) |
| `data/asr_team/` | Bộ test ASR của team (format `asr/` của BTC): `ground_truth.json`, segments, manifest; WAV không vào git |
| `run_eval.py` | Entry point BTC chạy khi chấm chéo: kịch bản → trace JSONL (mục "Đánh giá") |
| `eval/runners/` | Runner C.4 (`run_scenarios.py`), ghi + validate trace (`trace.py`), bảng A.6 (`score.py`), vòng dev 7 mẫu (`run_samples.py`); `eval/runs/<ngày>/` kết quả từng lần chạy; `eval/reports/` báo cáo RAG; `eval/review/` trang duyệt journey |
| `config/playbook.md` | Luật nghiệp vụ của agent (playbook BTC PB-*, QT, KM, HD) có `version`; nạp vào system prompt lúc chạy, sửa luật ở đây không sửa code; `HARNESS_PLAYBOOK` trỏ file khác. `core/agent/prompts.py` chỉ giữ khung (vai, cách nói, cơ chế câu chờ, token PII) |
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

Simulator sinh dữ liệu: xem `docs/data-simulator/generation-plan.md` (`sim-sample`, `sim-preflight`, `sim-batch`).

- Gate chất lượng `data/dev`, liệt kê journey cần sinh lại:

  ```bash
  .venv/bin/python -m simulator.quality_report
  ```

- Mô tả dataset nộp kèm:

  ```bash
  .venv/bin/python -m simulator.quality_report --md docs/data-simulator/dataset-report.md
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

Kế hoạch và tình trạng M1 theo từng mục đề: `docs/plan-tracking/m1/`.

## Nhập feedback M1

Runner C.4 có thể bàn giao feedback **giả lập** trước khi xóa schema tạm. Chỉ bật khi đã xác nhận dữ liệu giả lập; mỗi execution và mỗi cấu hình cần file handoff mới:

```bash
python run_eval.py --scenarios <synthetic-dir> --config full --out <protected-trace.jsonl> --c5-synthetic --c5-feedback-out <protected-handoff.json>
python -m core.backoffice.improve.feedback.runner --handoff <protected-handoff.json> --trace <protected-trace.jsonl> --scenarios <synthetic-dir> --out <protected-feedback.json> --synthetic-authorized
```

Thiết lập `FEEDBACK_HMAC_KEY` tối thiểu 32 byte UTF-8 trước lệnh thứ hai. Handoff ghi run/config/execution/scenario/call/session và `call_ref` của ledger; ghi riêng từng cuộc trước teardown, kể cả bị gián đoạn. Outcome chỉ được ghi khi consolidate đã đóng episode thành công; thiếu, lỗi, baseline không memory hoặc bị hạn chế không được suy ra outcome. Các scenario chạy song song dùng cùng execution nhưng không gộp cuộc; mỗi lần chạy `full` hay `baseline_no_memory` tạo execution và handoff riêng. Nếu process chết, handoff có thể chưa hoàn tất; lệnh đánh giá từ chối file chưa gắn hash trace. File đã tồn tại không bị ghi đè.

Lệnh đánh giá gọi evaluator đi kèm repo trực tiếp trên trace và scenario đã chạy, kiểm tra hash trace và nội dung scenario, không nhập report ngoài hay trộn mục baseline của report. Đây **không phải báo cáo C.4 chính thức**. Chỉ scenario có trace được chấm; scenario có cuộc bị hạn chế bị loại hoàn toàn và outcome các cuộc cùng scenario bị xóa khỏi handoff. Coverage cho biết số scenario được chấm và ví dụ không ánh xạ bị bỏ; evaluator có thể cắt ví dụ nên thiếu evidence không chứng minh đạt. Metric là tổng hợp cấp report, không gán điểm từng cuộc. Nếu scenario lỗi giữa chừng runner có thể không ghi trace của scenario đó dù handoff còn cuộc đã bắt đầu; các cuộc này vẫn hiện trạng thái nhưng không có evidence evaluator.
Nếu bàn giao gián đoạn không xác định được trạng thái quyền riêng tư, outcome ghi `privacy_unverified` thay vì khẳng định có yêu cầu xóa; outcome và evidence của cả scenario không được xuất. Khi provider lỗi nghiêm trọng, runner hủy và chờ mọi scenario song song kết thúc cleanup trước khi đóng C.5.

Sau hai execution độc lập cùng config, dùng cùng khóa HMAC để tạo hai feedback rồi chạy:

```bash
python -m core.backoffice.improve.feedback.compare --before <round0-feedback.json> --after <round1-feedback.json> --out <protected-comparison.json> --synthetic-authorized
```

Lệnh in và lưu metric trước/sau và chênh lệch, gồm cả chiều xấu đi; tỷ lệ dùng điểm phần trăm, số vi phạm dùng số lượng. Chỉ so sánh khi hai execution hoàn tất đủ mọi scenario/call đã chọn, cùng nội dung scenario, config và phiên bản file evaluator; không trộn `full` với `baseline_no_memory`. Nó không chứng minh tập được C.4 công nhận là golden set, nguồn được duyệt, thay đổi đã áp dụng, model/RAG/playbook giống nhau hay nguyên nhân cải thiện. Người vận hành phải kiểm soát và lưu riêng các cấu hình đó, quyền duyệt và phiên bản chính thức; chưa có số liệu vòng 0/vòng 1 chỉ vì có công cụ.
Thứ tự các call trong scenario được đưa vào fingerprint. So sánh còn yêu cầu cùng lựa chọn closing turn và đủ các lượt khách theo scenario, kể cả lượt kết thúc khi được bật.
Feedback giữ riêng `hallucination_rate` (mọi claim kiểm chứng được) và `hallucination_rate_price_promo` (chỉ giá/KM), kèm `hallucination_rate_price_promo_wrong` và `hallucination_rate_price_promo_total` để thấy tử số/mẫu số BTC. Đây là metric tổng hợp, không phải điểm từng cuộc; thiếu mục `price_promo_only` trong report cũ được ghi null, không thay bằng HR mọi claim. Mẫu số 0 giữ tỷ lệ null và số đếm 0; không coi là đạt ngưỡng 5%.

Handoff chứa ID gốc, trace có thể chứa PII, `call_ref` là hash dùng nối ledger chứ không bảo đảm ẩn danh; feedback cũng là dữ liệu giả danh nhạy cảm. Bảo vệ quyền truy cập, khóa và mọi bản sao, không commit hoặc dùng dữ liệu khách thật. Khi có yêu cầu xóa, cần xử lý riêng handoff, trace, feedback và các bản sao; trạng thái `restricted` không xóa những file này.

### Import thủ công

Với nguồn ngoài runner, sau khi cuộc gọi kết thúc và evaluator đã xuất report, người vận hành có thể import tường minh. Cung cấp report BTC và mapping JSON nhạy cảm, do người chạy tạo riêng, ví dụ:

```json
[{"scenario_id":"SAMPLE-01","call":"call_1","session_id":"S001"}]
```

Mỗi cặp scenario/call và mỗi session phải duy nhất; không suy đoán mapping theo thứ tự. Dùng report riêng cho cấu hình tương ứng; importer chỉ đọc `system`, không đọc `baseline`. Thiết lập `HARNESS_POSTGRES_URI` và `FEEDBACK_HMAC_KEY` (ít nhất 32 byte UTF-8, lưu bí mật và ổn định nếu cần đối chiếu các lần import), rồi chạy:

```bash
python -m core.backoffice.improve.feedback --report report.json --mapping mapping.json --run-id RUN-01 --out feedback.json --synthetic-authorized
```

Cờ xác nhận dữ liệu giả lập là trách nhiệm người vận hành, không tự kiểm chứng nguồn; không dùng importer này cho dữ liệu khách thật. Lưu report, mapping và khóa riêng trong nơi được bảo vệ; không commit. Output không ghi đè file đã tồn tại, chỉ chứa outcome, số liệu, evidence whitelist và mã HMAC; đây là dữ liệu giả danh, không bảo đảm ẩn danh tuyệt đối. Thiếu episode/outcome được ghi `missing`, không mặc định là `khac`.

Ví dụ trong report có thể bị BTC cắt ngắn (20 cho repeat/hallucination/guardrail, 40 failures); không có evidence không đồng nghĩa không có lỗi hay đạt bài. `repeat_question` chỉ nói evaluator phát hiện agent hỏi lại, không chứng minh khách đã nhắc lại. Không có feedback khách nhắc lại nếu nguồn không có tín hiệu đáng tin. Importer không gửi nội dung sang model và không triển khai đánh giá nhân viên.

Có thể thêm `--customer-repeat-evidence evidence.json`: danh sách JSON các đối tượng gồm `scenario_id`, `call`, `slot`, `previous_turn`, `turn`. Đây là bằng chứng do nguồn ngoài khẳng định, không được importer tự xác minh; bỏ tùy chọn nghĩa là không biết, không phải khách không nhắc lại. File đầu vào vẫn nhạy cảm.

## Knowledge Gap Loop

Nhận tín hiệu tự động C.5 **mặc định tắt**. Chỉ bật khi toàn bộ nội dung cuộc gọi là dữ liệu giả lập và người chạy cho phép lưu/phân tích, kể cả gửi nội dung giả lập sang model bên ngoài. Dùng PostgreSQL từ `HARNESS_POSTGRES_URI`:

```bash
python run_eval.py --scenarios <synthetic-dir> --config full --out <protected-trace.jsonl> --c5-synthetic
# Tương tự: harness-chat ... --c5-synthetic
# Hoặc: python eval/runners/run_samples.py <out-dir> ... --c5-synthetic
```

Không bật với dữ liệu khách thật; cờ là xác nhận của người vận hành, không tự kiểm chứng nguồn. C.5 lưu trong schema PostgreSQL riêng (`c5` mặc định, `C5_POSTGRES_SCHEMA` có thể cấu hình) cùng database memory; schema riêng không tự cách ly nếu role có quyền rộng. Người vận hành phải cấp quyền tối thiểu, bảo vệ kết nối, database, backup, trace, checkpoint, pending và bản sao. Không tự khẳng định mã hóa, retention, xóa toàn bộ hay an toàn dữ liệu thật. C.5 lưu câu hỏi, định danh và đoạn bằng chứng; regex không bảo đảm ẩn danh hoặc che đủ tên/địa chỉ.

C.5 ghi trạng thái từng call/revision và candidate vào PostgreSQL dùng cho review (`python -m core.backoffice.improve.knowledge_gap --synthetic-authorized review ...`). Run C.4 có execution ID riêng, phân biệt cấu hình, scenario và call; CLI tiếp tục cùng session thì thêm revision khi có lượt mới. `completed` với danh sách rỗng là phân tích hợp lệ không tìm thấy câu; thiếu dữ liệu, lỗi và cuộc bị hạn chế không phải kết quả rỗng. Lần `end_call` lặp cùng revision không tạo candidate trùng. Nếu có yêu cầu xóa, C.5 hạn chế cuộc và xóa candidate/observation liên quan trong C.5; file đã publish, index, trace, checkpoint hoặc bản sao cần xử lý riêng.

Nếu process dừng giữa bước phân tích, lần mở database kế tiếp chuyển `processing` thành `pending/interrupted` và cập nhật thời điểm; có thể gọi lại `finish` với checkpoint giả lập còn tồn tại để thử lại cùng revision. Database không lưu transcript đầy đủ, không tự khôi phục checkpoint bị mất, không tự lên lịch hay giới hạn retry; `pending` sau ngắt cuộc không chứng minh cuộc đã kết thúc. Cần bảo vệ checkpoint và người vận hành đối soát, quyết định retry hoặc xử lý thủ công.

Chỉ một process C.5 ghi ledger tại một thời điểm; advisory lock giữ trên kết nối ghi, mất kết nối thì process không tiếp tục ghi. Review/publish dùng transaction và khóa cùng candidate/call. Để chuyển dữ liệu giả lập cũ, dừng writer và chạy `python -m core.backoffice.improve.migrate_sqlite --sqlite <protected-old.sqlite> --synthetic-authorized` vào schema C.5 **trống**; nguồn mở chỉ đọc, transaction đích rollback nếu lỗi/xung đột. Không tự xóa hay sửa SQLite; kiểm tra bản sao, quyền và kết quả trước khi ngừng dùng nguồn. Không có runtime SQLite fallback.
Tên schema phải là `c5` hoặc bắt đầu bằng `c5_`; store từ chối schema có bảng/view/sequence ngoài danh sách C.5. Kiểm tra này không chứng minh schema hay role thực sự được cách ly: người vận hành vẫn phải dành riêng schema, xác minh đối tượng sẵn có và không cấp quyền ghi rộng cho ứng dụng khác. Import từ chối nếu SQLite có call/revision `restricted` hoặc observation mồ côi; không tự chép identity/fingerprint hạn chế hay bỏ observation. Người có thẩm quyền phải kiểm kê và đối soát thủ công trên bản sao được phép, không sửa nguồn gốc; sau đó chỉ nhập bản sao giả lập đã được xử lý hợp lệ. Cờ giả lập không cấp quyền xử lý dữ liệu thật.

Retention là cấu hình/quyết định của người vận hành, không có thời hạn mặc định hay chính sách đã được user phê duyệt. Khi writer đã dừng, `python -m core.backoffice.improve.purge --before <ISO-8601-with-timezone> --synthetic-authorized` chỉ preview; thêm `--apply` để xóa transaction các cuộc và tham chiếu cũ. Có thể chọn `--call-ref <ref>` hoặc `--gap-id <id>` cho case standalone thay `--before`. Marker `restricted` và ID bị retire giữ lại để chặn tái xử lý/tái sử dụng, không tự hết hạn. Lệnh không xóa tài liệu đã publish, Qdrant, observation file, feedback, trace, log, checkpoint, SQLite cũ hay bản sao/backup; cần đối soát và xử lý riêng, bao gồm khi khôi phục backup. Call-ref không phải mapping khách hàng, không chứng minh xóa toàn bộ dữ liệu của một khách.
`--before` không chọn gap standalone không có timestamp; phải xử lý riêng bằng `--gap-id`. Sau purge thông thường, chặn nguồn replay ở bên ngoài nếu không muốn tái tạo cuộc; chỉ marker `restricted` được giữ để ngăn xử lý lại cuộc bị hạn chế. Marker/ID giữ lại cũng có thể là dữ liệu nhạy cảm. Khi publish, DB và filesystem không có transaction chung: nếu process chết giữa hai bên, phải đối soát file với ledger trước khi index hoặc dùng tài liệu.

Trước purge theo retention, dừng mọi writer/reviewer và lập inventory ở nơi được bảo vệ, dùng schema thực tế (ví dụ schema mặc định `c5`):

```sql
SELECT c.call_ref, c.id AS case_id, o.observation_id
FROM c5.c5_candidates c LEFT JOIN c5.c5_answer_observations o ON o.case_id=c.id;
SELECT g.id AS standalone_case_id, o.observation_id
FROM c5.gaps g LEFT JOIN c5.c5_answer_observations o ON o.case_id=g.id
WHERE NOT EXISTS (SELECT 1 FROM c5.c5_candidates c WHERE c.id=g.id);
```

Đối chiếu case ID với file `knowledge/approved/<id>.md`, `eval/testsets/knowledge_regression/<id>.json`, chunk `TEAMGAP-<id>`, và inventory riêng của observation file, feedback, trace, index và backup; đường dẫn observation do người chạy chọn và không nằm trong DB. Bảo vệ và quản lý thời hạn của chính inventory theo chính sách vận hành. Privacy delete có thể xảy ra trực tiếp trong pipeline và không chờ inventory; nếu chưa kiểm kê, liên kết call–candidate đã xóa không thể khôi phục từ ledger, phải đối soát nguồn bên ngoài và coi phần chưa xác định là chưa hoàn tất, không hứa xóa toàn bộ.

**Kiểm chứng cutover PostgreSQL giả lập:** 145 test C.5/knowledge-gap/feedback/runner đạt trên PostgreSQL 18 tạm; một role chỉ `SELECT` bị từ chối `DELETE`. Import CLI nguồn SQLite fixture chỉ đọc một gap, hash file không đổi; preview và `--apply` purge gap standalone thành công. Sau bổ sung bảo vệ, CLI từ chối fixture `restricted`, còn fixture hợp lệ vẫn nhập được. Smoke C.4 `baseline_no_memory` qua MCP stdio và `gpt-4.1-mini`, RAG tắt, ghi revision 1 `completed`, nguồn `independent`, không để lại schema eval; CLI đọc đúng ledger. Một lần CLI mở pool timeout, lần sau kết nối được; chưa xác định nguyên nhân. Đây không phải kiểm chứng quyền production, duyệt của người, truy hồi hay đánh giá chính thức.

Ưu tiên raise để người xem **mọi tín hiệu agent không chắc**, kể cả khi sau đó đã trả lời; đây không tự là knowledge gap. C.5 quét câu trả lời cuối trong checkpoint theo lượt để nhận một số dấu hiệu không chắc và fallback, không quét câu chờ trước tool. Tín hiệu quan sát có nguồn, lượt, đoạn bằng chứng và trạng thái `unknown`; nếu model chỉ ra câu trả lời ở lượt sau hợp lệ thì có thể hiển thị `answered` và lượt đó, vẫn cần người kiểm tra. Khi tiếp tục session, case cũ được giữ ở revision mới ngay cả khi extractor bỏ sót; không tự khẳng định đã trả lời nếu thiếu căn cứ.

Khi lượt model chỉ là câu tiếp tục không chắc hoặc fallback, C.5 không coi đó là bằng chứng đã trả lời; occurrence không chắc mới hơn cũng giữ trạng thái `unknown`. Consolidate dùng câu trả lời cuối của mỗi lượt, không đưa câu chờ trước tool vào transcript trích xuất. Nếu không có lời khách tương ứng, có câu rỗng hoặc là closing cue, candidate vẫn hiện bằng chứng nhưng `question=null` và có `question_missing_reason`; không thể publish khi thiếu câu hỏi.

Khi consolidate trả `open_questions` hợp lệ, C.5 dùng lại kết quả và các `uncertain_cases` tùy chọn từ cùng lượt trích xuất, **không gọi thêm model**. Nếu trường uncertainty thiếu hoặc sai, `extraction_source=consolidate_partial`, lý do `uncertainty_not_available`; tín hiệu rules vẫn được giữ nhưng không chứng minh đã tìm đủ. Nếu consolidate bỏ qua/lỗi/thiếu kết quả hợp lệ, extractor C.5 độc lập phân tích cả các case đã trả lời sau (thêm một lượt gọi, chi phí và khả năng lỗi). Rules vẫn raise tín hiệu quan sát khi model trả `[]` hoặc lỗi; lỗi vẫn là `failed`, không thành công giả. Handoff chỉ là tín hiệu tại thời điểm chuyển máy. Model và rules có thể bỏ sót hoặc nhầm; trạng thái `answered` là suy luận cần review, không phải xác minh đúng kiến thức. Các cuộc bị ngắt trước khi ghi nhận hoặc tiến trình dừng giữa cuộc không tự có transcript để replay; trạng thái chờ cần đối soát thủ công.

Khi session tiếp tục, consolidate hợp lệ chỉ được dùng lại nếu fingerprint khớp checkpoint hiện tại; kết quả cũ hoặc không chứng minh được thuộc checkpoint mới không được tái dùng. Fingerprint chỉ là liên kết nội bộ, không phải bằng chứng ẩn danh.

Đã quan sát **hai lần bỏ sót ở model thật** sau khi session giả lập tiếp tục. Lần đầu có kết quả `completed` nhưng không có candidate dù agent nói chưa có thông tin cho câu hỏi mới. Lần kiểm tra độc lập thứ hai, sau khi prompt dự phòng đã được làm rõ, CLI ghi revision 2 là `completed`, nguồn `independent`, 0 candidate cho câu hỏi giả lập `Virelium-73`; câu trả lời của agent vẫn nói chưa có thông tin. Không chạy lại hai ca này để tìm kết quả thuận lợi và không xử lý đặc biệt tên chất giả lập. Output thô của extractor không được lưu; chưa đo độ bao phủ câu trả lời, nên `completed` chỉ xác nhận xử lý thành công, **không bảo đảm phát hiện đủ câu chưa giải quyết**.

**Kiểm chứng trước cutover PostgreSQL trên dữ liệu giả lập:** bộ test liên quan đạt **141 passed, 1 deselected, 0 skipped** trên Windows/Python 3.14; test pytest stdio có model thật được bỏ chọn và đường stdio MCP thật được chạy riêng. Smoke dùng `gpt-4.1-mini`, PostgreSQL tạm và MCP stdio, tắt RAG: runner C.4 `full` và `baseline_no_memory` đều `completed` với ledger riêng; CLI tiếp tục session đạt revision 2 `completed` và giữ tín hiệu không chắc. Năm candidate hiện tại trong ba cuộc đều `unknown`, không có knowledge gap được duyệt; việc nhóm câu theo chữ chuẩn hóa không chứng minh đó là năm câu hỏi khác nghĩa. Baseline có hành vi chờ/chuyển người lặp; smoke không đánh giá chất lượng tư vấn. Không đo số lượt gọi mạng thực tế; regression riêng xác nhận consolidate mới khi resume không gọi model bổ sung. Dữ liệu, database, trace và log của smoke đã được xóa sau khi dừng PostgreSQL tạm. Hai lần bỏ sót trước đó vẫn là bằng chứng lịch sử và không được chạy lại. Xem [checklist C.5](docs/plan-tracking/m1/c5-cai-tien.md) và [báo cáo đánh giá C.5 M1](docs/eval/reports/2026-11-16/c5-m1-eval-2026-11-16.md) để biết chi tiết và giới hạn; chưa đo độ bao phủ phát hiện.

Xem trạng thái và candidate revision hiện tại bằng `python -m core.backoffice.improve --synthetic-authorized calls` hoặc thay `calls` bằng `candidates`; mỗi candidate hiển thị occurrence, nguồn, lượt và bằng chứng khi có. Lệnh in dữ liệu giả lập ra terminal: tránh ghi log hay chia sẻ đầu ra. Dùng `id` candidate với `core.backoffice.improve.knowledge_gap --synthetic-authorized review ...`; chỉ revision hiện tại `completed` được review/publish, case trong lần phân tích lỗi vẫn xem được nhưng phải xử lý lỗi trước khi review. Ví dụ `propose` dưới đây chỉ dành cho đường nhập feedback thủ công.

Trong view `candidates`, thêm `--candidate-id <id>` để lọc, `--all-revisions` để xem cả lịch sử; mặc định chỉ hiện revision hiện tại. Mỗi dòng có trạng thái và lý do của cuộc hiện tại, trạng thái revision, revision hiện tại và nguồn trích xuất, cùng occurrence; revision cũ chỉ để đối chiếu, không được review/publish. Các cờ này không in thêm transcript nhưng output vẫn nhạy cảm.

### Đánh giá độ bao phủ raise C.5

Workflow này chỉ đọc snapshot PostgreSQL C.5 và file adjudication **giả lập được phép**; không gọi model, không tự gán nhãn/ghép ngữ nghĩa và không sửa ledger hay tri thức. Người thực hiện xác nhận dữ liệu giả lập bằng cờ; công cụ không thể xác thực nguồn hoặc danh tính người gán nhãn. Bảo vệ file nhãn, ledger và output như dữ liệu nhạy cảm; không đưa transcript hay bí mật vào file nhãn. Danh sách scenario dev hiện có không tự là nhãn người.

Trước hết người phụ trách xem hội thoại giả lập được phép và gán sự kiện agent không chắc, kể cả khi đã trả lời sau; cuộc không có sự kiện là negative. Xem ledger bằng lệnh `calls` và `candidates` ở trên, rồi đối chiếu thủ công candidate với sự kiện, bao gồm candidate thiếu câu hỏi. Có thể nối nhiều candidate với một sự kiện hoặc ngược lại; chỉ khai báo liên kết đã được người phụ trách xác nhận. Không suy ra knowledge gap, tính đúng của câu trả lời hoặc khả năng phát hiện câu trả lời sai nhưng tự tin. Nên gán nhãn trước khi xem candidate và QA cả các cuộc không raise.

File JSON sau minh họa **cấu trúc**, không phải kết quả hay nhãn nghiên cứu. Thay các tham chiếu bằng giá trị thực tế từ cùng ledger; `annotator` và event ID là mã ngắn không chứa khoảng trắng hoặc nội dung hội thoại, chỉ dùng chữ/số ASCII, `_`, `-`, `.`:

```json
{
  "schema_version": 1,
  "annotator": "reviewer-id",
  "calls": [{
    "call_ref": "CALL-REF-FROM-LEDGER",
    "revision": 1,
    "status": "completed",
    "reason": null,
    "extraction_source": "consolidate",
    "adjudicated": true,
    "events": [{"id": "E1"}, {"id": "E2"}],
    "candidate_ids": ["CANDIDATE-ID-FROM-LEDGER"],
    "matches": [{"event_id": "E1", "candidate_id": "CANDIDATE-ID-FROM-LEDGER"}]
  }]
}
```

Mỗi cuộc đúng một lần, `events` là danh sách đầy đủ sự kiện do người xác nhận (mảng rỗng nghĩa là negative), `candidate_ids` là toàn bộ ID của revision hiện tại (kể cả chưa ghép), `matches` là toàn bộ liên kết do người xác nhận, `adjudicated: true` xác nhận đã hoàn tất đối chiếu. Ghi cả snapshot `revision`, `status`, `reason`, `extraction_source` đúng như lệnh `calls`; mọi candidate phải thuộc đúng cuộc/revision. Bất kỳ snapshot cũ, ID thiếu/thừa/trùng hoặc liên kết không hợp lệ sẽ bị từ chối. Bao gồm cả các cuộc không assessable để thống kê trạng thái; dữ liệu sự kiện của chúng không vào chỉ số.

```bash
python -m core.backoffice.improve.coverage --annotations <protected-labels.json> --synthetic-authorized
```

JSON stdout gồm số cuộc đã gán nhãn, tổng cuộc hiện tại trong ledger và số cuộc chưa được gán nhãn; status counts và phân vùng chỉ tính trên các cuộc có trong file nhãn. Output cũng có chi tiết ID chưa ghép và chỉ số kèm tử/mẫu số. Chỉ `completed` với nguồn `consolidate` hoặc `independent` và không có lý do lỗi là assessable; `consolidate_partial`, `failed`, `restricted` và trạng thái chưa hoàn tất/thiếu dữ liệu được báo riêng. Event recall đo sự kiện được ghép, false-raise rate đo cuộc negative có candidate; candidate chưa ghép không tự chứng minh sai nếu adjudication sai. Mẫu số bằng 0 cho `rate: null`. Đây là kết quả trên mẫu đã chọn, không phải bằng chứng bao phủ mọi cuộc hay kiến thức thiếu; xem lại chất lượng nhãn và thiên lệch lấy mẫu.

Chạy tại thư mục repo; cần artifact `feedback.json` từ bước trên và `session_ref` của cuộc gọi trong artifact. Chỉ nhập dữ liệu giả lập được phép xử lý; tránh đưa dữ liệu nhạy cảm vào tham số dòng lệnh, lịch sử shell hoặc log.

```bash
python -m core.backoffice.improve.knowledge_gap --synthetic-authorized propose --feedback feedback.json --id G1 --session-ref <session_ref> --question "Câu hỏi giả lập?"
python -m core.backoffice.improve.knowledge_gap --synthetic-authorized review --id G1 --category knowledge_gap --rationale "Đã xác nhận thiếu kiến thức" --reviewer QA --answer "Nội dung đã duyệt" --source "Nguồn có thẩm quyền"
python -m core.backoffice.improve.knowledge_gap --synthetic-authorized publish --id G1
python -m core.knowledge.sparse_colbert.impl.ingest
python -m core.knowledge.sparse_colbert.impl.indexer
python -m core.backoffice.improve.knowledge_gap --synthetic-authorized check
```

Các phân loại khác: `retrieval`, `tool`, `unclear`, `handoff`; chúng không được publish thành kiến thức. `review` ghi nhận xác nhận của người vận hành, không tự xác thực nguồn hay quyền truy cập. `publish` tạo Markdown trong `knowledge/approved/` và case truy hồi trong `eval/testsets/knowledge_regression/`, không ghi đè. `check` chỉ kiểm tra chunk được truy hồi; `NOT RETRIEVED` không chứng minh tài liệu bị thiếu, còn `ERROR` nghĩa là truy hồi không được kiểm tra do lỗi hoặc timeout. Ingest/index yêu cầu các phụ thuộc RAG, Qdrant và model; indexer hiện **xóa và tạo lại collection**. Duyệt, reindex và chạy regression vẫn do người vận hành thực hiện.

#### Regression câu trả lời agent

Sau khi case giả lập đã được người phụ trách review/publish và sparse index được cập nhật có kiểm soát, chạy tại root repo:

```bash
python -m core.backoffice.improve.answer_regression --synthetic-authorized run --id G1 --out <protected-observation.json>
python -m core.backoffice.improve.answer_regression --synthetic-authorized review --observation <protected-observation.json> --reviewer <reviewer> --rationale "Lý do kiểm tra" --verdict pass --out <protected-review.json>
```

Lệnh `run` kiểm tra candidate vẫn thuộc revision hiện tại đã hoàn tất, đối chiếu case và tài liệu đã publish với review trong database, rồi chạy một cuộc một lượt qua `CallAgent` thật, memory tắt, sparse retriever và model cấu hình. File kết quả ghi câu trả lời, nội dung/nguồn đã duyệt, ID chunk truy hồi và model; không ghi đè. `observable_failure` nếu không có câu trả lời, có fallback, hoặc chunk có đúng ID và nội dung đã duyệt không xuất hiện trong docs của agent; retrieval rỗng hoặc timeout không chứng minh tài liệu thiếu. `pending_human_review` chỉ nghĩa các kiểm tra quan sát này đạt, **không phải câu trả lời đúng**. Người phụ trách phải đối chiếu câu trả lời với nguồn, xem có căn cứ và cam kết không được phép hay không, rồi ghi `pass` hoặc `fail` bằng lệnh review; không thể `pass` một `observable_failure`. Review ghi hash kết quả, người và lý do nhưng không xác thực danh tính hay nội dung. Trường hợp sai trả mã lỗi khác 0; rerun tạo file mới để truy vết. Chỉ dùng dữ liệu giả lập được phép; bảo vệ/xóa file, log và bản sao vì regex không bảo đảm ẩn danh. Đây là regression riêng, không phải golden set hay đánh giá BTC chính thức.

Regression làm nóng sparse retriever trước cuộc gọi để thời gian tải model không bị tính vào timeout 5 giây của truy vấn đầu; nếu warm-up lỗi thì lệnh dừng, không tạo observation thành công.

`run` lưu hash observation trong PostgreSQL và ghi toàn bộ nội dung thực sự được stream tới khách, kể cả phần trước tool. `review` yêu cầu cùng database/schema, xác minh hash và các checks, kiểm tra lại revision, trạng thái hạn chế, review và tài liệu trước quyết định. Database và file là ranh giới tin cậy: hash không bảo vệ trước người có quyền sửa database; không xác thực danh tính người duyệt. Chỉ dùng dữ liệu giả lập: đầu vào và đầu ra có thể chứa tên, địa chỉ và dữ liệu nhạy cảm mà regex không che được; không dùng dữ liệu khách thật.

**Thử nguồn BTC trên dev:** J011/call_2/lượt 1 hỏi điều khiển từ xa và hẹn giờ; BTC `policy/spec-gia-dung.md` mục `SP-FAN-01` xác nhận remote và hẹn giờ 8 giờ. AI review thử phân loại `retrieval`, publish bị từ chối: đây không phải knowledge gap hay phê duyệt của người. Trên Qdrant 1.20.1 localhost riêng với đúng một chunk BTC, sparse BM25 + BGE-M3 ColBERT index thành công và truy hồi `SP-FAN-01` hạng 1. Lần agent đầu chưa warm-up bị timeout, không có docs và gọi nhầm F-409 là máy lọc không khí; sau sửa warm-up, `gpt-4.1-mini` nhận `SP-FAN-01` và nói có điều khiển từ xa, hẹn giờ 8 tiếng, phù hợp hai thông tin nguồn theo đối chiếu của AI. Đây là một control giả lập, không phải đánh giá chính thức hay review của người; không chứng minh vòng publish knowledge gap. Lần download model trước bị gián đoạn khi còn file `.incomplete`; lần sau hoàn tất. Server/index và file trial riêng đã xóa, cache model dùng chung giữ lại.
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

Bộ test riêng của team nằm ở `eval/testsets/private_v1/` (30 kịch bản, 74 cuộc, 381 lượt khách; 12 ca khó J051–J062). Thay `BTC-Data-Vong1-TEAMS/test_set/public_sample` bằng `eval/testsets/test_v1` trong các lệnh trên. Bộ này **đóng băng sau khi duyệt**: chỉ chạy để chấm vòng 0 / vòng 1, không đọc nhãn hay transcript khi chỉnh prompt / code; muốn thử nghiệm thì dùng `eval/testsets/dev/` (32 kịch bản còn lại) hoặc 7 mẫu BTC.

Theo gói cập nhật BTC 11/2026 (`mock_tools.py`, `reference_eval.py`, `tools.schema.json` chép đè vào `BTC-Data-Vong1-TEAMS/`): sau lượt khách cuối của mỗi cuộc, runner gửi thêm **một lượt agent với `customer_text` rỗng** để agent đọc lại đơn và gọi `order.create` (`--no-closing-turn` để tắt; harness thay chuỗi rỗng bằng `CLOSING_CUE` trong `core/agent/prompts.py`). Trace ghi `tool_calls[].result` nên script chấm nhận mã đơn tạo ở cuộc trước. Đơn từ 2 máy lọc không khí: agent báo giá bằng `pricing__quote_order` rồi tạo một đơn `order__create(lines=[...])`.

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
