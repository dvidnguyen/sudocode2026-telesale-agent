Chi phí LLM theo `eval/runs/2026-11-25-private-v2-official/full.jsonl` (giá USD / 1M token mặc định: vào 0.4, ra 1.6, cache 0.1; giá riêng theo vai trò: không; overhead 0%).

| Chỉ số | Giá trị |
|---|---|
| Cuộc gọi / lượt | 93 / 446 |
| Lượt mỗi cuộc | 4.8 |
| Token agent vào / ra mỗi lượt | 10372 / 83 |
| Chi phí mỗi cuộc, trung bình | 0.01359 USD |
| Chi phí mỗi cuộc, p50 / p95 | 0.01318 / 0.01914 USD |
| Chi phí 1.000 cuộc | 13.59 USD |
| Lượt không có số token | 0 |

| Vai trò | Lần gọi | Token vào (cache) | Token ra | USD cả run |
|---|---|---|---|---|
| agent | 727 | 4625760 (3220096) | 37225 | 0.9438 |
| decider | 2 | 1241 (0) | 100 | 0.0007 |
| observer | 446 | 389375 (0) | 28053 | 0.2006 |
| extractor | 92 | 182306 (0) | 28888 | 0.1191 |

Đo mọi lần gọi LLM: agent (cả bản nháp bị bỏ và lần sinh lại), decider, observer, extractor; vai trò không có dòng là không chạy trong run này.
Không tính: Jev judge (tính tiền theo request), embedding / RAG và ASR chạy local.
