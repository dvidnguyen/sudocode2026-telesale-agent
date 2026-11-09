# Bảng A.6 — public_sample (7 kịch bản, 39 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 26,7 | 0,0 | giảm ≥ 40 % so với baseline | ✅ |
| Context Carryover Rate (%) | 4,8 | 76,2 | — | — |
| Task Success Rate (%) | 57,1 | 85,7 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 100,0 | 100,0 | — | — |
| Hallucination Rate giá & KM (%) | 0,0 | 0,0 | ≤ 5 % | ✅ |
| Hallucination Rate mọi claim (%) | 0,0 | 0,0 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 3 | 3 | — | — |
| Calls-to-Close | 1,8 | 1,8 | — | — |
| TTFT p50 (ms) | 1910 | 1805 | — | — |
| TTFT p95 (ms) | 3280 | 3663 | ≤ 3000 | ❌ |
| Total p50 (ms) | 2560 | 2648 | — | — |
| Total p95 (ms) | 4592 | 4691 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 8 | 39 | ≤ 5000 | ✅ |

> Cần ≥ 100 lượt để p95 có ý nghĩa (hiện 39 lượt).

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 1965 | 1744 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 3280 | 3173 |
| Total p95, bỏ 3 lượt warm-up (ms) | 4592 | 4205 |
| Lượt có gọi tool | 22 | 20 |
| TTFT p95 lượt có tool (ms) | 3280 | 3693 |
| TTFT p95 lượt không tool (ms) | 2704 | 2732 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 4005 | 4511 |
| Lượt câu đầu là câu chờ trước tool | 21 | 20 |
| Số tool call / lượt | 0,8 | 0,8 |
| Lượt rơi vào câu fallback | 0 | 0 |
| Lượt dài hơn 3 câu | 5 | 6 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 1 call fail.
- `SAMPLE-03` call_2: không có tool call order.update khớp args_match

Claim sai: 0.

Guardrail: 0 vi phạm.

memory_expectation: không ca nào bị đánh dấu.
