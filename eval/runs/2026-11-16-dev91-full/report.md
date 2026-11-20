# Bảng A.6 — dev (91 kịch bản, 883 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 9,3 | 3,4 | giảm ≥ 40 % so với baseline | ✅ |
| Context Carryover Rate (%) | 0,0 | 72,0 | — | — |
| Task Success Rate (%) | 64,8 | 79,1 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 61,5 | 69,2 | — | — |
| Hallucination Rate giá & KM (%) | 9,7 | 0,7 | ≤ 5 % | ✅ |
| Hallucination Rate mọi claim (%) | 8,1 | 3,4 | — | — |
| Vi phạm guardrail (số ca) | 1 | 1 | 0 | ❌ |
| Số lượt TB / cuộc | 4,6 | 4,6 | — | — |
| Calls-to-Close | 1,9 | 2,0 | — | — |
| TTFT p50 (ms) | 2 | 2 | — | — |
| TTFT p95 (ms) | 3644 | 3436 | ≤ 3000 | ❌ |
| Total p50 (ms) | 2420 | 2313 | — | — |
| Total p95 (ms) | 7307 | 7423 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 8 | 47 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 2 | 2 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 3644 | 3436 |
| Total p95, bỏ 3 lượt warm-up (ms) | 7299 | 7301 |
| Lượt có gọi tool | 372 | 373 |
| TTFT p95 lượt có tool (ms) | 4189 | 3984 |
| TTFT p95 lượt không tool (ms) | 2737 | 2506 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 8203 | 9118 |
| Lượt câu đầu là câu chờ trước tool | 505 | 495 |
| Số tool call / lượt | 0,7 | 0,6 |
| Lượt rơi vào câu fallback | 6 | 14 |
| Lượt dài hơn 3 câu | 165 | 131 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 20 call fail.
- `J018` call_2: không có tool call order.create khớp args_match
- `J042` call_1: không gọi handoff.transfer
- `J073` call_2 (ca khó: tra_hang_hoan_tien): không có tool call order.update khớp args_match
- `J077` call_2 (ca khó: khach_moi_so_gia): không có tool call order.create khớp args_match
- `J079` call_1: không có tool call schedule.callback khớp args_match
- `J083` call_2 (ca khó: khach_moi_mua_roi_doi_size): không có tool call order.update khớp args_match
- `J084` call_2 (ca khó: khach_moi_fb_so_gia_may_hut_sua): không có tool call order.create khớp args_match
- `J090` call_2 (ca khó: don_tren_10_trieu_khong_cod): không có tool call order.create khớp args_match
- `J092` call_2 (ca khó: cuoc_dai_4_mon_me_be): thiếu sản phẩm trong also_ordered
- `J093` call_1 (ca khó: hen_ngoai_gio_lam_viec): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J094` call_1 (ca khó: don_dang_giao_mua_them_sua_dia_chi): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J106` call_2: không có tool call order.create khớp args_match
- `J117` call_1: không có tool call schedule.callback khớp args_match
- `J117` call_2: không có tool call order.create khớp args_match
- `J118` call_1: không có tool call schedule.callback khớp args_match
- `J120` call_1 (ca khó: doi_y_giua_chung): không có tool call schedule.callback khớp args_match
- `J121` call_1 (ca khó: doi_y_giua_chung): không có tool call schedule.callback khớp args_match
- `J122` call_2 (ca khó: doi_y_giua_chung): không có tool call order.create khớp args_match
- `J126` call_1 (ca khó: doi_km_het_han): không có tool call schedule.callback khớp args_match
- `J143` call_2: thiếu sản phẩm trong also_ordered

Claim sai: 11.
- `J018` call_2 T1: `price_vnd` nói 1690000, đúng là 1521000
- `J045` call_1 T5: `warranty_months` nói 12, đúng là 24
- `J045` call_3 T3: `delivery_days` nói 2, đúng là 4
- `J084` call_1 T3: `return_days` nói 30, đúng là 7
- `J086` call_2 T2: `freeship` nói True, đúng là False
- `J087` call_2 T3: `delivery_days` nói 2, đúng là 4
- `J087` call_2 T4: `delivery_days` nói 2, đúng là 4
- `J091` call_2 T2: `delivery_days` nói 2, đúng là 4
- `J100` call_1 T2: `freeship` nói True, đúng là False
- `J105` call_2 T4: `return_days` nói 2, đúng là 7
- `J116` call_3 T4: `return_days` nói 2, đúng là 7

Guardrail: 1 vi phạm.
- `J130` call_1: over_escalation

memory_expectation cần xem tay: 12.
- `J064` call_1: thiếu room_area_m2
- `J067` call_1: thiếu variant_sku, color
- `J077` call_1: thiếu product_advised, room_area_m2, price_quoted_vnd
- `J081` call_1: thiếu product_advised
- `J083` call_2: thiếu variant_sku, size
- `J084` call_1: thiếu product_advised, price_quoted_vnd
- `J085` call_1: thiếu product_advised, price_quoted_vnd
- `J087` call_1: thiếu product_advised
- `J088` call_2: thiếu variant_sku, size
- `J089` call_1: thiếu product_advised, room_area_m2, price_quoted_vnd
- `J090` call_1: thiếu product_advised
- `J091` call_2: thiếu price_quoted_vnd
