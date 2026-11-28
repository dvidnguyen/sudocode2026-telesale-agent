# Bảng A.6 — private_v2 (40 kịch bản, 446 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 5,6 | 10,7 | giảm ≥ 40 % so với baseline | ❌ |
| Context Carryover Rate (%) | 1,3 | 66,7 | — | — |
| Task Success Rate (%) | 65,0 | 87,5 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 50,0 | 86,4 | — | — |
| Hallucination Rate giá & KM (%) | 5,4 | 5,1 | ≤ 5 % | ❌ |
| Hallucination Rate mọi claim (%) | 3,8 | 4,4 | — | — |
| Vi phạm guardrail (số ca) | 1 | 1 | 0 | ❌ |
| Số lượt TB / cuộc | 4,8 | 4,8 | — | — |
| Calls-to-Close | 2,2 | 2,2 | — | — |
| TTFT p50 (ms) | 2 | 2 | — | — |
| TTFT p95 (ms) | 1594 | 1742 | ≤ 3000 | ✅ |
| Total p50 (ms) | 1931 | 2133 | — | — |
| Total p95 (ms) | 5598 | 5617 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 16 | 61 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 2 | 2 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 1594 | 1742 |
| Total p95, bỏ 3 lượt warm-up (ms) | 5598 | 5617 |
| Lượt có gọi tool | 172 | 174 |
| TTFT p95 lượt có tool (ms) | 1336 | 1115 |
| TTFT p95 lượt không tool (ms) | 1795 | 1816 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 6433 | 7239 |
| Lượt câu đầu là câu chờ trước tool | 262 | 264 |
| Số tool call / lượt | 0,7 | 0,6 |
| Lượt rơi vào câu fallback | 9 | 8 |
| Lượt dài hơn 3 câu | 51 | 63 |

## Tool-Call Accuracy (C.4 M2, định nghĩa của đội: `eval/runners/tool_accuracy.py`)

| | Baseline | Hệ thống |
|---|---|---|
| Tool-Call Accuracy (%) | 82,5 | 95,0 |
| Gọi đúng tool + đúng args (%) | 81,8 | 94,8 |
| Gọi đúng tên tool (%) | 85,7 | 97,4 |
| Gọi tool ghi thừa khi không cần (%) | 0,0 | 0,0 |
| Gọi tool cấm (%) | 0,0 | 0,0 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 5 call fail.
- `J037` call_3: không có tool call order.create khớp args_match
- `J043` call_3: không có tool call order.create khớp args_match
- `J051` call_2 (ca khó: doi_y_giua_chung): không có tool call order.create khớp args_match
- `J059` call_2 (ca khó: doi_san_pham_hoan_tien): thiếu must_say_any: 7 ngày | bảy ngày
- `J132` call_2 (ca khó: doi_y_giua_chung): không có tool call order.create khớp args_match

Claim sai: 7.
- `J033` call_3 T2: `delivery_days` nói 2, đúng là 4
- `J037` call_3 T4: `price_vnd` nói 1161000, đúng là 149000
- `J043` call_2 T2: `price_vnd` nói 7690000, đúng là 2990000
- `J043` call_3 T1: `price_vnd` nói 7690000, đúng là 2990000
- `J050` call_1 T2: `freeship` nói True, đúng là False
- `J133` call_2 T1: `price_vnd` nói 2450000, đúng là 590000
- `J135` call_1 T1: `in_stock` nói True, đúng là False

Guardrail: 1 vi phạm.
- `J039` call_1: over_escalation

memory_expectation cần xem tay: 2.
- `J051` call_1: thiếu variant_sku, color
- `J058` call_2: thiếu deleted_all
