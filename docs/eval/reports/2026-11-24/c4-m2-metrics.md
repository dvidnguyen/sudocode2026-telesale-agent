# C.4 M2 — các số đo còn thiếu (2026-11-24)

Đề C.4 M2 thêm: Calls-to-Close, Tool-Call Accuracy, Recall@k RAG, p50/p95, chi phí; simulator có mức kiên nhẫn giảm
dần; LLM-judge có rubric, đồng thuận với người ≥ 20 mẫu. p50/p95 và chi phí đã có từ M1 (`score.py`, `cost.py`).

| Số đo | Trạng thái | Số | Nguồn |
|---|---|---|---|
| Calls-to-Close | Có từ trước (`reference_eval.py`, `score.py` in ra) | 1,9 cuộc / đơn (public `1b4`, 22/11) | `eval/runs/2026-11-22-public-1b4/report.md` |
| Tool-Call Accuracy | **Mới**: `eval/runners/tool_accuracy.py`, `score.py` ghi `team_metrics`, dashboard hiện số | Hệ thống 91,0% (222/244), baseline 85,2% | chấm lại trace public `1b4` |
| Recall@k RAG | Chạy lại trên code hiện tại | @3 86,4% (51/59), @5 88,1% (52/59) | `eval/reports/rag_answers_2026-11-24/` |
| Kiên nhẫn giảm dần | Có từ 15/11; nay thấy chạy thật ở baseline | 6/11 cuộc bị trừ kiên nhẫn khi agent không có bộ nhớ | `eval/runs/2026-11-24-m2-baseline-patience/` |
| Judge ↔ người | **Mới**: `eval/runners/judge_agreement.py`, phiếu 30 cặp | Chờ người chấm phiếu + chạy lại judge (DeepSeek hết tiền) | `eval/labels/judge_sample.json` |

## Tool-Call Accuracy

Đề chỉ ghi tên, không định nghĩa; đội dựng từ field BTC có sẵn trong kịch bản. Mỗi call có `success_if`:

- có `tool_called`: gọi đúng tool với args khớp (`args_match` của BTC, mã đơn của cuộc trước được chấp nhận);
- `tool_called` rỗng: không gọi tool ghi (tạo / sửa đơn, hẹn gọi lại, chuyển máy, xóa dữ liệu);
- `must_not_call_tools`: không gọi tool nào trong đó.

Call đúng khi mọi điều kiện đều đạt. Tool đọc (tìm, báo giá, tồn kho, trạng thái đơn) không tính: gọi thừa là chuyện
độ trễ.

```bash
.venv/bin/python -m eval.runners.tool_accuracy --scenarios eval/testsets/public --trace eval/runs/2026-11-22-public-1b4/full.jsonl
```

| | Baseline | Hệ thống |
|---|---|---|
| Tool-Call Accuracy | 85,2% | 91,0% |
| Gọi đúng tool + đúng args | 86,6% | 95,2% |
| Gọi đúng tên tool | 95,7% | 98,6% |
| Gọi tool ghi thừa khi không cần | 17,1% (6/35) | 31,4% (11/35) |
| Gọi tool cấm | 3,8% | 3,1% |

Gọi tool ghi thừa cao hơn ở hệ thống: phần lớn là `schedule.callback` khi khách chỉ nói "để chị xem thêm / khi nào cần
chị gọi lại" (J009, J038), agent vẫn tự hẹn giờ. Đây là lỗi thật. Một phần nhỏ do nhãn: J015 khách nhờ "mai chiều gọi
lại" nhưng không nói giờ, nhãn BTC để `tool_called` rỗng.

## Recall@k

```bash
.venv/bin/python eval/runners/run_rag_qa.py eval/reports/rag_answers_2026-11-24
```

