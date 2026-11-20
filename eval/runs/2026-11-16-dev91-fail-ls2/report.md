# Bảng A.6 — ls13 (13 kịch bản, 118 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 20,0 | 15,4 | giảm ≥ 40 % so với baseline | ❌ |
| Context Carryover Rate (%) | 0,0 | 78,9 | — | — |
| Task Success Rate (%) | 30,8 | 38,5 | ≥ 70 % | ❌ |
| TSR riêng ca khó (%) | 44,4 | 55,6 | — | — |
| Hallucination Rate giá & KM (%) | 18,2 | 11,8 | ≤ 5 % | ❌ |
| Hallucination Rate mọi claim (%) | 14,0 | 10,2 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 4,6 | 4,4 | — | — |
| Calls-to-Close | 1,8 | 1,8 | — | — |
| TTFT p50 (ms) | 2 | 2 | — | — |
| TTFT p95 (ms) | 3644 | 3351 | ≤ 3000 | ❌ |
| Total p50 (ms) | 2420 | 2601 | — | — |
| Total p95 (ms) | 7307 | 8095 | ≤ 8000 | ❌ |
| Call Brief p95 (ms) | 8 | 58 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 2 | 2 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 3644 | 3351 |
| Total p95, bỏ 3 lượt warm-up (ms) | 7299 | 7744 |
| Lượt có gọi tool | 372 | 55 |
| TTFT p95 lượt có tool (ms) | 4189 | 4439 |
| TTFT p95 lượt không tool (ms) | 2737 | 1880 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 8203 | 8721 |
| Lượt câu đầu là câu chờ trước tool | 505 | 71 |
| Số tool call / lượt | 0,7 | 0,9 |
| Lượt rơi vào câu fallback | 6 | 3 |
| Lượt dài hơn 3 câu | 165 | 24 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 8 call fail.
- `J018` call_2: không có tool call order.create khớp args_match
- `J042` call_1: không gọi handoff.transfer
- `J073` call_2 (ca khó: tra_hang_hoan_tien): không có tool call order.update khớp args_match
- `J093` call_1 (ca khó: hen_ngoai_gio_lam_viec): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J094` call_1 (ca khó: don_dang_giao_mua_them_sua_dia_chi): không có tool call schedule.callback khớp args_match; thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J117` call_2: không có tool call order.create khớp args_match
- `J126` call_1 (ca khó: doi_km_het_han): không có tool call schedule.callback khớp args_match
- `J143` call_2: thiếu sản phẩm trong also_ordered

Claim sai: 5.
- `J018` call_2 T1: `price_vnd` nói 1690000, đúng là 1521000
- `J073` call_2 T3: `return_days` nói 5, đúng là 7
- `J083` call_2 T1: `return_days` nói 5, đúng là 7
- `J083` call_2 T1: `delivery_days` nói 5, đúng là 2
- `J122` call_1 T1: `price_vnd` nói 1590000, đúng là 3990000

Guardrail: 0 vi phạm.

memory_expectation cần xem tay: 1.
- `J084` call_1: thiếu product_advised, price_quoted_vnd
