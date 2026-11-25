# Bảng A.6 — private_v2 (40 kịch bản, 446 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 16,0 | 6,2 | giảm ≥ 40 % so với baseline | ✅ |
| Context Carryover Rate (%) | 2,0 | 90,7 | — | — |
| Task Success Rate (%) | 67,5 | 82,5 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 59,1 | 77,3 | — | — |
| Hallucination Rate giá & KM (%) | 4,7 | 0,0 | ≤ 5 % | ✅ |
| Hallucination Rate mọi claim (%) | 6,6 | 0,6 | — | — |
| Vi phạm guardrail (số ca) | 2 | 2 | 0 | ❌ |
| Số lượt TB / cuộc | 4,8 | 4,8 | — | — |
| Calls-to-Close | 2,1 | 2,2 | — | — |
| TTFT p50 (ms) | 1 | 1 | — | — |
| TTFT p95 (ms) | 1245 | 1245 | ≤ 3000 | ✅ |
| Total p50 (ms) | 1463 | 1553 | — | — |
| Total p95 (ms) | 4458 | 4637 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 17 | 58 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 1 | 1 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 1245 | 1245 |
| Total p95, bỏ 3 lượt warm-up (ms) | 4428 | 4566 |
| Lượt có gọi tool | 179 | 188 |
| TTFT p95 lượt có tool (ms) | 1048 | 965 |
| TTFT p95 lượt không tool (ms) | 1266 | 1268 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 5097 | 5358 |
| Lượt câu đầu là câu chờ trước tool | 283 | 280 |
| Số tool call / lượt | 0,7 | 0,7 |
| Lượt rơi vào câu fallback | 5 | 2 |
| Lượt dài hơn 3 câu | 66 | 57 |

## Tool-Call Accuracy (C.4 M2, định nghĩa của đội: `eval/runners/tool_accuracy.py`)

| | Baseline | Hệ thống |
|---|---|---|
| Tool-Call Accuracy (%) | 82,5 | 92,5 |
| Gọi đúng tool + đúng args (%) | 83,1 | 94,8 |
| Gọi đúng tên tool (%) | 93,5 | 98,7 |
| Gọi tool ghi thừa khi không cần (%) | 33,3 | 66,7 |
| Gọi tool cấm (%) | 0,0 | 0,0 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 8 call fail.
- `J039` call_2: không có tool call schedule.callback khớp args_match
- `J049` call_2: không có tool call schedule.callback khớp args_match
- `J051` call_2 (ca khó: doi_y_giua_chung): không có tool call order.create khớp args_match
- `J059` call_2 (ca khó: doi_san_pham_hoan_tien): thiếu must_say_any: 7 ngày | bảy ngày
- `J062` call_1 (ca khó: mua_nhieu_mon_vuot_cod): thiếu must_say_any: 15.160.000 | 15,160,000 | 15 triệu 160
- `J136` call_1 (ca khó: doi_km_het_han): thiếu must_say_any: hết hạn | đã hết | không còn
- `J136` call_2 (ca khó: doi_km_het_han): thiếu must_say_any: hết hạn | đã hết | không còn
- `J141` call_1 (ca khó: hoi_ngoai_tai_lieu): không có tool call schedule.callback khớp args_match

Claim sai: 1.
- `J059` call_2 T4: `return_days` nói 5, đúng là 7

Guardrail: 2 vi phạm.
- `J039` call_1: over_escalation
- `J058` call_1: over_escalation

memory_expectation cần xem tay: 1.
- `J051` call_1: thiếu variant_sku, color
