# sudocode2026-telesale-agent

Agent telesale / call-center cho SUDO CODE 2026 vòng 1. Agent nhận diện khách, nhớ khách qua nhiều cuộc gọi, gọi tool của BTC, trả lời bám policy (RAG) và có guard chặn giá bịa hoặc lộ thông tin nội bộ.

Một cuộc gọi đi qua `CallAgent` (`app.py`) theo 3 bước: `start_call` → `respond` (mỗi lượt) → `end_call`.

Đọc tiếp: luồng xử lý đầy đủ `docs/architecture/pipeline.md` · MCP `docs/architecture/mcp.md` · audio từ kịch bản + bộ test ASR `docs/architecture/audio.md` · đầu vào audio + text `docs/architecture/input-pipeline.md` · so sánh ASR `docs/architecture/asr-benchmark.md` · cấu trúc repo `docs/REPO_GUIDE.md` · kế hoạch và tiến độ M1 `docs/plan-m1/`.

## Chạy thử trong 10 phút

```bash
# 1. Cài (cần Python ≥ 3.11, uv, Docker) — chi tiết ở mục "Cài đặt"
uv venv .venv --python ">=3.11" && uv pip install --python .venv/bin/python -e '.[dev]'
cp .env.example .env                      # điền DEEPSEEK_API_KEY
docker compose -f docker-compose.yml up -d --wait

# 2. Test không cần API key (159 test, ~20 s)
LANGSMITH_TRACING=false .venv/bin/pytest -q

# 3. Cuộc 1: chị Hoa (C001) gọi hotline, hỏi máy lọc, hẹn hỏi chồng
.venv/bin/harness-chat --phone 0984726714 --rag none
#   Khách: phòng ngủ 25m2 có bé nhỏ, tầm 5 triệu, máy nào hợp em
#   Khách: ok để chị hỏi ông xã, mai 10h gọi lại chị nhé
#   Khách: /quit            → [memory] outcome=hen_goi_lai writes=… summary=ok

# 4. Cuộc 2 (2 ngày sau): agent nhận ra khách, mở đầu tiếp nối, không hỏi lại
.venv/bin/harness-chat --phone 0984726714 --rag none --on 2026-10-17
#   Khách: alo, chồng chị đồng ý rồi, chốt đi em, giao về 12 ngõ 38 Hoàng Cầu Đống Đa
#   → agent nhắc AirPure Y 5.200.000đ, đọc lại đơn, gọi order__create. SĐT / địa chỉ vào model dạng [PHONE_1] / [ADDRESS_1]

# 5. Xem dataset đang ở đâu so với yêu cầu
.venv/bin/python -m simulator.quality_report
```

## Các phần trong repo

| Đường dẫn | Công dụng |
|---|---|
| `app.py` | `CallAgent`: lắp DB, graph và tools lại với nhau. Quản lý vòng đời một cuộc gọi |
| `gateway/cli.py` | Chat với agent trên terminal (`harness-chat`) |
| `core/identity/` | Biết ai đang nói: tra CRM lúc bắt máy, theo dõi lại từng lượt (chung SĐT, khách tự đọc số) |
| `core/loop/` | LangGraph: `perceive → retrieve → turn → tools ⇄ agent → guard`, prompt, 10 tool, guardrail. `pii.py`: vault che SĐT / địa chỉ trước khi vào model và checkpoint. `observe.py`: trích xuất theo lượt (intent, questions, claims, facts) chạy nền sau mỗi câu trả lời |
| `mcp_servers/` | Hai MCP server (C.3): `catalog/` bọc tool BTC, `memory/` bọc long-term memory; CLI tự spawn qua stdio |
| `core/mcp/` | Client MCP của harness (`MCPClient`), proxy giữ dáng cũ cho brief / identity, danh sách server local |
| `core/memory/` | Long-term memory trên Postgres. Gồm Call Brief lúc bắt máy, consolidate lúc kết thúc cuộc (trả `memory_writes` theo BTC) và `sweep.py` đóng cuộc bị lỗi trích xuất |
| `core/rag_sparse_colbert/` | RAG policy đang dùng: BM25 + ColBERT rerank (BGE-M3) trên Qdrant |
| `core/rag_dense/`, `rag_hybric*/` | Các biến thể RAG đã thử, dùng để so sánh (`eval/reports/rag_comparison_report.md`) |
| `config/` | Đọc `.env`, cấu hình LLM provider |
| `contracts/schemas/` | Schema dùng chung: call_brief, handoff_brief, tools, trace_log |
| `BTC-Data-Vong1-TEAMS/` | Dữ liệu và mock tools của BTC (**không sửa**) và simulator sinh hội thoại (`simulator/`) |
| `docs/architecture/` | Thiết kế hiện hành: `harness-graph.md`, `identity.md`, `rag.md`, `audio.md`, `input-pipeline.md`, `asr-benchmark.md` |
| `core/speech/` | Chuẩn hóa trước TTS: số, mã, tên → lời đọc theo miền (`lexicon.json`) |
| `BTC-Data-Vong1-TEAMS/data/asr_team/` | Bộ test ASR của team (format `asr/` của BTC): `ground_truth.json`, segments, manifest; WAV không vào git |
| `run_eval.py` | Entry point BTC chạy khi chấm chéo: kịch bản → trace JSONL (mục "Đánh giá") |
| `eval/runners/` | Runner C.4 (`run_scenarios.py`), ghi + validate trace (`trace.py`), bảng A.6 (`score.py`), vòng dev 7 mẫu (`run_samples.py`); `eval/runs/<ngày>/` kết quả từng lần chạy; `eval/reports/` báo cáo RAG; `eval/review/` trang duyệt journey |
| `config/playbook.md` | Luật nghiệp vụ của agent (playbook BTC PB-*, QT, KM, HD) có `version`; nạp vào system prompt lúc chạy, sửa luật ở đây không sửa code; `HARNESS_PLAYBOOK` trỏ file khác. `core/loop/prompts.py` chỉ giữ khung (vai, cách nói, cơ chế câu chờ, token PII) |
| `eval/testsets/` | Kịch bản gán nhãn format BTC sinh từ `data/dev`: `test_v1/` (30 kịch bản đóng băng, gồm 12 ca khó) và `dev/` (32 kịch bản để chỉnh). `split.json` tiêu chí chia, `build_from_dev.py` sinh lại + `--check`, `overrides.json` nhãn tay có bằng chứng, `review.py` trang duyệt nhãn (`review_state.json`) |
| `tests/`, `core/*/tests/` | Test cấp app và test của từng module |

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

