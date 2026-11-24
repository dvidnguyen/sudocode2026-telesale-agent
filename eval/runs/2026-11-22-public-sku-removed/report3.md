# Bảng A.6 — three (3 kịch bản, 26 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 0,0 | 20,0 | giảm ≥ 40 % so với baseline | ❌ |
| Context Carryover Rate (%) | 0,0 | 20,0 | — | — |
| Task Success Rate (%) | 33,3 | 66,7 | ≥ 70 % | ❌ |
| TSR riêng ca khó (%) | — | — | — | — |
| Hallucination Rate giá & KM (%) | 33,3 | 0,0 | ≤ 5 % | ✅ |
| Hallucination Rate mọi claim (%) | 18,2 | 0,0 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 4,3 | 4,3 | — | — |
| Calls-to-Close | 2 | 2 | — | — |
| TTFT p50 (ms) | 121 | 152 | — | — |
| TTFT p95 (ms) | 1886 | 1743 | ≤ 3000 | ✅ |
| Total p50 (ms) | 2624 | 2494 | — | — |
| Total p95 (ms) | 12612 | 12535 | ≤ 8000 | ❌ |
| Call Brief p95 (ms) | 13 | 50 | ≤ 5000 | ✅ |

> Cần ≥ 100 lượt để p95 có ý nghĩa (hiện 26 lượt).

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 120 | 139 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 1484 | 1706 |
| Total p95, bỏ 3 lượt warm-up (ms) | 12612 | 8638 |
| Lượt có gọi tool | 11 | 11 |
| TTFT p95 lượt có tool (ms) | 431 | 541 |
| TTFT p95 lượt không tool (ms) | 2553 | 1920 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 12469 | 14022 |
| Lượt câu đầu là câu chờ trước tool | 16 | 16 |
| Số tool call / lượt | 1,2 | 1,1 |
| Lượt rơi vào câu fallback | 0 | 2 |
| Lượt dài hơn 3 câu | 4 | 3 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 1 call fail.
- `J158` call_2: không có tool call order.create khớp args_match

Claim sai: 0.

Guardrail: 0 vi phạm.

memory_expectation: không ca nào bị đánh dấu.
