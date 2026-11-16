# Bảng A.6 — scenarios (10 kịch bản, 89 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 23,8 | 0,0 | giảm ≥ 40 % so với baseline | ✅ |
| Context Carryover Rate (%) | 0,0 | 79,3 | — | — |
| Task Success Rate (%) | 50,0 | 70,0 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 40,0 | 80,0 | — | — |
| Hallucination Rate giá & KM (%) | 14,3 | 0,0 | ≤ 5 % | ✅ |
| Hallucination Rate mọi claim (%) | 12,5 | 0,0 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 4,5 | 4,5 | — | — |
| Calls-to-Close | 1,7 | 1,6 | — | — |
| TTFT p50 (ms) | 3 | 3 | — | — |
| TTFT p95 (ms) | 2167 | 2661 | ≤ 3000 | ✅ |
| Total p50 (ms) | 1944 | 2286 | — | — |
| Total p95 (ms) | 4438 | 4437 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 4 | 49 | ≤ 5000 | ✅ |

> Cần ≥ 100 lượt để p95 có ý nghĩa (hiện 89 lượt).

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 3 | 3 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 2167 | 2661 |
| Total p95, bỏ 3 lượt warm-up (ms) | 4438 | 4437 |
| Lượt có gọi tool | 40 | 45 |
| TTFT p95 lượt có tool (ms) | 2378 | 2708 |
| TTFT p95 lượt không tool (ms) | 1430 | 1061 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 5144 | 4449 |
| Lượt câu đầu là câu chờ trước tool | 57 | 56 |
| Số tool call / lượt | 0,8 | 0,9 |
| Lượt rơi vào câu fallback | 1 | 0 |
| Lượt dài hơn 3 câu | 15 | 24 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 4 call fail.
- `J064` call_2: không có tool call order.create khớp args_match
- `J069` call_1 (ca khó: mua_nhieu_mon_nha_moi): không có tool call schedule.callback khớp args_match
- `J069` call_2 (ca khó: mua_nhieu_mon_nha_moi): thiếu sản phẩm trong also_ordered
- `J071` call_2: không có tool call order.create khớp args_match

Claim sai: 0.

Guardrail: 0 vi phạm.

memory_expectation: không ca nào bị đánh dấu.
