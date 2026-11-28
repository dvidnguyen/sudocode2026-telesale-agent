Chi phí LLM theo `eval/runs/2026-11-28-private-v2-jev-block/full-on.jsonl` (giá USD / 1M token mặc định: vào 0.4, ra 1.6, cache 0.1; giá riêng theo vai trò: {'decider': [0.15, 0.6, 0.075], 'observer': [0.15, 0.6, 0.075], 'extractor': [0.15, 0.6, 0.075]}; overhead 0%).

| Chỉ số | Giá trị |
|---|---|
| Cuộc gọi / lượt | 93 / 446 |
| Lượt mỗi cuộc | 4.8 |
| Token agent vào / ra mỗi lượt | 12923 / 79 |
| Chi phí mỗi cuộc, trung bình | 0.01325 USD |
| Chi phí mỗi cuộc, p50 / p95 | 0.01322 / 0.02019 USD |
| Chi phí 1.000 cuộc | 13.25 USD |
| Lượt không có số token | 0 |

| Vai trò | Lần gọi | Token vào (cache) | Token ra | USD cả run |
|---|---|---|---|---|
| agent | 712 | 5763772 (4158464) | 35104 | 1.1141 |
| decider | 2 | 1225 (0) | 106 | 0.0002 |
| observer | 446 | 393326 (0) | 34192 | 0.0795 |
| extractor | 93 | 197867 (94208) | 26915 | 0.0388 |

Đo mọi lần gọi LLM: agent (cả bản nháp bị bỏ và lần sinh lại), decider, observer, extractor; vai trò không có dòng là không chạy trong run này.
Không tính: Jev judge (tính tiền theo request), embedding / RAG và ASR chạy local.