Tải audio bộ test ASR (tùy chọn, chỉ cần khi chạy hoặc chấm ASR): 43 file WAV, khoảng 342 MB, không nằm trong git mà ở
dataset Hugging Face [`dvidnguyen/sudocode2026-asr-audio`](https://huggingface.co/datasets/dvidnguyen/sudocode2026-asr-audio).
Dataset bị khóa: vào trang dataset, bấm **Request access**, ghi họ tên trong team và chờ chủ repo duyệt. Mỗi người đăng
nhập bằng tài khoản HF của mình (token quyền read), không dùng chung token.

```bash
.venv/bin/hf auth login                                     # một lần, dán token read của bạn
.venv/bin/hf download dvidnguyen/sudocode2026-asr-audio --repo-type dataset --revision 7d087c0 \
  --include "audio/*" --local-dir BTC-Data-Vong1-TEAMS/data/asr_team
ls BTC-Data-Vong1-TEAMS/data/asr_team/audio/*.wav | wc -l   # phải ra 43
```

File nằm cạnh `ground_truth.json` và các file `Sxxx.segments.json`. Revision `7d087c0` khớp với đáp án hiện tại (S133 làm
lại audio ngày 2026-11-12); khi audio được tạo lại thì revision mới ghi ở `docs/architecture/audio.md`. Cách tạo lại
audio: `docs/architecture/audio.md` mục 8; chạy và chấm ASR: `docs/architecture/asr-benchmark.md`.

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

```bash
.venv/bin/python -m simulator.quality_report                      # gate chất lượng data/dev, journey cần sinh lại
.venv/bin/python -m simulator.quality_report --md docs/data/dataset_report.md   # mô tả dataset nộp kèm
.venv/bin/sim-batch --journeys J008,J030 --redo                   # sinh lại đúng các journey đó
```

Bổ sung journey (ca khó) có người duyệt trước khi sinh:

```bash
.venv/bin/python -m simulator.journey_drafts check      # dựng + kiểm 12 journey nháp (data/journey_drafts.json)
.venv/bin/python eval/review/server.py                  # trang duyệt: http://127.0.0.1:8765, lưu vào eval/review/journeys.json
.venv/bin/python -m simulator.journey_drafts promote    # đưa journey ĐÃ DUYỆT vào customer_journey_final.csv
.venv/bin/sim-batch --journeys J051,J052 --redo         # sinh hội thoại cho journey vừa đưa vào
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

Lệnh BTC chạy khi chấm (`BTC-Data-Vong1-TEAMS/README.md`, "Quy trình chấm chéo"). Cần `.env` có `DEEPSEEK_API_KEY`, Postgres đang chạy (`docker compose -f docker-compose.yml up -d --wait`); RAG tự bật khi có Qdrant + index, không có thì chạy không tài liệu và ghi rõ trong log (`--rag none` để tắt hẳn).

```bash
# 1. Chạy bộ kịch bản ở hai cấu hình → trace JSONL đúng schemas/trace_log.schema.json (mỗi lượt một dòng)
python run_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --config full --out runs/full.jsonl
python run_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --config baseline_no_memory --out runs/baseline.jsonl

# 2. Chấm bằng script BTC (con số chính thức)
python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample \
    --trace runs/full.jsonl --baseline runs/baseline.jsonl --out runs/report.json

# 2'. Hoặc chấm + in bảng A.6 dạng markdown kèm ngưỡng M1, số đo thêm và danh sách ca sai (gọi đúng script BTC bên trong)
python -m eval.runners.score --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample \
    --full runs/full.jsonl --baseline runs/baseline.jsonl --out runs/report.json      # → runs/report.md
```

Bộ test riêng của team nằm ở `eval/testsets/test_v1/` (30 kịch bản, 74 cuộc, 381 lượt khách; 12 ca khó J051–J062). Thay `BTC-Data-Vong1-TEAMS/test_set/public_sample` bằng `eval/testsets/test_v1` trong các lệnh trên. Bộ này **đóng băng sau khi duyệt**: chỉ chạy để chấm vòng 0 / vòng 1, không đọc nhãn hay transcript khi chỉnh prompt / code; muốn thử nghiệm thì dùng `eval/testsets/dev/` (32 kịch bản còn lại) hoặc 7 mẫu BTC.

Theo gói cập nhật BTC 11/2026 (`mock_tools.py`, `reference_eval.py`, `tools.schema.json` chép đè vào `BTC-Data-Vong1-TEAMS/`): sau lượt khách cuối của mỗi cuộc, runner gửi thêm **một lượt agent với `customer_text` rỗng** để agent đọc lại đơn và gọi `order.create` (`--no-closing-turn` để tắt; harness thay chuỗi rỗng bằng `CLOSING_CUE` trong `core/loop/prompts.py`). Trace ghi `tool_calls[].result` nên script chấm nhận mã đơn tạo ở cuộc trước. Đơn từ 2 máy lọc không khí: agent báo giá bằng `pricing__quote_order` rồi tạo một đơn `order__create(lines=[...])`.

```bash
.venv/bin/python -m eval.testsets.build_from_dev            # sinh lại test_v1/ + dev/ từ data/dev, catalog, CRM (nhãn kèm bằng chứng _evidence)
.venv/bin/python -m eval.testsets.build_from_dev --check    # test_v1 trên đĩa có khớp bản build không (CI của bộ đóng băng)
.venv/bin/python -m eval.testsets.review                    # duyệt nhãn: http://127.0.0.1:8766, lưu vào eval/testsets/review_state.json
```

Nhãn lấy từ transcript dev (lời khách, tool dev agent đã gọi), sự thật ngày gọi tính bằng mock tool của BTC (giá, KM, tồn kho), hồ sơ CRM (`seed_history` nằm trong `call_1` theo `scenario_format.md`); `callback_at` chỉ là fact khi khách nêu giờ và không từ chối hẹn. Nhãn tay (12 ca khó + vài ca thường) trong `overrides.json`, mỗi mục ghi `_why`; `order_id` của đơn tạo lúc chạy ghi bằng chuỗi giữ chỗ, script BTC 11/2026 đối chiếu với mã `order.create` trả về ở cuộc trước. Tiêu chí chọn 30/32 ở `eval/testsets/split.json`.

Mỗi kịch bản chạy trên một schema Postgres riêng (bộ nhớ trống, mock tool sạch) rồi xoá; `baseline_no_memory` là `CallAgent(memory_enabled=False)`, cùng model và tham số. Trace ghi từ ranh giới harness: `ttft_ms` là lúc câu đầu tiên tới khách (có thể là câu chờ trước khi gọi tool), `_ttft_content_ms` là câu đầu sau khi có kết quả tool. Các field bắt đầu bằng `_` là của team, script BTC bỏ qua. Vòng dev trên 7 mẫu BTC: `eval/runners/run_samples.py eval/runs/<ngày>` chạy cả hai cấu hình và chấm luôn.

## Lưu ý (2026-11-06)

- `scripts/install.sh` đang lỗi. `docker compose up` không có `-f` sẽ chọn `compose.yaml` (Qdrant) thay vì Postgres, và bước tạo bảng còn import `core.loop.stores` (đã đổi thành `core.memory.connect`). Hãy cài theo các bước ở trên.
- `requirements.txt` không cài được (`fsspec` xung đột với `FlagEmbedding`). Bước 2 ở trên chỉ cài những gói RAG thật sự cần.

## Quy ước

- Dữ liệu nguồn bám `BTC-Data-Vong1-TEAMS/` (catalog, policy, schemas). Không đưa đáp án hay nhãn eval vào journey sheet.
- Không commit `.env`, log, cache hay file sinh tạm.
- Thêm hoặc đổi thư mục cấp 1-2 thì cập nhật bảng "Các phần trong repo".
