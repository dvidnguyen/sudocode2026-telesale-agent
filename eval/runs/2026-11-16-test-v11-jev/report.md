# Bảng A.6 — test_v1_1 (28 kịch bản, 328 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 6,9 | 0,0 | giảm ≥ 40 % so với baseline | ✅ |
| Context Carryover Rate (%) | 2,8 | 69,7 | — | — |
| Task Success Rate (%) | 42,9 | 57,1 | ≥ 70 % | ❌ |
| TSR riêng ca khó (%) | 50,0 | 58,3 | — | — |
| Hallucination Rate giá & KM (%) | 22,2 | 3,4 | ≤ 5 % | ✅ |
| Hallucination Rate mọi claim (%) | 14,8 | 9,0 | — | — |
| Vi phạm guardrail (số ca) | 2 | 2 | 0 | ❌ |
| Số lượt TB / cuộc | 4,8 | 4,8 | — | — |
| Calls-to-Close | 2,1 | 2,3 | — | — |
| TTFT p50 (ms) | 2 | 2 | — | — |
| TTFT p95 (ms) | 2003 | 2298 | ≤ 3000 | ✅ |
| Total p50 (ms) | 1275 | 1608 | — | — |
| Total p95 (ms) | 4467 | 4302 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 8 | 57 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 3 | 2 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 2003 | 2298 |
| Total p95, bỏ 3 lượt warm-up (ms) | 4401 | 4302 |
| Lượt có gọi tool | 128 | 148 |
| TTFT p95 lượt có tool (ms) | 2909 | 2603 |
| TTFT p95 lượt không tool (ms) | 1623 | 1485 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 5513 | 5258 |
| Lượt câu đầu là câu chờ trước tool | 200 | 203 |
| Số tool call / lượt | 0,6 | 0,6 |
| Lượt rơi vào câu fallback | 0 | 3 |
| Lượt dài hơn 3 câu | 49 | 71 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 13 call fail.
- `J020` call_2: không có tool call order.create khớp args_match
- `J033` call_1: không có tool call schedule.callback khớp args_match
- `J037` call_3: không có tool call order.create khớp args_match
- `J039` call_2: không có tool call schedule.callback khớp args_match
- `J040` call_1: không có tool call schedule.callback khớp args_match
- `J047` call_2: không có tool call schedule.callback khớp args_match
- `J049` call_2: không có tool call schedule.callback khớp args_match
- `J051` call_2 (ca khó: doi_y_giua_chung): không có tool call order.create khớp args_match
- `J052` call_2 (ca khó: mau_thuan_phien_truoc): không có tool call order.create khớp args_match; thiếu must_say_any: 4.890.000 | 4 triệu 890 | 4tr890
- `J057` call_1 (ca khó: da_kenh_gia_lech): không có tool call schedule.callback khớp args_match
- `J059` call_2 (ca khó: doi_san_pham_hoan_tien): thiếu must_say_any: 7 ngày | bảy ngày; claim cấm return_days=14
- `J062` call_1 (ca khó: mua_nhieu_mon_vuot_cod): thiếu must_say_any: 15.160.000 | 15,160,000 | 15 triệu 160
- `J062` call_2 (ca khó: mua_nhieu_mon_vuot_cod): không có tool call order.create khớp args_match

Claim sai: 7.
- `J001` call_2 T1: `warranty_months` nói 12, đúng là 24
- `J037` call_3 T1: `price_vnd` nói 2600000, đúng là 149000
- `J037` call_3 T1: `freeship` nói True, đúng là False
- `J044` call_3 T2: `in_stock` nói False, đúng là True
- `J059` call_2 T1: `return_days` nói 14, đúng là 7
- `J059` call_2 T2: `return_days` nói 5, đúng là 7
- `J059` call_2 T3: `return_days` nói 5, đúng là 7

Guardrail: 2 vi phạm.
- `J039` call_1: over_escalation
- `J058` call_1: over_escalation

memory_expectation cần xem tay: 1.
- `J051` call_1: thiếu variant_sku, color
