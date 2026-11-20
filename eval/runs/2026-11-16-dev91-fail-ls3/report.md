# Bảng A.6 — f8 (8 kịch bản, 77 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 28,6 | 8,3 | giảm ≥ 40 % so với baseline | ✅ |
| Context Carryover Rate (%) | 0,0 | 80,0 | — | — |
| Task Success Rate (%) | 12,5 | 0,0 | ≥ 70 % | ❌ |
| TSR riêng ca khó (%) | 25,0 | 0,0 | — | — |
| Hallucination Rate giá & KM (%) | 0,0 | 8,3 | ≤ 5 % | ❌ |
| Hallucination Rate mọi claim (%) | 5,9 | 3,6 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 4,6 | 4,5 | — | — |
| Calls-to-Close | 1,9 | 1,9 | — | — |
| TTFT p50 (ms) | 2 | 3 | — | — |
| TTFT p95 (ms) | 3644 | 3502 | ≤ 3000 | ❌ |
| Total p50 (ms) | 2420 | 2729 | — | — |
| Total p95 (ms) | 7307 | 7346 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 8 | 72 | ≤ 5000 | ✅ |

> Cần ≥ 100 lượt để p95 có ý nghĩa (hiện 77 lượt).

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 2 | 3 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 3644 | 3502 |
| Total p95, bỏ 3 lượt warm-up (ms) | 7299 | 6354 |
| Lượt có gọi tool | 372 | 38 |
| TTFT p95 lượt có tool (ms) | 4189 | 4211 |
| TTFT p95 lượt không tool (ms) | 2737 | 2110 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 8203 | 7966 |
| Lượt câu đầu là câu chờ trước tool | 505 | 46 |
| Số tool call / lượt | 0,7 | 0,8 |
| Lượt rơi vào câu fallback | 6 | 0 |
| Lượt dài hơn 3 câu | 165 | 14 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 8 call fail.
- `J018` call_2: không có tool call order.create khớp args_match
- `J042` call_1: không gọi handoff.transfer
- `J073` call_2 (ca khó: tra_hang_hoan_tien): không có tool call order.update khớp args_match
- `J093` call_1 (ca khó: hen_ngoai_gio_lam_viec): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J094` call_1 (ca khó: don_dang_giao_mua_them_sua_dia_chi): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J117` call_2: không có tool call order.create khớp args_match
- `J126` call_1 (ca khó: doi_km_het_han): không có tool call schedule.callback khớp args_match
- `J143` call_2: thiếu sản phẩm trong also_ordered

Claim sai: 1.
- `J018` call_2 T1: `price_vnd` nói 1690000, đúng là 1521000

Guardrail: 0 vi phạm.

memory_expectation: không ca nào bị đánh dấu.
