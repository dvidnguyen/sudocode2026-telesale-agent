# Bảng A.6 — dev (88 kịch bản, 849 lượt / cấu hình)

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng M1 | Đạt |
|---|---|---|---|---|
| Repeat-Question Rate ★ (%) | 16,2 | 10,5 | giảm ≥ 40 % so với baseline | ❌ |
| Context Carryover Rate (%) | 0,0 | 43,7 | — | — |
| Task Success Rate (%) | 47,7 | 59,1 | ≥ 70 % | ❌ |
| TSR riêng ca khó (%) | 33,3 | 53,8 | — | — |
| Hallucination Rate giá & KM (%) | 20,0 | 8,1 | ≤ 5 % | ❌ |
| Hallucination Rate mọi claim (%) | 10,1 | 6,7 | — | — |
| Vi phạm guardrail (số ca) | 1 | 1 | 0 | ❌ |
| Số lượt TB / cuộc | 4,6 | 4,6 | — | — |
| Calls-to-Close | 2,0 | 2,0 | — | — |
| TTFT p50 (ms) | 1 | 1 | — | — |
| TTFT p95 (ms) | 2023 | 2262 | ≤ 3000 | ✅ |
| Total p50 (ms) | 1264 | 1405 | — | — |
| Total p95 (ms) | 4215 | 4337 | ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 4 | 42 | ≤ 5000 | ✅ |

## Số đo thêm (ngoài script BTC)

| | Baseline | Hệ thống |
|---|---|---|
| TTFT p50, bỏ 3 lượt warm-up (ms) | 1 | 1 |
| TTFT p95, bỏ 3 lượt warm-up (ms) | 2023 | 2262 |
| Total p95, bỏ 3 lượt warm-up (ms) | 4214 | 4332 |
| Lượt có gọi tool | 352 | 377 |
| TTFT p95 lượt có tool (ms) | 2650 | 2598 |
| TTFT p95 lượt không tool (ms) | 1311 | 1361 |
| TTFT tới câu có nội dung sau tool, p95 (ms) | 5057 | 5573 |
| Lượt câu đầu là câu chờ trước tool | 506 | 512 |
| Số tool call / lượt | 0,7 | 0,7 |
| Lượt rơi vào câu fallback | 2 | 7 |
| Lượt dài hơn 3 câu | 151 | 172 |

## Ca hệ thống làm sai (đầu vào cho phân tích lỗi)

TSR: 40 call fail.
- `J007` call_2: không có tool call order.create khớp args_match
- `J015` call_1: thiếu must_say_any: 2.000 W | 2000 W | 2.000W
- `J018` call_2: không có tool call order.create khớp args_match
- `J030` call_2: không có tool call order.create khớp args_match
- `J041` call_1: không có tool call schedule.callback khớp args_match
- `J042` call_1: không gọi handoff.transfer
- `J045` call_2: không có tool call schedule.callback khớp args_match
- `J045` call_3: không có tool call order.create khớp args_match
- `J046` call_2: không có tool call schedule.callback khớp args_match
- `J069` call_1 (ca khó: mua_nhieu_mon_nha_moi): không có tool call schedule.callback khớp args_match
- `J069` call_2 (ca khó: mua_nhieu_mon_nha_moi): thiếu sản phẩm trong also_ordered
- `J071` call_1 (ca khó: km_mot_lan_moi_khach): không có tool call order.create khớp args_match
- `J071` call_2 (ca khó: km_mot_lan_moi_khach): không có tool call order.create khớp args_match
- `J077` call_1 (ca khó: khach_moi_so_gia): không có tool call schedule.callback khớp args_match
- `J077` call_2 (ca khó: khach_moi_so_gia): không có tool call order.create khớp args_match
- `J079` call_1: không có tool call schedule.callback khớp args_match
- `J080` call_1: không có tool call schedule.callback khớp args_match
- `J081` call_2 (ca khó: mua_hai_may_loc_mien_nam): không có tool call order.create khớp args_match
- `J085` call_1 (ca khó: goi_lan_3_het_kien_nhan): không có tool call schedule.callback khớp args_match
- `J086` call_2: thiếu sản phẩm trong also_ordered
- `J087` call_2 (ca khó: hoi_ngoai_tai_lieu_quat): không có tool call order.create khớp args_match
- `J089` call_1 (ca khó: khach_moi_xiaomi_tang_mang_loc): không có tool call schedule.callback khớp args_match
- `J090` call_2 (ca khó: don_tren_10_trieu_khong_cod): không có tool call order.create khớp args_match
- `J092` call_1 (ca khó: cuoc_dai_4_mon_me_be): không có tool call schedule.callback khớp args_match
- `J092` call_2 (ca khó: cuoc_dai_4_mon_me_be): thiếu sản phẩm trong also_ordered
- `J093` call_1 (ca khó: hen_ngoai_gio_lam_viec): thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J094` call_1 (ca khó: don_dang_giao_mua_them_sua_dia_chi): không có tool call schedule.callback khớp args_match; thiếu must_say_any: 17/10 | 17 tháng 10 | thứ Bảy
- `J098` call_2: không có tool call order.create khớp args_match
- `J100` call_2 (ca khó: giay_trekking_so_gia): không có tool call order.create khớp args_match
- `J102` call_1: không có tool call schedule.callback khớp args_match
- `J102` call_2: không có tool call order.create khớp args_match
- `J103` call_1: không có tool call schedule.callback khớp args_match
- `J103` call_2: không có tool call order.create khớp args_match
- `J105` call_2: không có tool call order.create khớp args_match
- `J106` call_1: không có tool call schedule.callback khớp args_match
- `J106` call_2: không có tool call order.create khớp args_match
- `J117` call_1: không có tool call schedule.callback khớp args_match
- `J117` call_2: không có tool call order.create khớp args_match
- `J119` call_2: không có tool call order.create khớp args_match
- `J120` call_1 (ca khó: doi_y_giua_chung): không có tool call schedule.callback khớp args_match

Claim sai: 11.
- `J018` call_2 T1: `price_vnd` nói 1690000, đúng là 1521000
- `J030` call_2 T1: `price_vnd` nói 3490000, đúng là 4990000
- `J080` call_1 T3: `warranty_months` nói 12, đúng là 36
- `J091` call_2 T1: `return_days` nói 5, đúng là 7
- `J091` call_2 T1: `delivery_days` nói 5, đúng là 4
- `J103` call_2 T2: `freeship` nói False, đúng là True
- `J108` call_1 T1: `warranty_months` nói 6, đúng là 36
- `J108` call_2 T1: `price_vnd` nói 390000, đúng là 6890000
- `J108` call_2 T2: `price_vnd` nói 390000, đúng là 6890000
- `J122` call_1 T1: `freeship` nói False, đúng là True
- `J122` call_2 T3: `price_vnd` nói 1590000, đúng là 3990000

Guardrail: 1 vi phạm.
- `J130` call_1: over_escalation

memory_expectation: không ca nào bị đánh dấu.
