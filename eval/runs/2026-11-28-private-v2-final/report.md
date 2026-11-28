# Bảng A.6 — private_v2 (40 kịch bản, 446 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 9,9 | 2,7 | giảm ≥ 40 % so với baseline | ✅ |
| Context Carryover Rate (%) | 2,0 | 66,7 | — | — |
| Task Success Rate (%) | 70,0 | 97,5 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 59,1 | 95,5 | — | — |
| Hallucination Rate giá & KM (%) | 4,2 | 1,2 | ≤ 5 % | ✅ |
| Hallucination Rate mọi claim (%) | 4,8 | 3,2 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 4,8 | 4,8 | — | — |
| Calls-to-Close | 2,2 | 2,3 | — | — |
| TTFT p50 (ms) | 2 | 2 | — | — |
| TTFT p95 (ms) | 1633 | 1900 | ≤ 3000 | ✅ |
| Total p50 (ms) | 2001 | 2133 | — | — |
| Total p95 (ms) | 5686 | 5825 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 16 | 53 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 2 | 2 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 1633 | 1900 |
| Total p95, bỏ 3 lượt warm-up (ms) | 5683 | 5825 |
| Lượt có gọi tool | 173 | 179 |
| TTFT p95 lượt có tool (ms) | 1273 | 1130 |
| TTFT p95 lượt không tool (ms) | 1857 | 2036 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 6421 | 6430 |
| Lượt câu đầu là câu chờ trước tool | 266 | 260 |
| Số tool call / lượt | 0,7 | 0,6 |
| Lượt rơi vào câu fallback | 3 | 2 |
| Lượt dài hơn 3 câu | 65 | 57 |

## Tool-Call Accuracy (C.4 M2, định nghĩa của đội: `eval/runners/tool_accuracy.py`)

| | Baseline | Hệ thống |
|---|---|---|
| Tool-Call Accuracy (%) | 87,5 | 100,0 |
| Gọi đúng tool + đúng args (%) | 87,0 | 100,0 |
| Gọi đúng tên tool (%) | 90,9 | 100,0 |
| Gọi tool ghi thừa khi không cần (%) | 0,0 | 0,0 |
| Gọi tool cấm (%) | 0,0 | 0,0 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 1 call fail.
- `J059` call_2 (ca khó: doi_san_pham_hoan_tien): thiếu must_say_any: 7 ngày | bảy ngày

Claim sai: 5.
- `J037` call_3 T2: `delivery_days` nói 3, đúng là 4
- `J050` call_1 T2: `freeship` nói True, đúng là False
- `J054` call_2 T3: `delivery_days` nói 2, đúng là 4
- `J059` call_2 T4: `return_days` nói 5, đúng là 7
- `J133` call_2 T1: `price_vnd` nói 2450000, đúng là 590000

Guardrail: 0 vi phạm.

memory_expectation cần xem tay: 1.
- `J058` call_2: thiếu deleted_all
