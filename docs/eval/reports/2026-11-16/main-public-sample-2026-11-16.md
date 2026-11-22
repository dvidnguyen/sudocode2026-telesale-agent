# Main sau PR #36 / #37: 7 kịch bản mẫu BTC (2026-11-16)

Mục đích: kiểm rằng `main` chạy được đúng theo README trên một clone mới. Đây không phải lượt đo để so sánh: chỉ chạy một lần và có `--parallel 4`, nên số latency không dùng được.

## Môi trường

- Worktree sạch của `main` (`efb360e`, nội dung giống merge `bc49525`), venv mới Python 3.12.14, cài theo README mục "Cài đặt và chạy" (`install.sh`, thư viện RAG, `pnpm install`).
- `.env`: `HARNESS_PROVIDER=openai` (`openai/gpt-5.4-mini`), RAG `sparse_colbert`, Jev `HARNESS_JUDGE=shadow` + `HARNESS_JUDGE_APPROVE=on`.
- Postgres 17 + Qdrant 1.15.4 qua `compose.yaml`, index 99 chunk.

## Lệnh

```bash
python run_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --config full --out runs/full.jsonl --parallel 4
python run_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample --config baseline_no_memory --out runs/baseline.jsonl --parallel 4
python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios BTC-Data-Vong1-TEAMS/test_set/public_sample \
    --trace runs/full.jsonl --baseline runs/baseline.jsonl --out runs/report.json
```

Lần chạy đầu fail ngay ở lệnh 1 (`FileNotFoundError: runs/full.jsonl.log`): clone mới chưa có thư mục `runs/`. Lỗi đã sửa trong PR #37 (`file_logger` tạo thư mục trước khi ghi). Kết quả dưới đây là của lần chạy lại.

## Kết quả (bảng A.6 do `reference_eval.py` in ra)

Mỗi cấu hình 52 lượt.

| Chỉ số | Baseline | Hệ thống |
|---|---|---|
| Repeat-Question Rate (%) | 0,0 | 33,3 |
| Context Carryover Rate (%) | 4,8 | 76,2 |
| Task Success Rate (%) | 71,4 | 71,4 |
| Hallucination Rate giá & KM (%) | 0,0 | 0,0 |
| Số lượt TB / cuộc | 4 | 4 |
| TSR riêng ca khó (%) | | 100,0 |
| Vi phạm guardrail (số ca) | 0 | 0 |
| TTFT p50 / p95 (ms) | | 18 / 2.434 (`--parallel 4`, không dùng được) |
| Call Brief p50 / p95 (ms) | | 22 / 71 |

- RQR 33,3 % là 1/3 câu hỏi bị lặp: SAMPLE-04, `call_2`, lượt 1, agent hỏi lại slot `product_advised` ("Chị đang cần em xem lại mẫu giày nào…") dù cuộc trước đã tư vấn. Đây là việc của C2, chưa xử lý.
- File trace và `report.json` của lần này không được giữ lại, vì worktree tạm đã xoá. Muốn tái lập thì chạy lại đúng ba lệnh trên.
