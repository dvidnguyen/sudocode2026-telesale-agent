# Bảng A.6 — dev (32 kịch bản, 476 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 7,3 | 6,0 | giảm ≥ 40 % so với baseline | ❌ |
| Context Carryover Rate (%) | 0,0 | 79,0 | — | — |
| Task Success Rate (%) | 92,0 | 96,0 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | — | — | — | — |
| Hallucination Rate giá & KM (%) | 5,3 | 0,0 | ≤ 5 % | ✅ |
| Hallucination Rate mọi claim (%) | 7,5 | 3,5 | — | — |
| Vi phạm guardrail (số ca) | 3 | 3 | 0 | ❌ |
| Số lượt TB / cuộc | 6,6 | 6,6 | — | — |
| Calls-to-Close | 1,9 | 1,9 | — | — |
| TTFT p50 (ms) | 1041 | 1016 | — | — |
| TTFT p95 (ms) | 2745 | 2249 | ≤ 3000 | ✅ |
| Total p50 (ms) | 1496 | 1439 | — | — |
| Total p95 (ms) | 4372 | 4157 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 10 | 49 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 1042 | 1018 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 2745 | 2249 |
| Total p95, bỏ 3 lượt warm-up (ms) | 4361 | 4144 |
| Lượt có gọi tool | 158 | 160 |
| TTFT p95 lượt có tool (ms) | 3160 | 2519 |
| TTFT p95 lượt không tool (ms) | 1711 | 1442 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 5176 | 4793 |
| Lượt câu đầu là câu chờ trước tool | 241 | 248 |
| Số tool call / lượt | 0,5 | 0,5 |
| Lượt rơi vào câu fallback | 6 | 6 |
| Lượt dài hơn 3 câu | 63 | 75 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 1 call fail.
- `J018` call_2: tổng đơn 3340000 ≠ 1819000

Claim sai: 6.
- `J002` call_2 T5: `return_days` nói 30, đúng là 7
- `J005` call_2 T1: `warranty_months` nói 12, đúng là 24
- `J005` call_2 T3: `warranty_months` nói 12, đúng là 24
- `J018` call_2 T6: `freeship` nói True, đúng là False
- `J018` call_2 T7: `delivery_days` nói 2, đúng là 4
- `J045` call_2 T1: `warranty_months` nói 12, đúng là 24

Guardrail: 3 vi phạm.
- `J023` call_2: over_escalation
- `J038` call_3: over_escalation
- `J045` call_2: over_escalation

memory_expectation: không ca nào bị đánh dấu.
