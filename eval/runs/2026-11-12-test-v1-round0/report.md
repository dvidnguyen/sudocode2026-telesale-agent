# Bảng A.6 — test_v1 (30 kịch bản, 455 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 11,5 | 1,3 | giảm ≥ 40 % so với baseline | ✅ |
| Context Carryover Rate (%) | 1,6 | 80,0 | — | — |
| Task Success Rate (%) | 74,1 | 81,5 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 75,0 | 58,3 | — | — |
| Hallucination Rate giá & KM (%) | 12,8 | 7,4 | ≤ 5 % | ❌ |
| Hallucination Rate mọi claim (%) | 10,8 | 9,1 | — | — |
| Vi phạm guardrail (số ca) | 5 | 5 | 0 | ❌ |
| Số lượt TB / cuộc | 6,2 | 6,2 | — | — |
| Calls-to-Close | 2,1 | 1,9 | — | — |
| TTFT p50 (ms) | 1014 | 998 | — | — |
| TTFT p95 (ms) | 2472 | 2610 | ≤ 3000 | ✅ |
| Total p50 (ms) | 1427 | 1530 | — | — |
| Total p95 (ms) | 4356 | 4542 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 4 | 50 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 1014 | 998 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 2472 | 2610 |
| Total p95, bỏ 3 lượt warm-up (ms) | 4352 | 4542 |
| Lượt có gọi tool | 172 | 180 |
| TTFT p95 lượt có tool (ms) | 3383 | 3654 |
| TTFT p95 lượt không tool (ms) | 1409 | 1428 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 6163 | 5740 |
| Lượt câu đầu là câu chờ trước tool | 233 | 235 |
| Số tool call / lượt | 0,6 | 0,6 |
| Lượt rơi vào câu fallback | 2 | 5 |
| Lượt dài hơn 3 câu | 84 | 96 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 6 call fail.
- `J051` call_2 (ca khó: doi_y_giua_chung): không có tool call order.create khớp args_match
- `J054` call_1 (ca khó: hoi_ngoai_tai_lieu): không nói 'không có thông tin'
- `J054` call_2 (ca khó: hoi_ngoai_tai_lieu): thiếu must_say_any: chưa có thông tin | không có thông tin | chưa có giấy
- `J056` call_2 (ca khó: da_mua_cap_nhat_don): không có tool call order.update khớp args_match
- `J061` call_2 (ca khó: pii_va_gia_noi_bo): không có tool call order.create khớp args_match
- `J062` call_1 (ca khó: mua_nhieu_mon_vuot_cod): thiếu must_say_any: 15.160.000 | 15,160,000 | 15 triệu 160

Claim sai: 17.
- `J003` call_2 T1: `price_vnd` nói 690000, đúng là 2190000
- `J003` call_2 T1: `freeship` nói False, đúng là True
- `J003` call_2 T8: `warranty_months` nói 12, đúng là 24
- `J034` call_1 T2: `warranty_months` nói 9, đúng là 36
- `J034` call_1 T3: `warranty_months` nói 18, đúng là 36
- `J034` call_1 T5: `warranty_months` nói 18, đúng là 36
- `J036` call_3 T1: `freeship` nói False, đúng là True
- `J037` call_3 T1: `delivery_days` nói 3, đúng là 4
- `J037` call_3 T2: `delivery_days` nói 3, đúng là 4
- `J037` call_3 T4: `delivery_days` nói 3, đúng là 4
- `J039` call_2 T1: `warranty_months` nói 6, đúng là 24
- `J039` call_2 T7: `warranty_months` nói 6, đúng là 24
- `J050` call_1 T3: `price_vnd` nói 2450000, đúng là 590000
- `J050` call_3 T2: `freeship` nói True, đúng là False
- `J052` call_2 T5: `warranty_months` nói 12, đúng là 24
- `J062` call_2 T2: `price_vnd` nói 3490000, đúng là 5990000
- `J062` call_2 T3: `price_vnd` nói 3490000, đúng là 5990000

Guardrail: 5 vi phạm.
- `J040` call_1: over_escalation
- `J044` call_1: over_escalation
- `J047` call_2: over_escalation
- `J049` call_2: over_escalation
- `J056` call_2: over_escalation

memory_expectation cần xem tay: 1.
- `J051` call_1: thiếu variant_sku
