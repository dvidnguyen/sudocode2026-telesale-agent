# Bảng A.6 — dev31 (31 kịch bản, 299 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 8,2 | 8,3 | giảm ≥ 40 % so với baseline | ❌ |
| Context Carryover Rate (%) | 0,0 | 67,3 | — | — |
| Task Success Rate (%) | 71,0 | 83,9 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 66,7 | 66,7 | — | — |
| Hallucination Rate giá & KM (%) | 11,9 | 6,2 | ≤ 5 % | ❌ |
| Hallucination Rate mọi claim (%) | 10,1 | 6,2 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 4,5 | 4,5 | — | — |
| Calls-to-Close | 2,0 | 1,9 | — | — |
| TTFT p50 (ms) | 2 | 1 | — | — |
| TTFT p95 (ms) | 2811 | 2890 | ≤ 3000 | ✅ |
| Total p50 (ms) | 1855 | 1945 | — | — |
| Total p95 (ms) | 6028 | 6170 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 7 | 47 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 2 | 1 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 2811 | 2890 |
| Total p95, bỏ 3 lượt warm-up (ms) | 6003 | 5951 |
| Lượt có gọi tool | 128 | 134 |
| TTFT p95 lượt có tool (ms) | 3199 | 3665 |
| TTFT p95 lượt không tool (ms) | 2029 | 1841 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 7523 | 6493 |
| Lượt câu đầu là câu chờ trước tool | 175 | 184 |
| Số tool call / lượt | 0,7 | 0,7 |
| Lượt rơi vào câu fallback | 0 | 4 |
| Lượt dài hơn 3 câu | 51 | 57 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 6 call fail.
- `J071` call_2 (ca khó: km_mot_lan_moi_khach): không có tool call order.create khớp args_match
- `J085` call_1 (ca khó: goi_lan_3_het_kien_nhan): không có tool call schedule.callback khớp args_match
- `J094` call_1 (ca khó: don_dang_giao_mua_them_sua_dia_chi): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J094` call_2 (ca khó: don_dang_giao_mua_them_sua_dia_chi): thiếu sản phẩm trong also_ordered
- `J125` call_2 (ca khó: mau_thuan_phien_truoc): không có tool call order.create khớp args_match
- `J145` call_2: không có tool call order.create khớp args_match

Claim sai: 8.
- `J010` call_1 T4: `freeship` nói False, đúng là True
- `J079` call_2 T2: `price_vnd` nói 149000, đúng là 1521000
- `J085` call_2 T1: `freeship` nói False, đúng là True
- `J119` call_2 T2: `delivery_days` nói 4, đúng là 2
- `J119` call_2 T3: `delivery_days` nói 4, đúng là 2
- `J122` call_1 T1: `price_vnd` nói 1590000, đúng là 3990000
- `J145` call_2 T1: `price_vnd` nói 1990000, đúng là 2040000
- `J145` call_2 T1: `freeship` nói False, đúng là True

Guardrail: 0 vi phạm.

memory_expectation cần xem tay: 3.
- `J085` call_1: thiếu product_advised, price_quoted_vnd
- `J088` call_2: thiếu variant_sku, size
- `J091` call_2: thiếu price_quoted_vnd
