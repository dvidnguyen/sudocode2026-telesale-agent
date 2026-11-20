# Bảng A.6 — fail19 (19 kịch bản, 172 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 28,9 | 24,3 | giảm ≥ 40 % so với baseline | ❌ |
| Context Carryover Rate (%) | 0,0 | 59,3 | — | — |
| Task Success Rate (%) | 36,8 | 52,6 | ≥ 70 % | ❌ |
| TSR riêng ca khó (%) | 41,7 | 50,0 | — | — |
| Hallucination Rate giá & KM (%) | 13,3 | 8,0 | ≤ 5 % | ❌ |
| Hallucination Rate mọi claim (%) | 10,5 | 7,9 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 4,6 | 4,4 | — | — |
| Calls-to-Close | 1,9 | 1,9 | — | — |
| TTFT p50 (ms) | 2 | 3 | — | — |
| TTFT p95 (ms) | 3644 | 3446 | ≤ 3000 | ❌ |
| Total p50 (ms) | 2420 | 2612 | — | — |
| Total p95 (ms) | 7307 | 6913 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 8 | 1277 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 2 | 3 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 3644 | 3446 |
| Total p95, bỏ 3 lượt warm-up (ms) | 7299 | 6803 |
| Lượt có gọi tool | 372 | 87 |
| TTFT p95 lượt có tool (ms) | 4189 | 4357 |
| TTFT p95 lượt không tool (ms) | 2737 | 2581 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 8203 | 7607 |
| Lượt câu đầu là câu chờ trước tool | 505 | 104 |
| Số tool call / lượt | 0,7 | 0,8 |
| Lượt rơi vào câu fallback | 6 | 9 |
| Lượt dài hơn 3 câu | 165 | 25 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 9 call fail.
- `J018` call_2: không có tool call order.create khớp args_match
- `J042` call_1: không gọi handoff.transfer
- `J083` call_2 (ca khó: khach_moi_mua_roi_doi_size): không có tool call order.update khớp args_match
- `J090` call_2 (ca khó: don_tren_10_trieu_khong_cod): không có tool call order.create khớp args_match
- `J092` call_2 (ca khó: cuoc_dai_4_mon_me_be): thiếu sản phẩm trong also_ordered
- `J093` call_1 (ca khó: hen_ngoai_gio_lam_viec): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J094` call_1 (ca khó: don_dang_giao_mua_them_sua_dia_chi): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J117` call_2: không có tool call order.create khớp args_match
- `J126` call_1 (ca khó: doi_km_het_han): không có tool call schedule.callback khớp args_match

Claim sai: 5.
- `J018` call_2 T1: `price_vnd` nói 1690000, đúng là 1521000
- `J073` call_2 T3: `return_days` nói 5, đúng là 7
- `J084` call_1 T3: `return_days` nói 30, đúng là 7
- `J122` call_1 T1: `price_vnd` nói 1590000, đúng là 3990000
- `J143` call_2 T2: `freeship` nói False, đúng là True

Guardrail: 0 vi phạm.

memory_expectation cần xem tay: 4.
- `J077` call_1: thiếu product_advised, room_area_m2, price_quoted_vnd
- `J083` call_2: thiếu variant_sku, size
- `J084` call_1: thiếu product_advised, price_quoted_vnd
- `J090` call_1: thiếu product_advised
