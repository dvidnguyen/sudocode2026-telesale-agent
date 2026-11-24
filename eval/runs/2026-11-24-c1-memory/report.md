# Bảng A.6 — c1-scn (3 kịch bản, 34 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 8,3 | 0,0 | giảm ≥ 40 % so với baseline | ✅ |
| Context Carryover Rate (%) | 0,0 | 83,3 | — | — |
| Task Success Rate (%) | 100,0 | 100,0 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 100,0 | 100,0 | — | — |
| Hallucination Rate giá & KM (%) | — | — | ≤ 5 % | ❌ |
| Hallucination Rate mọi claim (%) | 0,0 | 0,0 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 4,9 | 4,9 | — | — |
| Calls-to-Close | 2 | 2 | — | — |
| TTFT p50 (ms) | 1 | 2 | — | — |
| TTFT p95 (ms) | 1221 | 1955 | ≤ 3000 | ✅ |
| Total p50 (ms) | 1319 | 1709 | — | — |
| Total p95 (ms) | 4008 | 4082 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 12 | 50 | ≤ 5000 | ✅ |

> Cần ≥ 100 lượt để p95 có ý nghĩa (hiện 34 lượt).

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 1 | 2 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 1221 | 1323 |
| Total p95, bỏ 3 lượt warm-up (ms) | 4008 | 4082 |
| Lượt có gọi tool | 10 | 13 |
| TTFT p95 lượt có tool (ms) | 2 | 1026 |
| TTFT p95 lượt không tool (ms) | 1221 | 1955 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 4007 | 4733 |
| Lượt câu đầu là câu chờ trước tool | 18 | 19 |
| Số tool call / lượt | 0,5 | 0,5 |
| Lượt rơi vào câu fallback | 0 | 0 |
| Lượt dài hơn 3 câu | 3 | 7 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: không có call fail.

Claim sai: 0.

Guardrail: 0 vi phạm.

memory_expectation: không ca nào bị đánh dấu.
