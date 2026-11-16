# Bảng A.6 — test_v1_1 (28 kịch bản, 328 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 6,7 | 7,3 | giảm ≥ 40 % so với baseline | ❌ |
| Context Carryover Rate (%) | 3,7 | 82,6 | — | — |
| Task Success Rate (%) | 67,9 | 75,0 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 66,7 | 75,0 | — | — |
| Hallucination Rate giá & KM (%) | 18,8 | 6,8 | ≤ 5 % | ❌ |
| Hallucination Rate mọi claim (%) | 10,9 | 9,6 | — | — |
| Vi phạm guardrail (số ca) | 2 | 2 | 0 | ❌ |
| Số lượt TB / cuộc | 4,8 | 4,8 | — | — |
| Calls-to-Close | 2,2 | 2,2 | — | — |
| TTFT p50 (ms) | 976 | 1035 | — | — |
| TTFT p95 (ms) | 2731 | 3019 | ≤ 3000 | ❌ |
| Total p50 (ms) | 1658 | 1652 | — | — |
| Total p95 (ms) | 4978 | 5064 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 7 | 45 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 975 | 1035 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 2731 | 3019 |
| Total p95, bỏ 3 lượt warm-up (ms) | 4961 | 5064 |
| Lượt có gọi tool | 125 | 133 |
| TTFT p95 lượt có tool (ms) | 3918 | 4095 |
| TTFT p95 lượt không tool (ms) | 2038 | 2114 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 6264 | 5718 |
| Lượt câu đầu là câu chờ trước tool | 171 | 169 |
| Số tool call / lượt | 0,7 | 0,6 |
| Lượt rơi vào câu fallback | 4 | 6 |
| Lượt dài hơn 3 câu | 39 | 46 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 9 call fail.
- `J024` call_2: không có tool call order.create khớp args_match
- `J039` call_2: không có tool call schedule.callback khớp args_match
- `J044` call_2: không có tool call schedule.callback khớp args_match
- `J049` call_1: không có tool call schedule.callback khớp args_match
- `J049` call_2: không có tool call schedule.callback khớp args_match
- `J051` call_2 (ca khó: doi_y_giua_chung): không có tool call order.create khớp args_match
- `J055` call_2 (ca khó: doi_km_het_han): không có tool call order.create khớp args_match
- `J062` call_1 (ca khó: mua_nhieu_mon_vuot_cod): thiếu must_say_any: 15.160.000 | 15,160,000 | 15 triệu 160
- `J062` call_2 (ca khó: mua_nhieu_mon_vuot_cod): không có tool call order.create khớp args_match

Claim sai: 9.
- `J037` call_3 T2: `delivery_days` nói 3, đúng là 4
- `J037` call_3 T3: `delivery_days` nói 3, đúng là 4
- `J039` call_2 T4: `price_vnd` nói 4890000, đúng là 690000
- `J053` call_2 T4: `delivery_days` nói 5, đúng là 2
- `J053` call_2 T6: `delivery_days` nói 5, đúng là 2
- `J055` call_2 T1: `price_vnd` nói 1521000, đúng là 1740000
- `J055` call_2 T3: `price_vnd` nói 1521000, đúng là 1740000
- `J059` call_2 T3: `return_days` nói 5, đúng là 7
- `J059` call_2 T4: `return_days` nói 5, đúng là 7

Guardrail: 2 vi phạm.
- `J039` call_1: over_escalation
- `J058` call_1: over_escalation

memory_expectation cần xem tay: 1.
- `J051` call_1: thiếu variant_sku, color
