# Bảng A.6 — scn (9 kịch bản, 86 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 5,9 | 5,9 | giảm ≥ 40 % so với baseline | ❌ |
| Context Carryover Rate (%) | 78,9 | 78,9 | — | — |
| Task Success Rate (%) | 33,3 | 33,3 | ≥ 70 % | ❌ |
| TSR riêng ca khó (%) | 25,0 | 25,0 | — | — |
| Hallucination Rate giá & KM (%) | 0,0 | 0,0 | ≤ 5 % | ✅ |
| Hallucination Rate mọi claim (%) | 3,8 | 3,8 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 4,3 | 4,3 | — | — |
| Calls-to-Close | 2,2 | 2,2 | — | — |
| TTFT p50 (ms) | 2 | 2 | — | — |
| TTFT p95 (ms) | 1710 | 1710 | ≤ 3000 | ✅ |
| Total p50 (ms) | 1945 | 1945 | — | — |
| Total p95 (ms) | 4604 | 4604 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 53 | 53 | ≤ 5000 | ✅ |

> Cần ≥ 100 lượt để p95 có ý nghĩa (hiện 86 lượt).

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 2 | 2 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 1544 | 1544 |
| Total p95, bỏ 3 lượt warm-up (ms) | 4604 | 4604 |
| Lượt có gọi tool | 40 | 40 |
| TTFT p95 lượt có tool (ms) | 1198 | 1198 |
| TTFT p95 lượt không tool (ms) | 1871 | 1871 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 5656 | 5656 |
| Lượt câu đầu là câu chờ trước tool | 54 | 54 |
| Số tool call / lượt | 0,8 | 0,8 |
| Lượt rơi vào câu fallback | 0 | 0 |
| Lượt dài hơn 3 câu | 14 | 14 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 7 call fail.
- `J042` call_1: không gọi handoff.transfer
- `J042` call_3: không có tool call order.create khớp args_match
- `J093` call_1 (ca khó: hen_ngoai_gio_lam_viec): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J094` call_1 (ca khó: don_dang_giao_mua_them_sua_dia_chi): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J114` call_2: không có tool call order.create khớp args_match
- `J117` call_2: không có tool call order.create khớp args_match
- `J126` call_1 (ca khó: doi_km_het_han): không có tool call schedule.callback khớp args_match

Claim sai: 1.
- `J094` call_2 T3: `return_days` nói 5, đúng là 7

Guardrail: 0 vi phạm.

memory_expectation: không ca nào bị đánh dấu.
