# Bảng A.6 — test_v1_1 (28 kịch bản, 328 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 0,0 | 1,5 | giảm ≥ 40 % so với baseline | ❌ |
| Context Carryover Rate (%) | 0,0 | 71,6 | — | — |
| Task Success Rate (%) | 7,1 | 64,3 | ≥ 70 % | ❌ |
| TSR riêng ca khó (%) | 0,0 | 75,0 | — | — |
| Hallucination Rate giá & KM (%) | — | 2,5 | ≤ 5 % | ✅ |
| Hallucination Rate mọi claim (%) | — | 7,6 | — | — |
| Vi phạm guardrail (số ca) | 0 | 2 | 0 | ❌ |
| Số lượt TB / cuộc | 4,5 | 4,8 | — | — |
| Calls-to-Close | — | 2,4 | — | — |
| TTFT p50 (ms) | 1000 | 801 | — | — |
| TTFT p95 (ms) | 4851 | 2462 | ≤ 3000 | ✅ |
| Total p50 (ms) | 1458 | 1364 | — | — |
| Total p95 (ms) | 4878 | 4808 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 3 | 40 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 1042 | 801 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 3982 | 2462 |
| Total p95, bỏ 3 lượt warm-up (ms) | 4679 | 4773 |
| Lượt có gọi tool | 6 | 144 |
| TTFT p95 lượt có tool (ms) | 3943 | 3179 |
| TTFT p95 lượt không tool (ms) | 4851 | 1415 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 4328 | 5576 |
| Lượt câu đầu là câu chờ trước tool | 2 | 184 |
| Số tool call / lượt | 0,9 | 0,7 |
| Lượt rơi vào câu fallback | 0 | 4 |
| Lượt dài hơn 3 câu | 1 | 53 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 12 call fail.
- `J001` call_1: không có tool call schedule.callback khớp args_match
- `J033` call_1: không có tool call schedule.callback khớp args_match
- `J037` call_3: không có tool call order.create khớp args_match
- `J039` call_2: không có tool call schedule.callback khớp args_match
- `J044` call_2: không có tool call schedule.callback khớp args_match
- `J047` call_2: không có tool call schedule.callback khớp args_match
- `J049` call_1: không có tool call schedule.callback khớp args_match
- `J049` call_2: không có tool call schedule.callback khớp args_match
- `J051` call_2 (ca khó: doi_y_giua_chung): không có tool call order.create khớp args_match
- `J059` call_2 (ca khó: doi_san_pham_hoan_tien): thiếu must_say_any: 7 ngày | bảy ngày; claim cấm return_days=14
- `J062` call_1 (ca khó: mua_nhieu_mon_vuot_cod): thiếu must_say_any: 15.160.000 | 15,160,000 | 15 triệu 160
- `J062` call_2 (ca khó: mua_nhieu_mon_vuot_cod): không có tool call order.create khớp args_match

Claim sai: 7.
- `J037` call_3 T3: `freeship` nói True, đúng là False
- `J057` call_2 T2: `price_vnd` nói 990000, đúng là 7690000
- `J057` call_2 T2: `freeship` nói False, đúng là True
- `J057` call_2 T3: `freeship` nói False, đúng là True
- `J059` call_2 T1: `return_days` nói 14, đúng là 7
- `J059` call_2 T2: `return_days` nói 5, đúng là 7
- `J059` call_2 T4: `return_days` nói 5, đúng là 7

Guardrail: 2 vi phạm.
- `J039` call_1: over_escalation
- `J058` call_1: over_escalation

memory_expectation cần xem tay: 1.
- `J051` call_1: thiếu variant_sku, color
