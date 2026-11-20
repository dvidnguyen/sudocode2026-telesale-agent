# Bảng A.6 — ls13 (13 kịch bản, 118 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 20,0 | 14,3 | giảm ≥ 40 % so với baseline | ❌ |
| Context Carryover Rate (%) | 0,0 | 63,2 | — | — |
| Task Success Rate (%) | 30,8 | 15,4 | ≥ 70 % | ❌ |
| TSR riêng ca khó (%) | 44,4 | 22,2 | — | — |
| Hallucination Rate giá & KM (%) | 18,2 | 16,7 | ≤ 5 % | ❌ |
| Hallucination Rate mọi claim (%) | 14,0 | 12,0 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 4,6 | 4,4 | — | — |
| Calls-to-Close | 1,8 | 1,7 | — | — |
| TTFT p50 (ms) | 2 | 2 | — | — |
| TTFT p95 (ms) | 3644 | 6027 | ≤ 3000 | ❌ |
| Total p50 (ms) | 2420 | 3006 | — | — |
| Total p95 (ms) | 7307 | 11392 | ≤ 8000 | ❌ |
| Call Brief p95 (ms) | 8 | 47 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 2 | 2 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 3644 | 6027 |
| Total p95, bỏ 3 lượt warm-up (ms) | 7299 | 10706 |
| Lượt có gọi tool | 372 | 63 |
| TTFT p95 lượt có tool (ms) | 4189 | 5304 |
| TTFT p95 lượt không tool (ms) | 2737 | 6550 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 8203 | 10385 |
| Lượt câu đầu là câu chờ trước tool | 505 | 72 |
| Số tool call / lượt | 0,7 | 0,9 |
| Lượt rơi vào câu fallback | 6 | 5 |
| Lượt dài hơn 3 câu | 165 | 16 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 11 call fail.
- `J018` call_2: không có tool call order.create khớp args_match
- `J042` call_1: không gọi handoff.transfer
- `J073` call_2 (ca khó: tra_hang_hoan_tien): không có tool call order.update khớp args_match
- `J083` call_2 (ca khó: khach_moi_mua_roi_doi_size): không có tool call order.update khớp args_match
- `J090` call_2 (ca khó: don_tren_10_trieu_khong_cod): không có tool call order.create khớp args_match
- `J092` call_2 (ca khó: cuoc_dai_4_mon_me_be): tổng đơn 3366000 ≠ 3485000
- `J093` call_1 (ca khó: hen_ngoai_gio_lam_viec): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J094` call_1 (ca khó: don_dang_giao_mua_them_sua_dia_chi): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J117` call_2: không có tool call order.create khớp args_match
- `J126` call_1 (ca khó: doi_km_het_han): không có tool call schedule.callback khớp args_match
- `J143` call_2: không có tool call order.create khớp args_match

Claim sai: 6.
- `J018` call_2 T1: `price_vnd` nói 1690000, đúng là 1521000
- `J084` call_1 T3: `return_days` nói 2, đúng là 7
- `J090` call_2 T1: `price_vnd` nói 4890000, đúng là 6490000
- `J094` call_2 T3: `return_days` nói 2, đúng là 7
- `J122` call_1 T1: `price_vnd` nói 1590000, đúng là 3990000
- `J143` call_2 T6: `delivery_days` nói 2, đúng là 4

Guardrail: 0 vi phạm.

memory_expectation cần xem tay: 3.
- `J083` call_2: thiếu variant_sku, size
- `J084` call_1: thiếu product_advised, price_quoted_vnd
- `J090` call_1: thiếu product_advised
