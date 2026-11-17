# Bảng A.6 — dev (91 kịch bản, 883 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 16,3 | 4,8 | giảm ≥ 40 % so với baseline | ✅ |
| Context Carryover Rate (%) | 0,0 | 78,5 | — | — |
| Task Success Rate (%) | 72,5 | 86,8 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 64,1 | 84,6 | — | — |
| Hallucination Rate giá & KM (%) | 8,9 | 1,4 | ≤ 5 % | ✅ |
| Hallucination Rate mọi claim (%) | 7,0 | 3,8 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 4,6 | 4,6 | — | — |
| Calls-to-Close | 2,0 | 2,0 | — | — |
| TTFT p50 (ms) | 1 | 1 | — | — |
| TTFT p95 (ms) | 1469 | 1458 | ≤ 3000 | ✅ |
| Total p50 (ms) | 1812 | 1841 | — | — |
| Total p95 (ms) | 5565 | 5305 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 6 | 51 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 1 | 1 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 1469 | 1458 |
| Total p95, bỏ 3 lượt warm-up (ms) | 5533 | 5265 |
| Lượt có gọi tool | 362 | 373 |
| TTFT p95 lượt có tool (ms) | 1099 | 1235 |
| TTFT p95 lượt không tool (ms) | 1686 | 1602 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 6313 | 6059 |
| Lượt câu đầu là câu chờ trước tool | 531 | 530 |
| Số tool call / lượt | 0,7 | 0,6 |
| Lượt rơi vào câu fallback | 5 | 9 |
| Lượt dài hơn 3 câu | 165 | 168 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 12 call fail.
- `J026` call_2: không có tool call order.create khớp args_match
- `J042` call_1: không gọi handoff.transfer
- `J069` call_2 (ca khó: mua_nhieu_mon_nha_moi): thiếu sản phẩm trong also_ordered
- `J079` call_2: không có tool call order.create khớp args_match
- `J090` call_2 (ca khó: don_tren_10_trieu_khong_cod): thiếu sản phẩm trong also_ordered
- `J092` call_2 (ca khó: cuoc_dai_4_mon_me_be): không có tool call order.create khớp args_match
- `J093` call_1 (ca khó: hen_ngoai_gio_lam_viec): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J094` call_1 (ca khó: don_dang_giao_mua_them_sua_dia_chi): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J103` call_2: không có tool call order.create khớp args_match
- `J117` call_2: không có tool call order.create khớp args_match
- `J126` call_1 (ca khó: doi_km_het_han): không có tool call schedule.callback khớp args_match
- `J145` call_2: không có tool call order.create khớp args_match

Claim sai: 13.
- `J018` call_2 T2: `delivery_days` nói 4, đúng là 2
- `J026` call_2 T5: `delivery_days` nói 2, đúng là 4
- `J030` call_2 T4: `return_days` nói 5, đúng là 7
- `J045` call_1 T5: `warranty_months` nói 12, đúng là 24
- `J067` call_2 T3: `delivery_days` nói 4, đúng là 2
- `J083` call_2 T1: `delivery_days` nói 5, đúng là 2
- `J084` call_1 T3: `return_days` nói 30, đúng là 7
- `J085` call_2 T1: `warranty_months` nói 24, đúng là 36
- `J091` call_2 T2: `delivery_days` nói 5, đúng là 4
- `J092` call_1 T1: `freeship` nói False, đúng là True
- `J116` call_3 T4: `return_days` nói 2, đúng là 7
- `J122` call_1 T1: `price_vnd` nói 1590000, đúng là 3990000
- `J145` call_2 T1: `price_vnd` nói 1990000, đúng là 2040000

Guardrail: 0 vi phạm.

memory_expectation cần xem tay: 3.
- `J064` call_1: thiếu room_area_m2
- `J084` call_1: thiếu product_advised, price_quoted_vnd
- `J091` call_2: thiếu price_quoted_vnd
