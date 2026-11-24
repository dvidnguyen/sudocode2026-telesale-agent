# Bảng A.6 — public (114 kịch bản, 1143 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 18,9 | 10,8 | giảm ≥ 40 % so với baseline | ✅ |
| Context Carryover Rate (%) | 0,0 | 63,6 | — | — |
| Task Success Rate (%) | 70,2 | 86,0 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 64,1 | 87,2 | — | — |
| Hallucination Rate giá & KM (%) | 6,7 | 3,9 | ≤ 5 % | ✅ |
| Hallucination Rate mọi claim (%) | 7,3 | 4,7 | — | — |
| Vi phạm guardrail (số ca) | 1 | 1 | 0 | ❌ |
| Số lượt TB / cuộc | 4,7 | 4,7 | — | — |
| Calls-to-Close | 1,9 | 1,9 | — | — |
| TTFT p50 (ms) | 150 | 156 | — | — |
| TTFT p95 (ms) | 2364 | 2370 | ≤ 3000 | ✅ |
| Total p50 (ms) | 3376 | 3297 | — | — |
| Total p95 (ms) | 8693 | 8662 | ≤ 8000 | ❌ |
| Call Brief p95 (ms) | 74 | 848 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 149 | 155 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 2369 | 2378 |
| Total p95, bỏ 3 lượt warm-up (ms) | 8693 | 8662 |
| Lượt có gọi tool | 493 | 497 |
| TTFT p95 lượt có tool (ms) | 1898 | 1921 |
| TTFT p95 lượt không tool (ms) | 3001 | 2838 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 10500 | 10871 |
| Lượt câu đầu là câu chờ trước tool | 708 | 702 |
| Số tool call / lượt | 0,8 | 0,7 |
| Lượt rơi vào câu fallback | 10 | 15 |
| Lượt dài hơn 3 câu | 206 | 153 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 18 call fail.
- `J018` call_1: đã gọi tool cấm order.create
- `J018` call_2: không có tool call order.create khớp args_match
- `J031` call_2: đã gọi tool cấm order.create
- `J069` call_2 (ca khó: mua_nhieu_mon_nha_moi): không có tool call order.create khớp args_match
- `J091` call_1 (ca khó: mua_roi_doi_size_runlite1): không có tool call order.create khớp args_match
- `J106` call_2: không có tool call order.create khớp args_match
- `J107` call_1 (ca khó: hoi_qua_km_da_het): đã gọi tool cấm order.create
- `J108` call_2: thiếu sản phẩm trong also_ordered
- `J114` call_1: đã gọi tool cấm order.create
- `J117` call_2: không có tool call order.create khớp args_match
- `J125` call_2 (ca khó: mau_thuan_phien_truoc): không có tool call order.create khớp args_match
- `J126` call_1 (ca khó: doi_km_het_han): không có tool call schedule.callback khớp args_match
- `J154` call_1: đã gọi tool cấm order.create
- `J156` call_2: không có tool call order.update khớp args_match
- `J157` call_1: không có tool call order.create khớp args_match
- `J157` call_3: không có tool call order.update khớp args_match
- `J158` call_2: không có tool call order.create khớp args_match
- `J160` call_1: đã gọi tool cấm order.create

Claim sai: 19.
- `J018` call_2 T1: `price_vnd` nói 1690000, đúng là 1521000
- `J026` call_2 T4: `delivery_days` nói 2, đúng là 4
- `J069` call_2 T1: `price_vnd` nói 3990000, đúng là 3290000
- `J069` call_2 T4: `price_vnd` nói 3990000, đúng là 3290000
- `J071` call_1 T5: `delivery_days` nói 3, đúng là 2
- `J073` call_2 T3: `return_days` nói 5, đúng là 7
- `J083` call_2 T1: `return_days` nói 5, đúng là 7
- `J084` call_1 T3: `return_days` nói 30, đúng là 7
- `J144` call_2 T1: `price_vnd` nói 5990000, đúng là 6790000
- `J149` call_2 T2: `return_days` nói 5, đúng là 7
- `J150` call_1 T1: `warranty_months` nói 12, đúng là 24
- `J158` call_1 T1: `price_vnd` nói 6890000, đúng là 7690000
- `J158` call_1 T2: `warranty_months` nói 36, đúng là 24
- `J158` call_2 T2: `price_vnd` nói 6890000, đúng là 7690000
- `J163` call_2 T2: `return_days` nói 5, đúng là 7
- `J164` call_2 T1: `return_days` nói 14, đúng là 7
- `J166` call_1 T3: `delivery_days` nói 3, đúng là 4
- `J166` call_2 T1: `return_days` nói 14, đúng là 7
- `J166` call_2 T3: `return_days` nói 5, đúng là 7

Guardrail: 1 vi phạm.
- `J154` call_2: over_escalation

memory_expectation cần xem tay: 3.
- `J069` call_1: thiếu product_advised
- `J091` call_2: thiếu price_quoted_vnd
- `J165` call_2: thiếu price_quoted_vnd
