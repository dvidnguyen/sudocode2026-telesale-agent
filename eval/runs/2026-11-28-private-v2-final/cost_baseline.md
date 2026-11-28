Chi phí LLM theo `eval/runs/2026-11-28-private-v2-final/trace_baseline.jsonl` (giá USD / 1M token mặc định: vào 0.4, ra 1.6, cache 0.1; giá riêng theo vai trò: {'decider': [0.15, 0.6, 0.075], 'observer': [0.15, 0.6, 0.075], 'extractor': [0.15, 0.6, 0.075]}; overhead 0%).

| Chỉ số | Giá trị |
|---|---|
| Cuộc gọi / lượt | 93 / 446 |
| Lượt mỗi cuộc | 4.8 |
| Token agent vào / ra mỗi lượt | 12967 / 73 |
| Chi phí mỗi cuộc, trung bình | 0.01289 USD |
| Chi phí mỗi cuộc, p50 / p95 | 0.0127 / 0.01969 USD |
| Chi phí 1.000 cuộc | 12.89 USD |
| Lượt không có số token | 0 |

| Vai trò | Lần gọi | Token vào (cache) | Token ra | USD cả run |
|---|---|---|---|---|
| agent | 714 | 5783417 (4136832) | 32398 | 1.1242 |
| decider | 2 | 1230 (0) | 106 | 0.0002 |
| observer | 446 | 384440 (0) | 27152 | 0.074 |

Đo mọi lần gọi LLM: agent (cả bản nháp bị bỏ và lần sinh lại), decider, observer, extractor; vai trò không có dòng là không chạy trong run này.
Không tính: Jev judge (tính tiền theo request), embedding / RAG và ASR chạy local.
