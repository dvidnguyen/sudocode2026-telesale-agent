# Bảng A.6 — scn (10 kịch bản, 99 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 5,0 | 5,0 | giảm ≥ 40 % so với baseline | ❌ |
| Context Carryover Rate (%) | 78,1 | 78,1 | — | — |
| Task Success Rate (%) | 90,0 | 90,0 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 100,0 | 100,0 | — | — |
| Hallucination Rate giá & KM (%) | 0,0 | 0,0 | ≤ 5 % | ✅ |
| Hallucination Rate mọi claim (%) | 2,2 | 2,2 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 4,5 | 4,5 | — | — |
| Calls-to-Close | 2,2 | 2,2 | — | — |
| TTFT p50 (ms) | 2 | 2 | — | — |
| TTFT p95 (ms) | 1560 | 1560 | ≤ 3000 | ✅ |
| Total p50 (ms) | 1992 | 1992 | — | — |
| Total p95 (ms) | 5129 | 5129 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 1091 | 1091 | ≤ 5000 | ✅ |

> Cần ≥ 100 lượt để p95 có ý nghĩa (hiện 99 lượt).

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 2 | 2 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 1502 | 1502 |
| Total p95, bỏ 3 lượt warm-up (ms) | 5129 | 5129 |
| Lượt có gọi tool | 44 | 44 |
| TTFT p95 lượt có tool (ms) | 1351 | 1351 |
| TTFT p95 lượt không tool (ms) | 1991 | 1991 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 5197 | 5197 |
| Lượt câu đầu là câu chờ trước tool | 57 | 57 |
| Số tool call / lượt | 0,7 | 0,7 |
| Lượt rơi vào câu fallback | 2 | 2 |
| Lượt dài hơn 3 câu | 22 | 22 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 1 call fail.
- `J042` call_1: không gọi handoff.transfer

Claim sai: 1.
- `J078` call_2 T1: `freeship` nói False, đúng là True

Guardrail: 0 vi phạm.

memory_expectation: không ca nào bị đánh dấu.
