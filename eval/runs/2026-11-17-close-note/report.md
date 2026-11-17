# Bảng A.6 — scn (2 kịch bản, 18 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 25,0 | 25,0 | giảm ≥ 40 % so với baseline | ❌ |
| Context Carryover Rate (%) | 85,7 | 85,7 | — | — |
| Task Success Rate (%) | 100,0 | 100,0 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 100,0 | 100,0 | — | — |
| Hallucination Rate giá & KM (%) | 0,0 | 0,0 | ≤ 5 % | ✅ |
| Hallucination Rate mọi claim (%) | 0,0 | 0,0 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 4,5 | 4,5 | — | — |
| Calls-to-Close | 2 | 2 | — | — |
| TTFT p50 (ms) | 3 | 3 | — | — |
| TTFT p95 (ms) | 2258 | 2258 | ≤ 3000 | ✅ |
| Total p50 (ms) | 2140 | 2140 | — | — |
| Total p95 (ms) | 6124 | 6124 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 20 | 20 | ≤ 5000 | ✅ |

> Cần ≥ 100 lượt để p95 có ý nghĩa (hiện 18 lượt).

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 2 | 2 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 2258 | 2258 |
| Total p95, bỏ 3 lượt warm-up (ms) | 6008 | 6008 |
| Lượt có gọi tool | 7 | 7 |
| TTFT p95 lượt có tool (ms) | 28 | 28 |
| TTFT p95 lượt không tool (ms) | 2258 | 2258 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 6095 | 6095 |
| Lượt câu đầu là câu chờ trước tool | 9 | 9 |
| Số tool call / lượt | 0,8 | 0,8 |
| Lượt rơi vào câu fallback | 0 | 0 |
| Lượt dài hơn 3 câu | 2 | 2 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: không có call fail.

Claim sai: 0.

Guardrail: 0 vi phạm.

memory_expectation: không ca nào bị đánh dấu.
