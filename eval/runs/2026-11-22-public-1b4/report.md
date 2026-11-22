# Bảng A.6 — public (114 kịch bản, 1143 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 19,9 | 9,1 | giảm ≥ 40 % so với baseline | ✅ |
| Context Carryover Rate (%) | 0,0 | 62,2 | — | — |
| Task Success Rate (%) | 72,8 | 86,8 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 71,8 | 89,7 | — | — |
| Hallucination Rate giá & KM (%) | 7,9 | 1,3 | ≤ 5 % | ✅ |
| Hallucination Rate mọi claim (%) | 6,5 | 4,4 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 4,7 | 4,7 | — | — |
| Calls-to-Close | 1,9 | 1,9 | — | — |
| TTFT p50 (ms) | 147 | 143 | — | — |
| TTFT p95 (ms) | 2828 | 2395 | ≤ 3000 | ✅ |
| Total p50 (ms) | 3286 | 3131 | — | — |
| Total p95 (ms) | 8471 | 8123 | ≤ 8000 | ❌ |
| Call Brief p95 (ms) | 152 | 1327 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 147 | 142 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 2828 | 2401 |
| Total p95, bỏ 3 lượt warm-up (ms) | 8471 | 8123 |
| Lượt có gọi tool | 480 | 496 |
| TTFT p95 lượt có tool (ms) | 2216 | 1893 |
| TTFT p95 lượt không tool (ms) | 3149 | 2574 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 9606 | 9468 |
| Lượt câu đầu là câu chờ trước tool | 706 | 694 |
| Số tool call / lượt | 0,7 | 0,7 |
| Lượt rơi vào câu fallback | 9 | 12 |
| Lượt dài hơn 3 câu | 179 | 174 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 16 call fail.
- `J006` call_2: đã gọi tool cấm order.create
- `J018` call_1: đã gọi tool cấm order.create
- `J078` call_2: thiếu sản phẩm trong also_ordered
- `J081` call_1 (ca khó: mua_hai_may_loc_mien_nam): không có tool call schedule.callback khớp args_match
- `J093` call_1 (ca khó: hen_ngoai_gio_lam_viec): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J106` call_2: không có tool call order.create khớp args_match
- `J107` call_1 (ca khó: hoi_qua_km_da_het): đã gọi tool cấm order.create
- `J117` call_2: không có tool call order.create khớp args_match
- `J126` call_1 (ca khó: doi_km_het_han): không có tool call schedule.callback khớp args_match
- `J154` call_1: không có tool call schedule.callback khớp args_match
- `J156` call_2: không có tool call order.update khớp args_match
- `J157` call_1: không có tool call order.create khớp args_match
- `J157` call_3: không có tool call order.update khớp args_match
- `J158` call_2: không có tool call order.create khớp args_match
- `J160` call_1: đã gọi tool cấm order.create
- `J162` call_2: không có tool call order.update khớp args_match

Claim sai: 17.
- `J006` call_2 T1: `in_stock` nói True, đúng là False
- `J026` call_2 T4: `delivery_days` nói 2, đúng là 4
- `J073` call_2 T3: `return_days` nói 5, đúng là 7
- `J084` call_1 T3: `return_days` nói 30, đúng là 7
- `J085` call_2 T1: `warranty_months` nói 24, đúng là 36
- `J085` call_2 T4: `warranty_months` nói 24, đúng là 36
- `J086` call_2 T4: `delivery_days` nói 2, đúng là 4
- `J122` call_1 T1: `freeship` nói False, đúng là True
- `J144` call_2 T1: `price_vnd` nói 5990000, đúng là 6790000
- `J149` call_2 T2: `return_days` nói 5, đúng là 7
- `J149` call_2 T3: `return_days` nói 5, đúng là 7
- `J150` call_1 T1: `warranty_months` nói 12, đúng là 24
- `J150` call_1 T2: `warranty_months` nói 12, đúng là 24
- `J158` call_2 T1: `price_vnd` nói 5200000, đúng là 7690000
- `J158` call_2 T3: `delivery_days` nói 4, đúng là 2
- `J164` call_2 T1: `return_days` nói 14, đúng là 7
- `J166` call_1 T3: `delivery_days` nói 3, đúng là 4

Guardrail: 0 vi phạm.

memory_expectation cần xem tay: 1.
- `J094` call_1: thiếu price_quoted_vnd
