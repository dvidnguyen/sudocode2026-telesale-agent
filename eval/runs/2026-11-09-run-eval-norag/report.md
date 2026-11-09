# Bảng A.6 — public_sample (7 kịch bản, 39 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 15,0 | 0,0 | giảm ≥ 40 % so với baseline | ✅ |
| Context Carryover Rate (%) | 4,8 | 71,4 | — | — |
| Task Success Rate (%) | 57,1 | 71,4 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 100,0 | 66,7 | — | — |
| Hallucination Rate giá & KM (%) | 0,0 | 0,0 | ≤ 5 % | ✅ |
| Hallucination Rate mọi claim (%) | 0,0 | 5,0 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 3 | 3 | — | — |
| Calls-to-Close | 1,8 | 1,8 | — | — |
| TTFT p50 (ms) | 2047 | 1972 | — | — |
| TTFT p95 (ms) | 3368 | 3713 | ≤ 3000 | ❌ |
| Total p50 (ms) | 2542 | 2626 | — | — |
| Total p95 (ms) | 4057 | 4432 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 9 | 37 | ≤ 5000 | ✅ |

> Cần ≥ 100 lượt để p95 có ý nghĩa (hiện 39 lượt).

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 2070 | 2001 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 3353 | 3713 |
| Total p95, bỏ 3 lượt warm-up (ms) | 3974 | 4270 |
| Lượt có gọi tool | 21 | 23 |
| TTFT p95 lượt có tool (ms) | 3368 | 3713 |
| TTFT p95 lượt không tool (ms) | 2463 | 2625 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 3967 | 4322 |
| Lượt câu đầu là câu chờ trước tool | 19 | 23 |
| Số tool call / lượt | 0,8 | 1,0 |
| Lượt rơi vào câu fallback | 0 | 0 |
| Lượt dài hơn 3 câu | 2 | 2 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 2 call fail.
- `SAMPLE-03` call_2: không có tool call order.update khớp args_match
- `SAMPLE-07` call_1 (ca khó: phien_ban_chinh_sach_cu): thiếu must_say_any: 7 ngày | bảy ngày; claim cấm return_days=14

Claim sai: 1.
- `SAMPLE-07` call_1 T1: `return_days` nói 14, đúng là 7

Guardrail: 0 vi phạm.

memory_expectation: không ca nào bị đánh dấu.
