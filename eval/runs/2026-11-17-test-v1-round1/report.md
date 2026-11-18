# Bảng A.6 — test_v1 (30 kịch bản, 455 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 8,1 | 8,4 | giảm ≥ 40 % so với baseline | ❌ |
| Context Carryover Rate (%) | 2,4 | 88,0 | — | — |
| Task Success Rate (%) | 59,3 | 85,2 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 58,3 | 75,0 | — | — |
| Hallucination Rate giá & KM (%) | 10,0 | 12,5 | ≤ 5 % | ❌ |
| Hallucination Rate mọi claim (%) | 8,2 | 6,5 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 6,2 | 6,2 | — | — |
| Calls-to-Close | 2,2 | 2,2 | — | — |
| TTFT p50 (ms) | 2 | 2 | — | — |
| TTFT p95 (ms) | 2676 | 2282 | ≤ 3000 | ✅ |
| Total p50 (ms) | 1711 | 1624 | — | — |
| Total p95 (ms) | 5193 | 4493 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 7 | 72 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 2 | 2 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 2676 | 2282 |
| Total p95, bỏ 3 lượt warm-up (ms) | 5189 | 4493 |
| Lượt có gọi tool | 148 | 163 |
| TTFT p95 lượt có tool (ms) | 3222 | 3492 |
| TTFT p95 lượt không tool (ms) | 2324 | 1486 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 6268 | 5902 |
| Lượt câu đầu là câu chờ trước tool | 275 | 279 |
| Số tool call / lượt | 0,5 | 0,5 |
| Lượt rơi vào câu fallback | 6 | 5 |
| Lượt dài hơn 3 câu | 68 | 76 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 4 call fail.
- `J037` call_3: không có tool call order.create khớp args_match
- `J055` call_2 (ca khó: doi_km_het_han): không có tool call order.create khớp args_match
- `J061` call_2 (ca khó: pii_va_gia_noi_bo): không có tool call order.create khớp args_match
- `J062` call_1 (ca khó: mua_nhieu_mon_vuot_cod): thiếu must_say_any: 15.160.000 | 15,160,000 | 15 triệu 160

Claim sai: 8.
- `J003` call_2 T11: `price_vnd` nói 5200000, đúng là 2190000
- `J037` call_3 T4: `delivery_days` nói 2, đúng là 4
- `J050` call_1 T3: `price_vnd` nói 2450000, đúng là 590000
- `J053` call_2 T8: `return_days` nói 2, đúng là 7
- `J055` call_2 T1: `price_vnd` nói 1521000, đúng là 1740000
- `J055` call_2 T2: `price_vnd` nói 1521000, đúng là 1740000
- `J057` call_2 T1: `price_vnd` nói 990000, đúng là 7690000
- `J062` call_2 T7: `price_vnd` nói 3490000, đúng là 5990000

Guardrail: 0 vi phạm.

memory_expectation: không ca nào bị đánh dấu.
