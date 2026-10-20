# Runbook: chạy simulator C-A (pilot → 120 session)

Runbook này ghi lại các bước đi từ môi trường trống đến lúc có transcript. Thứ tự là: setup, pilot 1 journey, review, rồi chạy full 50 journey (120 session).

## 0. Tổng quan pipeline

```text
BTC-Data-Vong1-TEAMS/data/customer_journey_final.csv   (120 session / 50 journey)
        │  context_loader + role_facts (validate với catalog, inventory, CRM qua eval/mock_tools.py)
        ▼
customer_facts ──► Customer actor C (mặc định provider openai)
agent_facts    ──► Agent actor A    (mặc định provider deepseek) ──► tool calls trên BTC mock_tools
        │  conversation_loop: C/A lần lượt nói, theo dõi patience, kết thúc theo outcome
        ▼
batch_run: chạy theo journey; session sau nhận memory của session trước
        ▼
outputs/runs/<run_id>/transcripts.jsonl, simulator_log.jsonl, errors.jsonl, manifest.json
```

Chi tiết cơ chế inject xem `docs/simulator_injection.md`, format output xem `docs/data/conversation_output_format.md`.

## 1. Setup môi trường (đã làm ngày 2026-10-19)

| Bước | Lệnh | Kết quả |
|---|---|---|
| Tạo venv | `python3 -m venv .venv` | Python 3.14.7 |
| Cài package (editable) | `.venv/bin/pip install -e . pytest` | có `sim-preflight`, `sim-sample`, `sim-batch` trong `.venv/bin/` |
| Chạy test | `.venv/bin/python -m pytest -q` | toàn bộ pass |
| Dry-run prompt (không gọi API) | `.venv/bin/sim-sample --session S001 --dry-run` | prompt C/A build đúng, C không thấy giá/tồn kho |
| Check data + env | `.venv/bin/sim-preflight` | data OK (120 session / 50 journey), chỉ còn thiếu key |

Lưu ý: khi thêm entry point mới vào `pyproject.toml` thì phải chạy lại `pip install -e .`.

`.env` đã có đủ biến, chỉ còn trống key:

- `OPENAI_API_KEY`: provider của C (model `OPENAI_MODEL=gpt-6-luna`)
- `DEEPSEEK_API_KEY`: provider của A (model `DEEPSEEK_MODEL=deepseek-v4-flash`)
- Nếu chỉ có 1 key, đặt cả `SIM_CUSTOMER_PROVIDER_SEQUENCE` và `SIM_AGENT_PROVIDER_SEQUENCE` về provider đó.

`.env` và `outputs/` đều nằm trong `.gitignore`. Không dán key vào chat hay commit. Nếu key lỡ lộ, hãy rotate.

## 2. Điền key và kiểm tra

1. Mở `.env`, điền `OPENAI_API_KEY=` và `DEEPSEEK_API_KEY=`.
2. Chạy `.venv/bin/sim-preflight --ping`. Lệnh này gọi mỗi provider một request rất nhỏ.

Cách đọc lỗi của preflight:

| Báo lỗi | Cách sửa |
|---|---|
| `401` | key sai hoặc hết hạn |
| `402` | tài khoản hết credit |
| model không tồn tại | sửa `OPENAI_MODEL` / `DEEPSEEK_MODEL` |
| không nhận temperature | để trống `OPENAI_TEMPERATURE=` (model reasoning) |
| `429` | rate limit, chờ rồi chạy lại |

## 3. Pilot

```bash
bash scripts/run_pilot.sh            # mặc định J001 / S001
bash scripts/run_pilot.sh J002 S003  # journey/session khác
```

Script chạy 3 bước và dừng ngay ở bước đầu tiên bị lỗi:

1. `sim-preflight --ping`
2. `sim-sample --session S001`: 1 session đơn, không có memory, lưu vào `outputs/pilot/S001.json`
3. `sim-batch --journeys J001`: đủ journey (S001 → S002 có memory), lưu vào `outputs/runs/pilot-J001-<timestamp>/`

### Checklist review transcript pilot

- [ ] `outcome` khớp `planned_outcome`, và `outcome_source` hợp lý
- [ ] `n_turns` không quá ngắn (C bỏ đi sớm) và không chạm trần `max_customer_turns`
- [ ] `warnings` rỗng hoặc chỉ có cảnh báo nhỏ (ví dụ retry JSON)
- [ ] Giá, tồn kho, trạng thái đơn mà A nói đều lấy từ `tool_calls` của turn đó
- [ ] C không tự bịa giá, SKU, khuyến mãi; giọng khớp kênh (chat teencode, hotline nói thường)
- [ ] Session 2 tiếp nối được session 1 (A không hỏi lại thông tin đã có)
- [ ] `simulator_log.jsonl` có `patience_trace` hợp lý

## 4. Full run 120 session

```bash
.venv/bin/sim-batch --run-id full-v1                 # cả 50 journey
.venv/bin/sim-batch --run-id full-v1                 # chạy lại: bỏ qua journey đã có trong transcripts.jsonl
.venv/bin/sim-batch --run-id full-v1 --journeys J007 # chạy lại riêng journey lỗi
```

- Mỗi session là một cuộc hội thoại riêng (`run_session` riêng, `conversation` bắt đầu rỗng, kênh và `call_date` riêng). Session sau chỉ nhận bản ghi nhớ của session trước qua `previous_sessions`. Trạng thái tool (ví dụ đơn đã tạo) được giữ trong cùng journey.
- Output được ghi khi xong cả journey (mỗi session vẫn là một dòng riêng trong `transcripts.jsonl`). Journey nào lỗi thì vào `errors.jsonl` và không ghi transcript dở dang.
- Retry: cả hai adapter dùng SDK `openai`, mặc định tự retry 2 lần khi gặp 429/5xx. Nếu nhiều journey lỗi vì rate limit, chạy lại cùng `--run-id`.
- Muốn thử nhỏ trước thì dùng `--limit 5`.
