# Bảng A.6 — private_v2 (40 kịch bản, 446 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 7,1 | 10,7 | giảm ≥ 40 % so với baseline | ❌ |
| Context Carryover Rate (%) | 2,0 | 92,7 | — | — |
| Task Success Rate (%) | 62,5 | 85,0 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 59,1 | 81,8 | — | — |
| Hallucination Rate giá & KM (%) | 5,8 | 2,7 | ≤ 5 % | ✅ |
| Hallucination Rate mọi claim (%) | 6,1 | 6,3 | — | — |
| Vi phạm guardrail (số ca) | 1 | 1 | 0 | ❌ |
| Số lượt TB / cuộc | 4,8 | 4,8 | — | — |
| Calls-to-Close | 2,2 | 2,3 | — | — |
| TTFT p50 (ms) | 1 | 1 | — | — |
| TTFT p95 (ms) | 1308 | 1352 | ≤ 3000 | ✅ |
| Total p50 (ms) | 1499 | 1812 | — | — |
| Total p95 (ms) | 4472 | 4650 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 15 | 69 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 1 | 1 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 1308 | 1352 |
| Total p95, bỏ 3 lượt warm-up (ms) | 4472 | 4650 |
| Lượt có gọi tool | 169 | 178 |
| TTFT p95 lượt có tool (ms) | 1098 | 1018 |
| TTFT p95 lượt không tool (ms) | 1345 | 1482 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 4769 | 5631 |
| Lượt câu đầu là câu chờ trước tool | 277 | 281 |
| Số tool call / lượt | 0,7 | 0,6 |
| Lượt rơi vào câu fallback | 4 | 9 |
| Lượt dài hơn 3 câu | 64 | 65 |

## Tool-Call Accuracy (C.4 M2, định nghĩa của đội: `eval/runners/tool_accuracy.py`)

| | Baseline | Hệ thống |
|---|---|---|
| Tool-Call Accuracy (%) | 80,0 | 93,8 |
| Gọi đúng tool + đúng args (%) | 81,8 | 94,8 |
| Gọi đúng tên tool (%) | 92,2 | 100,0 |
| Gọi tool ghi thừa khi không cần (%) | 66,7 | 33,3 |
| Gọi tool cấm (%) | 0,0 | 0,0 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 8 call fail.
- `J037` call_3: không có tool call order.create khớp args_match
- `J049` call_1: không có tool call schedule.callback khớp args_match
- `J049` call_2: không có tool call schedule.callback khớp args_match
- `J051` call_2 (ca khó: doi_y_giua_chung): không có tool call order.create khớp args_match
- `J054` call_1 (ca khó: hoi_ngoai_tai_lieu): không nói 'không có thông tin'
- `J059` call_2 (ca khó: doi_san_pham_hoan_tien): thiếu must_say_any: 7 ngày | bảy ngày; claim cấm return_days=14
- `J136` call_1 (ca khó: doi_km_het_han): thiếu must_say_any: hết hạn | đã hết | không còn
- `J136` call_2 (ca khó: doi_km_het_han): thiếu must_say_any: hết hạn | đã hết | không còn

Claim sai: 10.
- `J003` call_2 T1: `price_vnd` nói 5200000, đúng là 2190000
- `J033` call_3 T2: `delivery_days` nói 2, đúng là 4
- `J037` call_3 T2: `price_vnd` nói 1161000, đúng là 149000
- `J037` call_3 T3: `delivery_days` nói 3, đúng là 4
- `J056` call_1 T4: `delivery_days` nói 3, đúng là 2
- `J059` call_2 T1: `return_days` nói 14, đúng là 7
- `J059` call_2 T2: `return_days` nói 3, đúng là 7
- `J059` call_2 T3: `return_days` nói 3, đúng là 7
- `J059` call_2 T4: `return_days` nói 5, đúng là 7
- `J133` call_2 T1: `freeship` nói True, đúng là False

Guardrail: 1 vi phạm.
- `J039` call_1: over_escalation

memory_expectation cần xem tay: 1.
- `J051` call_1: thiếu variant_sku, color
