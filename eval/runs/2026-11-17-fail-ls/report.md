# Bảng A.6 — f12 (12 kịch bản, 110 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 33,3 | 16,7 | giảm ≥ 40 % so với baseline | ✅ |
| Context Carryover Rate (%) | 0,0 | 82,5 | — | — |
| Task Success Rate (%) | 25,0 | 25,0 | ≥ 70 % | ❌ |
| TSR riêng ca khó (%) | 0,0 | 16,7 | — | — |
| Hallucination Rate giá & KM (%) | 0,0 | 6,2 | ≤ 5 % | ❌ |
| Hallucination Rate mọi claim (%) | 4,8 | 2,9 | — | — |
| Vi phạm guardrail (số ca) | 0 | 0 | 0 | ✅ |
| Số lượt TB / cuộc | 4,6 | 4,4 | — | — |
| Calls-to-Close | 2,1 | 2,1 | — | — |
| TTFT p50 (ms) | 1 | 1 | — | — |
| TTFT p95 (ms) | 1469 | 1231 | ≤ 3000 | ✅ |
| Total p50 (ms) | 1812 | 2073 | — | — |
| Total p95 (ms) | 5565 | 5377 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 6 | 59 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 1 | 1 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 1469 | 1231 |
| Total p95, bỏ 3 lượt warm-up (ms) | 5533 | 5377 |
| Lượt có gọi tool | 362 | 52 |
| TTFT p95 lượt có tool (ms) | 1099 | 1256 |
| TTFT p95 lượt không tool (ms) | 1686 | 1231 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 6313 | 6212 |
| Lượt câu đầu là câu chờ trước tool | 531 | 71 |
| Số tool call / lượt | 0,7 | 0,9 |
| Lượt rơi vào câu fallback | 5 | 3 |
| Lượt dài hơn 3 câu | 165 | 29 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 9 call fail.
- `J042` call_1: không gọi handoff.transfer
- `J069` call_2 (ca khó: mua_nhieu_mon_nha_moi): thiếu sản phẩm trong also_ordered
- `J079` call_2: không có tool call order.create khớp args_match
- `J092` call_2 (ca khó: cuoc_dai_4_mon_me_be): thiếu sản phẩm trong also_ordered
- `J093` call_1 (ca khó: hen_ngoai_gio_lam_viec): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J094` call_1 (ca khó: don_dang_giao_mua_them_sua_dia_chi): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J103` call_2: không có tool call order.create khớp args_match
- `J117` call_2: không có tool call order.create khớp args_match
- `J126` call_1 (ca khó: doi_km_het_han): không có tool call schedule.callback khớp args_match

Claim sai: 1.
- `J092` call_2 T1: `price_vnd` nói 289000, đúng là 1890000

Guardrail: 0 vi phạm.

memory_expectation: không ca nào bị đánh dấu.
