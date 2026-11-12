Chi phí LLM của agent theo `eval/runs/2026-11-12-test-v1-round0/baseline_no_memory.jsonl` (giá USD / 1M token: vào 0.4, ra 1.6; overhead 0%).

| Chỉ số | Giá trị |
|---|---|
| Cuộc gọi / lượt | 74 / 455 |
| Lượt mỗi cuộc | 6.1 |
| Token vào / ra mỗi lượt | 6935 / 86 |
| Chi phí mỗi cuộc, trung bình | 0.0179 USD |
| Chi phí mỗi cuộc, p50 / p95 | 0.01708 / 0.03141 USD |
| Chi phí 1.000 cuộc | 17.9 USD |
| Lượt không có số token | 1 |

Chỉ tính model agent. Bước trích xuất theo lượt và tổng hợp cuối cuộc không có trong trace nên chưa tính; không trừ giảm giá cache.
