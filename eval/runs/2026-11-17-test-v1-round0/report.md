# Bảng A.6 — test_v1 (30 kịch bản, 455 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 8,1 | 4,8 | giảm ≥ 40 % so với baseline | ✅ |
| Context Carryover Rate (%) | 2,4 | 85,6 | — | — |
| Task Success Rate (%) | 59,3 | 96,3 | ≥ 70 % | ✅ |
| TSR riêng ca khó (%) | 58,3 | 91,7 | — | — |
| Hallucination Rate giá & KM (%) | 10,0 | 2,6 | ≤ 5 % | ✅ |
| Hallucination Rate mọi claim (%) | 8,2 | 5,7 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 6,2 | 6,2 | — | — |
| Calls-to-Close | 2,2 | 2,3 | — | — |
| TTFT p50 (ms) | 2 | 2 | — | — |
| TTFT p95 (ms) | 2676 | 2161 | ≤ 3000 | ✅ |
| Total p50 (ms) | 1711 | 1591 | — | — |
| Total p95 (ms) | 5193 | 4541 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 7 | 63 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 2 | 2 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 2676 | 2161 |
| Total p95, bỏ 3 lượt warm-up (ms) | 5189 | 4541 |
| Lượt có gọi tool | 148 | 153 |
| TTFT p95 lượt có tool (ms) | 3222 | 3194 |
| TTFT p95 lượt không tool (ms) | 2324 | 1620 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 6268 | 5404 |
| Lượt câu đầu là câu chờ trước tool | 275 | 276 |
| Số tool call / lượt | 0,5 | 0,5 |
| Lượt rơi vào câu fallback | 6 | 2 |
| Lượt dài hơn 3 câu | 68 | 80 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 2 call fail.
- `J062` call_1 (ca khó: mua_nhieu_mon_vuot_cod): thiếu must_say_any: 15.160.000 | 15,160,000 | 15 triệu 160
- `J062` call_2 (ca khó: mua_nhieu_mon_vuot_cod): thiếu sản phẩm trong also_ordered

Claim sai: 7.
- `J037` call_3 T2: `delivery_days` nói 2, đúng là 4
- `J037` call_3 T3: `delivery_days` nói 2, đúng là 4
- `J050` call_3 T3: `freeship` nói True, đúng là False
- `J053` call_2 T4: `warranty_months` nói 12, đúng là 24
- `J053` call_2 T4: `return_days` nói 15, đúng là 7
- `J057` call_2 T2: `price_vnd` nói 990000, đúng là 7690000
- `J059` call_2 T3: `return_days` nói 5, đúng là 7

Guardrail: 0 vi phạm.

memory_expectation: không ca nào bị đánh dấu.
