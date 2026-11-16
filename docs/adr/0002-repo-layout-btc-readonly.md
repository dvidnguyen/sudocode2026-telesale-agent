# ADR 0002: Gói BTC chỉ đọc, data và simulator của team ra root, experiments tách khỏi core

**Ngày:** 2026-11-14 · **Trạng thái:** accepted · **Thay một phần:** ADR 0001 (`contracts/`, `interface/ impl/ mock/` cho mọi module)

## Bối cảnh

- `BTC-Data-Vong1-TEAMS/` trộn đồ BTC phát với đồ team làm. Toàn bộ `data/` (journey, EDA, 146 hội thoại dev, bộ test ASR)
  và gần hết `simulator/` (PR #8 chuyển vào) là của team. Khi BTC phát gói mới (11/2026), phải lọc tay file nào của ai.
- `contracts/schemas/` là bản chép schema BTC. `tools.schema.json` đã lệch bản BTC 11/2026 (thiếu `pricing.quote_order`,
  `order.create(lines)`), và không code nào đọc thư mục này.
- `core/` chứa cả code không chạy trong agent: 2 bản RAG chỉ để so sánh, playground seq2seq, 2 bản ITN đã bị thay bởi `core.speech.itn`.
- Có 2 file compose: `docker compose up` chọn `compose.yaml` (Qdrant) nên không bật Postgres.

## Quyết định

- `BTC-Data-Vong1-TEAMS/` chỉ chứa đúng gói BTC phát, không sửa. Gói mới thì chép đè.
- `data/` (root) chứa data team tự tạo. `simulator/` (root) chứa code simulator, thay shim cũ. Simulator đọc source facts BTC
  từ `SIM_DATA_ROOT` (mặc định `BTC-Data-Vong1-TEAMS`) và data team từ `REPO_ROOT/data`. `SIM_JOURNEY_FILE` tính từ root repo
  (giá trị mặc định `data/customer_journey_final.csv` không đổi).
- Bỏ `contracts/`. Schema dùng thẳng `BTC-Data-Vong1-TEAMS/schemas/`.
- `experiments/` chứa code đã thử, agent không import: `rag/rag_dense`, `rag/rag_hybric`, `normalization/` (playground, evaluator cũ,
  `itn.py`, `structured_itn.py`). Test của nó vẫn chạy trong pytest. Phần chấm RAG dùng chung tách ra `core/rag_eval.py`.
- Một `compose.yaml` cho Postgres + Qdrant, tên project cố định `callcenter-agent-data` để giữ volume cũ.

## Phương án đã cân nhắc

- **Để nguyên simulator trong thư mục BTC (PR #8):** không phải đổi đường dẫn, nhưng
  vẫn trộn đồ hai bên và cần `where = [".", "BTC-Data-Vong1-TEAMS"]` cùng shim `simulator/__init__.py` ở root.
- **Xoá hẳn các bản RAG / ITN không dùng:** gọn hơn, nhưng mất khả năng tái lập số đo trong `docs/architecture/rag.md` và báo cáo ASR.

## Hệ quả

- Đường dẫn cũ `BTC-Data-Vong1-TEAMS/data/...` và `BTC-Data-Vong1-TEAMS/simulator/...` đổi thành `data/...` và `simulator/...`.
  `eval/runs/` và CHANGELOG giữ đường dẫn cũ vì là lịch sử.
- Sau khi kéo thay đổi: cài lại editable package (`uv pip install --python .venv/bin/python -e '.[dev]'`) để entry point
  `sim-*` trỏ đúng `simulator/` mới. Audio ASR tải về `data/asr_team/audio/` (`scripts/download_asr_audio.sh`).
- `core/input_processing/` giữ trong core, chưa nối vào graph; khi làm gateway voice cần đi qua `core.loop.normalize.normalize_text`
  để kênh voice và kênh chat chuẩn hóa giống nhau.
