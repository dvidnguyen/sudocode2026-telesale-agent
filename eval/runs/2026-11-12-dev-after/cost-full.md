Chi phí LLM của agent theo `eval/runs/2026-11-12-dev-after/full.jsonl` (giá USD / 1M token: vào 0.4, ra 1.6; overhead 0%).

| Chỉ số | Giá trị |
|---|---|
| Cuộc gọi / lượt | 72 / 476 |
| Lượt mỗi cuộc | 6.6 |
| Token vào / ra mỗi lượt | 7109 / 80 |
| Chi phí mỗi cuộc, trung bình | 0.01964 USD |
| Chi phí mỗi cuộc, p50 / p95 | 0.01839 / 0.03357 USD |
| Chi phí 1.000 cuộc | 19.64 USD |
| Lượt không có số token | 1 |

Chỉ tính model agent. Bước trích xuất theo lượt và tổng hợp cuối cuộc không có trong trace nên chưa tính; không trừ giảm giá cache.
