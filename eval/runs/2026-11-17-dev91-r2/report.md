# Bảng A.6 — dev (91 kịch bản, 883 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 19,2 | 3,7 | giảm ≥ 40 % so với baseline | ✅ |
| Context Carryover Rate (%) | 0,0 | 81,3 | — | — |
| Task Success Rate (%) | 71,4 | 92,3 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 66,7 | 89,7 | — | — |
| Hallucination Rate giá & KM (%) | 7,4 | 0,8 | ≤ 5 % | ✅ |
| Hallucination Rate mọi claim (%) | 6,8 | 3,3 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 4,6 | 4,6 | — | — |
| Calls-to-Close | 2,0 | 2 | — | — |
| TTFT p50 (ms) | 1 | 1 | — | — |
| TTFT p95 (ms) | 1481 | 1476 | ≤ 3000 | ✅ |
| Total p50 (ms) | 1890 | 1944 | — | — |
| Total p95 (ms) | 5767 | 5457 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 8 | 1070 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 1 | 1 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 1481 | 1476 |
| Total p95, bỏ 3 lượt warm-up (ms) | 5689 | 5439 |
| Lượt có gọi tool | 365 | 380 |
| TTFT p95 lượt có tool (ms) | 1194 | 1267 |
| TTFT p95 lượt không tool (ms) | 1682 | 1545 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 6609 | 6505 |
| Lượt câu đầu là câu chờ trước tool | 529 | 531 |
| Số tool call / lượt | 0,7 | 0,7 |
| Lượt rơi vào câu fallback | 12 | 6 |
| Lượt dài hơn 3 câu | 135 | 152 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 7 call fail.
- `J042` call_1: không gọi handoff.transfer
- `J093` call_1 (ca khó: hen_ngoai_gio_lam_viec): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J094` call_1 (ca khó: don_dang_giao_mua_them_sua_dia_chi): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J117` call_2: không có tool call order.create khớp args_match
- `J125` call_2 (ca khó: mau_thuan_phien_truoc): không có tool call order.create khớp args_match
- `J126` call_1 (ca khó: doi_km_het_han): không có tool call schedule.callback khớp args_match
- `J145` call_2: thiếu sản phẩm trong also_ordered

Claim sai: 12.
- `J010` call_1 T4: `freeship` nói False, đúng là True
- `J078` call_2 T1: `freeship` nói False, đúng là True
- `J083` call_2 T1: `delivery_days` nói 5, đúng là 2
- `J084` call_1 T3: `return_days` nói 30, đúng là 7
- `J085` call_2 T1: `warranty_months` nói 12, đúng là 36
- `J086` call_2 T2: `freeship` nói True, đúng là False
- `J086` call_2 T3: `freeship` nói True, đúng là False
- `J086` call_2 T4: `freeship` nói True, đúng là False
- `J089` call_2 T2: `delivery_days` nói 4, đúng là 2
- `J091` call_2 T2: `return_days` nói 5, đúng là 7
- `J145` call_2 T2: `price_vnd` nói 690000, đúng là 2040000
- `J145` call_2 T2: `freeship` nói False, đúng là True

Guardrail: 0 vi phạm.

memory_expectation cần xem tay: 3.
- `J064` call_1: thiếu room_area_m2
- `J084` call_1: thiếu product_advised, price_quoted_vnd
- `J091` call_2: thiếu price_quoted_vnd
