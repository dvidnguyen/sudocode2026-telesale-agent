# Lệnh chi tiết

Chạy từ thư mục gốc repo. Chưa bật venv thì thêm `uv run --no-sync` trước `python …` / `harness-…` (như README).

Phần lệnh dài đã tách khỏi README gốc cho gọn: vLLM qua SSH tunnel, GPU Manager, `harness-chat` và simulator, nhập feedback M1, Knowledge Gap Loop (C.5), tải audio bộ test ASR. Nội dung giữ nguyên từ README cũ. Cấu trúc repo: [REPO_GUIDE.md](REPO_GUIDE.md). Chạy đánh giá: [eval/how-to-run.md](eval/how-to-run.md).

## Voice: cấu hình theo máy

`bash scripts/setup_voice.sh --yes` tự nhận máy và ghi `.env.voice`; `bash scripts/run_voice.sh` bật TTS, ASR, gateway và UI (đang chạy `harness-api` / `pnpm dev` riêng thì tắt trước để không trùng cổng). Chạy lại setup thì giữ backend ASR, cài đặt `whisper.cpp` và công tắc prompt đang có (bản cũ ở `.env.voice.bak`). Biến trùng: shell, rồi `.env.voice`, rồi `.env`.

| Máy | `--profile` | ASR | TTS |
|---|---|---|---|
| macOS Apple Silicon | `mac` | `whisper.cpp` nếu có, không thì GPU của Mac | CPU |
| Linux / Windows có card NVIDIA | `gpu` | CUDA | CUDA |
| Linux / Windows không có GPU | `cpu` (máy yếu: `cpu-low`) | CPU, chậm hơn | CPU |

Linux server có card NVIDIA cài từ đầu: `bash scripts/setup_gpu.sh` (thay cho `install.sh` + `setup_voice.sh`). Linux và Windows chưa được chạy thử.

**`whisper.cpp`** (cùng model Whisper large-v3-turbo, qua `whisper-server`; trên M1 Pro trung vị 809 ms so với 1437 ms mỗi câu, WER 9,1% so với 8,5%: [báo cáo](eval/reports/2026-11-27-voice-latency.md)). Máy đã setup bằng cách cũ chuyển một lần; script tự tải model (~1,6 GB), có sẵn file thì thêm `--asr-cpp-model <đường dẫn>`:

```bash
bash scripts/setup_voice.sh --yes --asr-backend whisper_cpp
```

Quay lại: `--asr-backend whisper_turbo`. `whisper-server` do `run_voice.sh` bật (cổng 8012, log `logs/voice/asr.log`); chạy riêng `harness-api` thì mọi lượt thoại lỗi nhận giọng. Backend này không dùng prompt từ vựng.

Thử lớp xử lý giọng trên server: `http://localhost:3000/test-console` → **Gọi thoại** → **Lớp mới (server)**; `VOICE_RECORD=true` trong `.env` để ghi âm vào `data/voice_calls/`. Test riêng ASR / TTS, xử lý lỗi: [voicestream](architecture/voice/voicestream/README.md).

## Test

Test cần `.env` có key của provider đang dùng. Thử nhanh một cuộc qua UI: `uv run --no-sync python scripts/smoke_e2e.py`. Nhóm C.5 (`tests/test_c5*.py`, `tests/test_knowledge_gap.py`) cần database riêng, không có thì báo `HARNESS_POSTGRES_URI is required`; đặt `C5_TEST_POSTGRES_URI` trong shell (không đọc từ `.env`):

```bash
docker compose exec postgres createdb -U telesale telesale_test
```

```bash
C5_TEST_POSTGRES_URI=postgresql://telesale:telesale@127.0.0.1:5432/telesale_test uv run --no-sync python -m pytest -q
```

## vLLM và GPU Manager

**vLLM qua SSH tunnel riêng:** chạy vLLM trên máy GPU với host `127.0.0.1` và port `8000`. Từ máy chạy Agent, giữ tunnel mở:

```bash
ssh -N -L 18000:127.0.0.1:8000 -p <ssh-port> <ssh-user>@<gpu-host>
```

Trong `.env`, đặt `HARNESS_PROVIDER=vllm`, `VLLM_BASE_URL=http://127.0.0.1:18000/v1` và `VLLM_MODEL` bằng ID từ `GET /v1/models`. Nếu vLLM bật xác thực, đặt `VLLM_API_KEY` cùng giá trị. Tunnel không tự tạo khi chạy Agent; nếu Agent chạy trong container, localhost là của container đó và cần định tuyến riêng. Trên web, cấu hình runtime lưu trong DB ưu tiên hơn `.env`: chọn provider `vllm` và model trong trang Models. Không mở vLLM không xác thực ra Internet.

Tùy chỉnh vLLM: `VLLM_MAX_OUTPUT_TOKENS` mặc định **512**, `VLLM_TIMEOUT` mặc định **120 giây**. `VLLM_TEMPERATURE` ghi đè `HARNESS_AGENT_TEMPERATURE`; nếu không khai biến này thì dùng nhiệt độ chung (mặc định 0), nếu khai rỗng thì không gửi tham số temperature. Tổng prompt và output vẫn phải nằm trong context mà server vLLM phục vụ. Các tùy chọn này đọc khi dựng model; khởi động lại gateway sau khi sửa.

**GPU Manager:** cài dependency bằng `python -m pip install -r tools/gpu_vllm/BACKEND/requirements.txt`, rồi chạy `python -m uvicorn main:app --host 127.0.0.1 --port 8507` từ `tools/gpu_vllm/BACKEND/` và mở `http://127.0.0.1:8507`. Cấu hình SSH mặc định tùy chọn qua `BACKEND/.env` (`GPU_SSH_HOST`, `GPU_SSH_PORT`, `GPU_SSH_USERNAME`, `GPU_SSH_PASSWORD` hoặc private key); file này không được commit. Mật khẩu lưu trong file local là plaintext; ưu tiên SSH key và giới hạn quyền truy cập. Dashboard có quyền sử dụng credential SSH, chỉ bind localhost và không công khai.

## Tải audio bộ test ASR (tuỳ chọn)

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
