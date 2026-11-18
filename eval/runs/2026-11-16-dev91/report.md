# Bảng A.6 — dev31 (31 kịch bản, 299 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 16,7 | 6,2 | giảm ≥ 40 % so với baseline | ✅ |
| Context Carryover Rate (%) | 0,0 | 65,5 | — | — |
| Task Success Rate (%) | 54,8 | 77,4 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 41,7 | 66,7 | — | — |
| Hallucination Rate giá & KM (%) | 13,0 | 10,8 | ≤ 5 % | ❌ |
| Hallucination Rate mọi claim (%) | 10,0 | 6,9 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 4,5 | 4,5 | — | — |
| Calls-to-Close | 1,9 | 1,9 | — | — |
| TTFT p50 (ms) | 1 | 2 | — | — |
| TTFT p95 (ms) | 2541 | 2289 | ≤ 3000 | ✅ |
| Total p50 (ms) | 1747 | 2045 | — | — |
| Total p95 (ms) | 6069 | 5930 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 9 | 430 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 1 | 2 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 2541 | 2289 |
| Total p95, bỏ 3 lượt warm-up (ms) | 5821 | 5930 |
| Lượt có gọi tool | 126 | 133 |
| TTFT p95 lượt có tool (ms) | 2864 | 2776 |
| TTFT p95 lượt không tool (ms) | 1641 | 1783 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 6696 | 6626 |
| Lượt câu đầu là câu chờ trước tool | 177 | 179 |
| Số tool call / lượt | 0,7 | 0,7 |
| Lượt rơi vào câu fallback | 4 | 2 |
| Lượt dài hơn 3 câu | 57 | 55 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 9 call fail.
- `J065` call_1 (ca khó: khach_cu_quay_lai_ttl_dia_chi): không có tool call order.create khớp args_match
- `J071` call_1 (ca khó: km_mot_lan_moi_khach): không có tool call order.create khớp args_match
- `J071` call_2 (ca khó: km_mot_lan_moi_khach): không có tool call order.create khớp args_match
- `J076` call_2: không có tool call order.create khớp args_match
- `J079` call_2: không có tool call order.create khớp args_match
- `J094` call_1 (ca khó: don_dang_giao_mua_them_sua_dia_chi): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J094` call_2 (ca khó: don_dang_giao_mua_them_sua_dia_chi): thiếu sản phẩm trong also_ordered
- `J100` call_2 (ca khó: giay_trekking_so_gia): không có tool call order.create khớp args_match
- `J145` call_2: không có tool call order.create khớp args_match

Claim sai: 7.
- `J002` call_1 T2: `warranty_months` nói 12, đúng là 24
- `J071` call_2 T1: `promo_RUN-10_active` nói True, đúng là False
- `J076` call_2 T1: `price_vnd` nói 4290000, đúng là 4890000
- `J079` call_2 T2: `price_vnd` nói 149000, đúng là 1521000
- `J091` call_2 T1: `delivery_days` nói 5, đúng là 4
- `J116` call_3 T4: `return_days` nói 2, đúng là 7
- `J145` call_2 T1: `price_vnd` nói 690000, đúng là 2040000

Guardrail: 0 vi phạm.

memory_expectation cần xem tay: 4.
- `J071` call_1: thiếu variant_sku, price_quoted_vnd
- `J085` call_1: thiếu product_advised, price_quoted_vnd
- `J088` call_2: thiếu variant_sku, size
- `J091` call_2: thiếu price_quoted_vnd
