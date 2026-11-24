Chi phí LLM theo `eval/runs/2026-11-22-public-1b4/full.jsonl` (giá USD / 1M token mặc định: vào 0.4, ra 1.6, cache 0.1; giá riêng theo vai trò: {'observer': [0.15, 0.6, 0.003]}; overhead 0%).

| Chỉ số | Giá trị |
|---|---|
| Cuộc gọi / lượt | 244 / 1143 |
| Lượt mỗi cuộc | 4.7 |
| Token agent vào / ra mỗi lượt | 10345 / 86 |
| Chi phí mỗi cuộc, trung bình | 0.01322 USD |
| Chi phí mỗi cuộc, p50 / p95 | 0.01302 / 0.02103 USD |
| Chi phí 1.000 cuộc | 13.22 USD |
| Lượt không có số token | 0 |

| Vai trò | Lần gọi | Token vào (cache) | Token ra | USD cả run |
|---|---|---|---|---|
| agent | 1885 | 11824566 (6576768) | 98415 | 2.9143 |
| decider | 4 | 1539 (0) | 183 | 0.0009 |
| observer | 1143 | 1036082 (749945) | 67938 | 0.0859 |
| extractor | 241 | 392548 (0) | 41562 | 0.2235 |

Đo mọi lần gọi LLM: agent (cả bản nháp bị bỏ và lần sinh lại), decider, observer, extractor; vai trò không có dòng là không chạy trong run này.
Không tính: Jev judge (tính tiền theo request), embedding / RAG và ASR chạy local.
