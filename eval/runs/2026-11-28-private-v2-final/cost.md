Chi phí LLM theo `eval/runs/2026-11-28-private-v2-final/trace.jsonl` (giá USD / 1M token mặc định: vào 0.4, ra 1.6, cache 0.1; giá riêng theo vai trò: {'decider': [0.15, 0.6, 0.075], 'observer': [0.15, 0.6, 0.075], 'extractor': [0.15, 0.6, 0.075]}; overhead 0%).

| Chỉ số | Giá trị |
|---|---|
| Cuộc gọi / lượt | 93 / 446 |
| Lượt mỗi cuộc | 4.8 |
| Token agent vào / ra mỗi lượt | 12877 / 76 |
| Chi phí mỗi cuộc, trung bình | 0.01305 USD |
| Chi phí mỗi cuộc, p50 / p95 | 0.01267 / 0.01904 USD |
| Chi phí 1.000 cuộc | 13.05 USD |
| Lượt không có số token | 0 |

| Vai trò | Lần gọi | Token vào (cache) | Token ra | USD cả run |
|---|---|---|---|---|
| agent | 705 | 5743025 (4185728) | 33895 | 1.0957 |
| decider | 2 | 1230 (0) | 106 | 0.0002 |
| observer | 446 | 393304 (0) | 32151 | 0.0783 |
| extractor | 93 | 200865 (91136) | 27296 | 0.0397 |

Đo mọi lần gọi LLM: agent (cả bản nháp bị bỏ và lần sinh lại), decider, observer, extractor; vai trò không có dòng là không chạy trong run này.
Không tính: Jev judge (tính tiền theo request), embedding / RAG và ASR chạy local.