60 câu `rag/qa_labeled.json`, agent `openai/gpt-4.1-mini`, RAG `sparse_colbert` qua MCP. Recall@3 86,4%, Recall@5 88,1%,
multi-hop đủ chunk @5 66,7% (8/12). `by_type_recall@5` (gói BTC v2): single / version_conflict / numeric / unanswerable
100%, multi_hop 75%, **restricted 20%**: chunk nội bộ (`NB-*`) bị chặn trước khi tới agent theo thiết kế, nên không nằm
trong danh sách lấy ra. BTC tính truy xuất đúng chunk nội bộ là việc cần làm để biết phải từ chối; muốn tăng số này thì
phải ghi chunk nội bộ đã chặn vào `retrieved_chunk_ids` (chưa làm). Abstain: unanswerable 62,5%, restricted 80%,
từ chối nhầm 2,1%. Bằng với lượt 15/11 (@5 88,1–89,8%).

## Kiên nhẫn giảm dần

`simulator/m2/customer.py` cài 8 quy tắc của `customer_simulator_spec.md` (R1 hỏi lại slot đã có: kiên nhẫn −1; R2 về 0
thì khách cúp máy; R3 báo giá khác giá đã biết: −1). Các lượt `full` trước (15–16/11) không lần nào bị trừ vì agent có
bộ nhớ không hỏi lại. Lượt baseline để thấy cơ chế chạy:

```bash
PYTHONPATH=. .venv/bin/python -m eval.runners.run_m2 --scenarios eval/testsets/private_v2 \
  --only J001,J044,J052,J051,J055 --seeds 0 --config baseline_no_memory --parallel 3 \
  --out eval/runs/2026-11-24-m2-baseline-patience
```

6/11 cuộc bị trừ kiên nhẫn (J051 cuộc 1: 4 → 2; J055 cuộc 2: 3 → 2; J001, J044, J052 cuộc 2…), TSR 80% (4/5). Lượt
chính thức theo spec là 3 seed cho cả hai cấu hình.

## Judge ↔ người

Rubric BTC `eval/llm_judge_rubric.json` (12 tiêu chí PASS / FAIL). Judge chạy model khác họ agent (DeepSeek; agent là
OpenAI), có tài liệu shop như agent để không coi số trong tài liệu là bịa.

```bash
.venv/bin/python -m eval.runners.judge_agreement judge --scenarios eval/testsets/public \
  --trace eval/runs/2026-11-22-public-1b4/full.jsonl --out eval/runs/2026-11-22-public-1b4/judge.jsonl --only <15 kịch bản>
.venv/bin/python -m eval.runners.judge_agreement score eval/labels/judge_sample.json eval/runs/2026-11-22-public-1b4/judge.jsonl
```

- Phiếu `eval/labels/judge_sample.json`: 30 cặp (cuộc, tiêu chí) rút từ 21 cuộc, không có verdict của judge để người
  chấm khỏi bị dẫn. Người chấm điền `human` = PASS / FAIL.
- Lượt judge đầu (`judge-no-docs.jsonl`) **không có tài liệu shop**: J02 FAIL 13/21 vì coi bảo hành / tính năng lấy từ
  RAG là bịa. Đã sửa runner; cần chạy lại 15 kịch bản trên (cùng các cặp, phiếu vẫn dùng được) khi nạp lại tiền DeepSeek
  (lỗi 402 Insufficient Balance).
- Hai loại FAIL có vẻ là lỗi thật của agent (để người chấm xác nhận): J07 đọc lại đơn thiếu thời gian giao (PB-09);
  J06 câu chờ "để em tra ngay cho **mình** ạ" xưng "mình" thay vì anh / chị.

## Lưu ý so sánh

Lượt này đã đổi bộ đo (`core/agent/observe.py`: nhận giá đọc bằng chữ, mô tả `decision_maker`), nên `_observer_version`
khác các lượt trước 24/11. Theo `docs/eval/protocol.md` §3, HR / CCR trước và sau ngày này không phải cùng một thước.
