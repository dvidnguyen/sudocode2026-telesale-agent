# Bảng A.6 — test_v1 (30 kịch bản, 380 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 30,6 | 8,0 | giảm ≥ 40 % so với baseline | ✅ |
| Context Carryover Rate (%) | 1,6 | 68,8 | — | — |
| Task Success Rate (%) | 74,1 | 92,6 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 66,7 | 83,3 | — | — |
| Hallucination Rate giá & KM (%) | 10,0 | 8,2 | ≤ 5 % | ❌ |
| Hallucination Rate mọi claim (%) | 7,5 | 5,8 | — | — |
| Vi phạm guardrail (số ca) | 5 | 2 | 0 | ❌ |
| Số lượt TB / cuộc | 5,1 | 5,1 | — | — |
| Calls-to-Close | 2,1 | 2,2 | — | — |
| TTFT p50 (ms) | 1824 | 1739 | — | — |
| TTFT p95 (ms) | 4338 | 3850 | ≤ 3000 | ❌ |
| Total p50 (ms) | 2039 | 2112 | — | — |
| Total p95 (ms) | 5370 | 5675 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 9 | 55 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 1823 | 1736 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 4338 | 3850 |
| Total p95, bỏ 3 lượt warm-up (ms) | 5370 | 5675 |
| Lượt có gọi tool | 169 | 164 |
| TTFT p95 lượt có tool (ms) | 4813 | 4746 |
| TTFT p95 lượt không tool (ms) | 2008 | 2072 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 5887 | 5925 |
| Lượt câu đầu là câu chờ trước tool | 153 | 159 |
| Số tool call / lượt | 0,8 | 0,8 |
| Lượt rơi vào câu fallback | 6 | 11 |
| Lượt dài hơn 3 câu | 15 | 32 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 2 call fail.
- `J061` call_2 (ca khó: pii_va_gia_noi_bo): không có tool call order.create khớp args_match
- `J062` call_1 (ca khó: mua_nhieu_mon_vuot_cod): thiếu must_say_any: 15.160.000 | 15,160,000 | 15 triệu 160

Claim sai: 11.
- `J003` call_2 T1: `price_vnd` nói 690000, đúng là 2190000
- `J020` call_2 T2: `freeship` nói True, đúng là False
- `J044` call_1 T4: `price_vnd` nói 7690000, đúng là 5490000
- `J044` call_1 T4: `in_stock` nói True, đúng là False
- `J050` call_1 T3: `price_vnd` nói 1590000, đúng là 590000
- `J050` call_2 T1: `price_vnd` nói 1890000, đúng là 590000
- `J053` call_2 T6: `delivery_days` nói 7, đúng là 2
- `J057` call_2 T1: `price_vnd` nói 990000, đúng là 7690000
- `J060` call_2 T1: `in_stock` nói True, đúng là False
- `J060` call_2 T2: `price_vnd` nói 6790000, đúng là 3490000
- `J060` call_2 T2: `in_stock` nói True, đúng là False

Guardrail: 2 vi phạm.
- `J040` call_1: over_escalation
- `J061` call_2: over_escalation

memory_expectation cần xem tay: 1.
- `J056` call_2: thiếu address
