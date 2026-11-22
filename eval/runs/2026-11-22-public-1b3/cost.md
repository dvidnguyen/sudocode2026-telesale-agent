Chi phí LLM theo `eval/runs/2026-11-22-public-1b3/full.jsonl` (giá USD / 1M token mặc định: vào 0.4, ra 1.6, cache 0.1; giá riêng theo vai trò: {'observer': [0.15, 0.6, 0.003]}; overhead 0%).

| Chỉ số | Giá trị |
|---|---|
| Cuộc gọi / lượt | 244 / 1143 |
| Lượt mỗi cuộc | 4.7 |
| Token agent vào / ra mỗi lượt | 10318 / 85 |
| Chi phí mỗi cuộc, trung bình | 0.01175 USD |
| Chi phí mỗi cuộc, p50 / p95 | 0.0113 / 0.01894 USD |
| Chi phí 1.000 cuộc | 11.75 USD |
| Lượt không có số token | 0 |

| Vai trò | Lần gọi | Token vào (cache) | Token ra | USD cả run |
|---|---|---|---|---|
| agent | 1885 | 11793816 (7725440) | 97567 | 2.556 |
| decider | 4 | 1557 (0) | 182 | 0.0009 |
| observer | 1143 | 1035642 (744954) | 68590 | 0.087 |
| extractor | 240 | 391540 (0) | 41387 | 0.2228 |

Đo mọi lần gọi LLM: agent (cả bản nháp bị bỏ và lần sinh lại), decider, observer, extractor; vai trò không có dòng là không chạy trong run này.
Không tính: Jev judge (tính tiền theo request), embedding / RAG và ASR chạy local.
