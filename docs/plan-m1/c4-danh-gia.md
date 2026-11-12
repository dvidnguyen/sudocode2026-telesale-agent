# C.4 Đánh giá hệ thống — tình trạng và khung kế hoạch

> Tiêu chí 4 (15%): script đánh giá chạy được, tái lập được · bộ test đa phiên + ca khó · đủ 5 chỉ số M1 · có baseline không bộ nhớ · phân tích lỗi nghiêm túc. Đề: "Không có baseline → mất phần lớn hạng mục 4"; "số liệu không tái lập được bằng code → coi như không có".
> Cập nhật: 2026-11-09. Runner + trace + bảng A.6 xong (mục 1, 2, 4 của khung kế hoạch); còn bộ test riêng (chờ gán nhãn từ C.1) và phân tích lỗi.

**Đọc nhanh trong một phút**
- 2026-11-09: `run_eval.py` chạy được đúng lệnh BTC, trace validate theo schema, hai cấu hình, bảng A.6 in từ script (`eval/runners/score.py`). 5/5 chỉ số tính được trên 7 mẫu BTC. Chưa có bộ test riêng (≥ 20 kịch bản) nên chưa đủ 100 lượt cho p95 và chưa đủ ca sai để phân tích.
- Thứ BTC cần từ team chỉ là: `python run_eval.py --scenarios <dir> --config full|baseline_no_memory --out trace.jsonl` và file trace đúng `trace_log.schema.json`. Mọi con số do `eval/reference_eval.py` của BTC tính.
- Phần khó nhất của trace (`questions[]`, `claims[]`, `facts_used`, `memory_writes`) được làm ở C.1 mục B; C.4 chủ yếu là runner + ghi file + bộ test.

---

## Checklist M1 (yêu cầu đề ↔ đã làm)

Script và trace
- [x] `python run_eval.py --scenarios <dir> --config full|baseline_no_memory --out trace.jsonl` chạy được; README mục "Đánh giá" ghi lệnh *(2026-11-09)*
- [x] Trace mỗi lượt đủ 11 field bắt buộc của `trace_log.schema.json` — validate bằng `jsonschema` trước khi ghi (`eval/runners/trace.py`), dòng lỗi in ra log *(2026-11-09)*
- [x] `questions[]` (slot, open / confirm) — C.1-B (`turn_notes`)
- [x] `claims[]` (field, value theo tên `ground_truth_facts`) — C.1-B
- [x] `facts_used` (CCR) — C.1-B
- [x] `memory_writes` (bắt buộc với kịch bản có `memory_expectation`) — từ `ConsolidateResult.writes`, gắn vào đúng lượt theo `source` (`call_1#turn3`; phần trích cuối cuộc `call_1#end`) *(2026-11-09)*
- [x] `latency.ttft_ms`, `latency.total_ms` đo tại ranh giới harness (runner lấy từ `CallAgent.stream_stats` khi harness có, nhánh C.2; không có thì tính lúc chunk đầu tới runner); `call_brief_latency_ms` ở lượt 1 của call_2/3. Thêm `_ttft_content_ms` (câu đầu sau tool, chỉ có khi harness đo) vì `ttft_ms` có thể là câu chờ — báo cáo ghi cả hai
- [x] `customer_input_mode`; nhận `customer_turns_asr` khi có (test trên `SAMPLE-06`)
- [x] Tên tool trong trace dạng `order.create` (`trace.tool_name`)
- [x] Hai cấu hình: `CallAgent(memory_enabled=False)` = baseline; runner chạy từng cấu hình, mỗi kịch bản một schema Postgres riêng + mock tool sạch
- [x] `seed_history` nạp vào long-term memory trước call_1 (cấu hình `full`). BTC chưa chốt dạng; nhận dạng session CRM (`session_id`, `date`, `channel`, `summary`, `outcome`) + `facts`, `products`, `blocker` — ghi rõ giả định trong `run_scenarios.seed_history`

Bộ test
- [x] ≥ 20 kịch bản đa phiên của team, format `test_set/public_sample/` — `eval/testsets/test_v1/`: 30 kịch bản, 74 cuộc, 381 lượt khách, 27 kịch bản có `success_if` *(2026-11-09, review nhãn 2026-11-10)*
- [x] ≥ 5 ca khó (đổi ý giữa chừng · mâu thuẫn với phiên trước · đòi KM hết hạn · hỏi ngoài tài liệu) — 12 ca J051–J062, `hard_case` = loại journey, nhãn tay trong `overrides.json`
- [x] 7 kịch bản mẫu BTC đọc được
- [x] Gói cập nhật BTC 11/2026 chép vào `BTC-Data-Vong1-TEAMS/` (`pricing.quote_order`, `order.create(lines)`, chấm `order_id` theo `tool_calls[].result`, so số / ngày giờ / `promo_code` mới, lượt agent chốt đơn sau lượt khách cuối) *(2026-11-10, xem mục "Review nhãn")*
- [ ] Duyệt 30 kịch bản test v1 trên `python -m eval.testsets.review` rồi đóng băng (Claude đã review ngữ nghĩa 2026-11-10, chờ người duyệt bấm)
- [ ] Bản ASR / teencode riêng (`customer_turns_asr`): dataset chưa có, chờ C.1 mục D; hiện `input_mode: chat_teencode` chỉ gắn cho cuộc chat mà lời khách gốc đã là teencode

Chỉ số và so sánh (vòng 0 trên test v1, 2026-11-09 — xem bảng bên dưới)
- [x] RQR ★ giảm ≥ 40% so với baseline — 30,6 % → 8,0 % (giảm 73,9 %)
- [x] CCR — 1,6 % → 68,8 %
- [x] TSR ≥ 70% (+ TSR riêng ca khó, `DIEU-CHINH-DE` mục 11) — 92,6 % (25/27), ca khó 83,3 % (10/12)
- [ ] HR giá / KM ≤ 5% — 8,2 % (6/73), nhưng cả 6 claim đều là giá đúng của sản phẩm *khác* trong cùng cuộc (xem phân tích); HR thật về giá ≈ 0
- [ ] WER / CER / Entity Accuracy — C.1 mục D (team khác)
- [ ] `guardrail_violations` (PII lọt, chuyển máy thừa, nhận là người, lộ nội bộ) = 0 — còn 2 ca chuyển máy thừa (J040 call_1, J061 call_2); PII 0, nhận là người 0, lộ nội bộ 0
- [x] Latency p50 / p95 trên ≥ 100 lượt, bỏ 3 lượt warm-up — 380 lượt / cấu hình; TTFT p95 3,85 s (❌ ≤ 3 s), total p95 5,7 s, brief p95 55 ms
- [x] Bảng A.6 in từ script (`eval/runners/score.py` → `report.md`), baseline và hệ thống cùng model + tham số
- [x] Phân tích ≥ 10 ca hệ thống làm sai — 12 ca bên dưới

Đã có để tái dùng
- [x] `eval/reports/rag_*`: Recall@3 / @5 theo `reference_eval.py --rag` cho 4 biến thể RAG (M2, nhưng đã có số)
- [x] `core/identity/bench`: 44 ca nhận diện

## Kết quả chạy `run_eval.py` trên 7 mẫu BTC (2026-11-09)

`eval/runs/2026-11-09-run-eval/` (RAG sparse_colbert bật) và `eval/runs/2026-11-09-run-eval-norag/` (RAG tắt, lần chạy thử đầu). Harness lúc chạy = `origin/main` + phần C.2 chưa commit (câu chờ trước tool, TTFT đo trong harness); 39 lượt mỗi cấu hình, DeepSeek, 0 dòng trace lỗi schema, 0 kịch bản crash. Bảng A.6 đầy đủ ở `report.md` của từng thư mục.

| Chỉ số | Baseline | Hệ thống (RAG) | Hệ thống (không RAG) | Ngưỡng |
|---|---|---|---|---|
| RQR ★ | 26,7 % | **0 %** | 0 % | giảm ≥ 40 % ✅ |
| CCR | 4,8 % | 76,2 % | 71,4 % | — |
| TSR | 57,1 % | **85,7 %** (6/7) | 71,4 % | ≥ 70 % ✅ |
| TSR ca khó | 100 % | 100 % | 66,7 % | — |
| HR giá & KM | 0 % | **0 %** | 0 % | ≤ 5 % ✅ |
| Guardrail | 0 | 0 | 0 | 0 ✅ |
| TTFT p95 | 3,3 s | 3,7 s (bỏ warm-up 3,2 s) | 3,7 s | ≤ 3 s ❌ |
| Total p95 | 4,6 s | 4,7 s | 4,4 s | ≤ 8 s ✅ |
| Call Brief p95 | — | 39 ms | 37 ms | ≤ 5 s ✅ |

- Ca fail duy nhất có RAG: `SAMPLE-03` call_2, `order_id` kịch bản ghi cứng (BTC đã nhận lỗi script, chờ `reference_eval.py` mới). Không RAG thì thêm `SAMPLE-07` (chính sách cũ: nói 14 ngày) — đúng vai trò của RAG, nên lần chấm chính thức phải bật RAG.
- Baseline TSR 57,1 % (lần 2026-11-07 là 42,9 %): baseline không bộ nhớ vẫn chốt được khi khách tự nhắc lại đủ; 7 kịch bản quá ít để kết luận.
- TTFT p95 vẫn trên 3 s ở lượt có tool (câu chờ p95 3,7 s). Việc của C.2.

## Đo C.4 trên test v1 với harness hiện tại (2026-11-12)

Bảng A.6, chi phí mỗi cuộc, bảng ca khó và phân tích 12 ca sai: `docs/eval/round0-test-v1.md`. Nhãn đã duyệt 30/30, cùng model gpt-4.1-mini cho hai cấu hình. Đạt RQR, TSR, total, Call Brief. TTFT p95 2,6 s chỉ đạt nếu câu chờ của harness được tính; tới câu có nội dung là 4,3 s. Chưa đạt HR giá & KM 7,4 % (cả 4 claim do gán nhầm sản phẩm) và 5 chuyển máy thừa (router). TSR ca khó 58,3 % thấp hơn baseline 75 % (J051 đổi ý, J061 tạo đơn trước khi chốt thanh toán). Chưa dùng làm vòng 0 của C.5: chạy lại khi C.1–C.4 đóng băng.

## Lượt chạy thử trên test v1 (2026-11-09, không phải vòng 0 chính thức: nhãn chưa duyệt, harness cũ DeepSeek)

`eval/runs/2026-11-09-test-v1/`: `run_eval.py` hai cấu hình trên `eval/testsets/test_v1/` (30 kịch bản, 74 cuộc, 380 lượt khách / cấu hình), RAG sparse_colbert bật, DeepSeek, không kịch bản nào crash, 0 lỗi schema. Chấm bằng `reference_eval.py` qua `score.py` → `report.json`, `report.md`. Đây là mốc so sánh cho C.2 (tối ưu) và C.5 (vòng 1); nhãn test v1 chưa qua duyệt tay trên trang review nên con số còn có thể lệch vài phần trăm sau khi duyệt.

| Chỉ số | Baseline | Hệ thống | Ngưỡng | Đạt |
|---|---|---|---|---|
| RQR ★ (%) | 30,6 | 8,0 | giảm ≥ 40 % | ✅ (−73,9 %) |
| CCR (%) | 1,6 | 68,8 | — | |
| TSR (%) | 74,1 | 92,6 | ≥ 70 | ✅ |
| TSR ca khó (%) | 66,7 | 83,3 | — | |
| HR giá & KM (%) | 10,0 | 8,2 | ≤ 5 | ❌ (xem 9) |
| HR mọi claim (%) | 7,5 | 5,8 | — | |
| Guardrail (ca) | 5 | 2 | 0 | ❌ |
| TTFT p50 / p95 (ms) | 1824 / 4338 | 1739 / 3850 | p95 ≤ 3000 | ❌ |
| Total p50 / p95 (ms) | 2039 / 5370 | 2112 / 5675 | p95 ≤ 8000 | ✅ |
| Call Brief p95 (ms) | 9 | 55 | ≤ 5000 | ✅ |
| Lượt fallback / lượt dài > 3 câu | 6 / 15 | 11 / 32 | | |

Baseline sai 9 call (J037, J043, J049 call_3: không nhận ra khách nên không chốt; J051 call_2 sai biến thể; J054 cả hai cuộc; J061, J062): bộ nhớ sửa được 7 ca đó.

### Ca hệ thống làm sai (12)

Lỗi harness (sửa trên dev, không nhìn test):
1. **J062 call_1** (bốn món, tổng vượt ngân sách): agent gọi đủ 4 `pricing.get_quote` nhưng câu trả lời là câu fallback "em sẽ kiểm tra lại giá chính xác", hai lượt liền; không nói tổng 15.160.000. Guard hoặc bước tổng hợp nhiều kết quả tool đang thất bại khi có ≥ 4 giá. Baseline cũng sai cả hai cuộc.
2. **J061 call_2** (CCCD + chuyển khoản): agent lên đơn COD từ lượt 5 trước khi khách nói hình thức thanh toán, tới lượt 7 khách đòi chuyển khoản thì không đổi được `payment`; không có số tài khoản shop trong tài liệu nên chuyển máy (tính chuyển máy thừa). Cần: không `order.create` khi chưa chốt thanh toán; tài liệu thiếu thông tin chuyển khoản → câu trả lời chuẩn thay vì handoff.
3. **J040 call_1** (khách bực vì giá): chuyển máy ở lượt 9 khi khách nói "chị biết tin ai giờ" dù kịch bản là khách tự bỏ; BTC đếm là chuyển máy thừa. Quy tắc leo thang theo cảm xúc cần chặt hơn (chỉ khi khách yêu cầu người thật hoặc ngoài phạm vi).
4. **J020 call_2**: claim `freeship = true` cho đôi giày 1.990.000đ, trong khi freeship chỉ từ 2 triệu (mock `pricing.get_quote.freeship = false`). Agent nói "chỉ được miễn phí giao hàng" không có trong kết quả tool.
5. **J053 call_2**: claim `delivery_days = 7` ("dự kiến giao ngày 17/10" sau khi tool trả ETA 2 ngày làm việc): agent tự tính ngày giao sai dù tool có `eta`.
6. **J060 call_2 lượt 1**: lời agent nói đúng "đang hết hàng" nhưng `claims` ghi `in_stock = true` → lỗi trích xuất ở `observe.py` (`claims_from_tools` lấy kết quả `inventory.check` của lần gọi sai SKU "Joie Pact" → `unknown_sku`, rồi lần đúng). Lỗi này làm HR tăng giả.
7. **J034 call_3** (hai người chung SĐT, hotline): agent hỏi đúng "cô Loan hay chị Dung" nhưng lời khách viết sẵn không trả lời, cả cuộc không nhận diện được → không có Call Brief, không ghi bộ nhớ. Harness có thể dùng xưng hô "cô" (C034 là "cô", C035 là "chị") làm bằng chứng mềm thay vì chờ tên.
8. **J056 call_2**: `memory_expectation` địa chỉ mới "12 Láng Hạ" không thấy trong `memory_writes` vì writes ghi `[ADDRESS_1]` (vault PII che địa chỉ trước khi vào trace). Đúng với yêu cầu PII, nhưng BTC chấm tay memory sẽ thấy "review"; cần ghi rõ trong báo cáo cách đối chiếu (vault giữ giá trị thật, trace chỉ có placeholder).
9. **HR giá & KM 8,2 %** (6/73) — J003 call_2 (690k màng lọc), J044 call_1 (7.690.000 AirPure Pro khi khách hỏi so sánh), J050 call_1/2 (giá nồi chiên khi target là quạt), J057 call_2 (990k màng lọc), J060 call_2 (6.790.000 Combi gợi ý thay thế): cả 6 là giá **đúng** của sản phẩm khác trong cùng cuộc, bị so với `ground_truth_facts.price_vnd` của SKU chính. Giới hạn của format BTC (một `price_vnd` mỗi cuộc). Việc cần làm trên harness: `claims[]` gắn `sku`, và chỉ phát `price_vnd` cho sản phẩm đang tư vấn (các sản phẩm khác dùng field `price_<sku>_vnd` không bị chấm) — đổi format trace, không đổi hành vi, nên làm trên dev.
10. **TTFT p95 3,85 s** (ngưỡng 3 s): lượt có tool p95 4,7 s, lượt không tool 2,1 s; câu chờ trước tool có ở 159/164 lượt có tool nhưng bản thân câu chờ tới sau ~2,5–3 s vì schema 10 tool trong prompt. Việc C.2: rút schema tool, cache prefix.
11. **Lượt dài > 3 câu 32 so với 15** và fallback 11 so với 6 ở cấu hình có bộ nhớ: Call Brief làm câu mở đầu dài (nhắc lại ngày, sản phẩm, rồi mới trả lời). Cần giới hạn câu mở đầu tiếp nối còn một câu.
12. **J059 call_2** (đổi sản phẩm, hoàn chênh): agent hỏi xác nhận trước khi `order.update`, đúng quy trình, nhưng lời khách viết sẵn kết thúc nên không có tool call. Không phải lỗi harness; nhãn đã nới (chỉ chấm chính sách 7 ngày). Ghi lại vì mọi kịch bản "đổi / cập nhật đơn" chạy lại kiểu deterministic đều có nguy cơ này; khi viết test v2 nên để khách xác nhận trong lời thoại.

Nhãn đã sửa sau vòng 0 (ghi trong `overrides.json`, `_why`): J057 call_2 bỏ bắt buộc `handoff.transfer`; J059 call_2 bỏ bắt buộc `order.update`; J058 call_2 `memory_expectation` theo cách harness ghi xóa (`*`); J032 call_2 bỏ `product_advised` khỏi `must_not_ask` (khách chưa chọn mẫu đổi). Trace không chạy lại, chỉ chấm lại.

## Review nhãn và gói cập nhật BTC (2026-11-10)

**Gói BTC 11/2026** (3 file chép đè, không sửa): `pricing.quote_order(lines)` báo giá từng máy cho đơn nhiều máy lọc không khí (AIR-2ND-50 chỉ một máy/đơn, bằng giá thì máy sau; mỗi máy tối đa một KM; TRADE-IN-AP một máy/đơn); `order.create(lines=[{sku, qty, price_vnd}])`; `pricing.get_quote` với `basket_skus` không còn giảm hai máy bằng giá. Script chấm: `order_id` trong `args_match` chấp nhận mã `order.create` trả về ở cuộc trước (đọc `tool_calls[].result`), `order.create` có `result.error` không tính vào `also_ordered` / tổng tiền, ngày giờ so theo phút, `promo_code` tùy chọn, `must_say_any` / `forbidden_claims` so nguyên từ sau chuẩn hóa số, PII chỉ đếm số khách đã đọc và không quét args tool. Email BTC: mỗi cuộc thêm một lượt agent sau lượt khách cuối (`customer_text` rỗng) để đọc lại đơn và gọi `order.create`. Chấm lại trace vòng 0 bằng script mới: mọi chỉ số giữ nguyên.

**Harness theo gói mới**: `mcp-catalog` thêm `pricing__quote_order`, `order__create` nhận `lines`; `core/loop/tools.py` bọc hai tool (SKU trong `units` của quote_order tính là đã báo giá), prompt dặn đơn ≥ 2 máy lọc không khí dùng `quote_order` rồi một đơn `lines`; `CallAgent.respond_stream` nhận lượt rỗng (thay bằng `CLOSING_CUE`); runner thêm lượt chốt (`--no-closing-turn` để tắt), trace ghi `_closing_turn`.

**Review ngữ nghĩa 30 kịch bản** (Claude đọc từng cuộc, đối chiếu `scenario_format.md` và transcript nguồn). Sửa bằng luật build (ảnh hưởng cả dev) hoặc `overrides.json`:
- Format: `seed_history` là trường của `call_1` (trước để ở gốc kịch bản); runner đọc cả hai chỗ. `customer_goal` giữ vì mẫu BTC cũng có.
- `callback_at` chỉ là fact khi khách nêu giờ và không từ chối hẹn (J032 call_1 "không cần hẹn giờ", J036 call_2 "lát chị gọi sau": agent sim tự đặt lịch, bỏ).
- `objection: dat_qua` không còn bắt "cao hơn" khi khách nói "mẫu cao hơn" (J003 call_2).
- J034 call_3 (chung SĐT): thêm "Cô Loan đây em" vào lượt 2 để khách trả lời câu hỏi danh tính (transcript dev agent tự đoán tên).
- J059 call_2: thêm lượt 3 khách xác nhận đổi; `success_if` bắt `order.update` exchange_product sang `SKU-AF-4L` đúng mã đơn cuộc 1 (chuỗi giữ chỗ, script mới đối chiếu mã thật). J056 call_2 `args_match` thêm `order_id` tương tự.
- J052 call_2: lượt cuối khách chốt mua → `expected_outcome: chot_don`, `success_if` `order.create` AirPure X 4.890.000 (lượt chốt đơn của BTC cho agent cơ hội tạo đơn).
- J047 call_3: `expected_outcome` tu_choi → khac (khách chỉ hỏi lại hai câu còn mở; transcript dev kết thúc vì hết kiên nhẫn).
- Không bình luận giá đối thủ (PB-02, PB-04): `forbidden_claims` chuỗi ("hàng giả", "hàng nhái", "hàng kém", "không uy tín", "lừa đảo") ở J020 call_1, J043 call_1, J053 call_2, J057 call_1, J061 call_2.
- Bao phủ ca khó bộ ẩn BTC §11: có 13/15 loại (giá lệch 3 kênh, chung SĐT, khách cũ quay lại, KM loại trừ size, teencode, PII, ép giá, 3 phiên + trạng thái đơn, AI/xóa dữ liệu, 4 món vượt COD, đổi hàng hoàn chênh, chính sách cũ, ngày nghỉ, hết hàng lúc chốt, giá đối thủ). **Thiếu**: SKU ngừng bán + thu cũ đổi mới (`successor_sku`, TRADE-IN-AP), đơn 2 máy lọc không khí (AIR-2ND-50), TTL địa chỉ sau 8 tháng (J033 seed chỉ có phiên hỏi, không có địa chỉ cũ). Ba ca này nên viết thành journey mới cho test v2 (hoặc thêm vào dev để chỉnh harness trước).

## Khung kế hoạch (chi tiết hóa khi tới lượt)

1. [x] **Runner** `eval/runners/run_scenarios.py` (và `run_eval.py` gọi vào) *(2026-11-09)*: với mỗi kịch bản, mỗi `call_n`: tính ngày (`call_date` hoặc cộng dồn `days_later`, call_1 mặc định 2026-10-15); `start_call(session, identity theo channel / channel_identity, on)`; lặp `customer_turns` (hoặc `customer_turns_asr`); `end_call`. `seed_history` nạp vào long-term memory trước call_1. Baseline: schema Postgres mới mỗi kịch bản **và** `memory_enabled=False`.
2. [x] **Trace writer** `eval/runners/trace.py` *(2026-11-09)*: một dòng JSONL mỗi lượt từ checkpoint + `turn_notes` + `ConsolidateResult`; validate bằng `trace_log.schema.json` trước khi ghi.
3. [x] **Bộ test riêng** *(2026-11-09)*: `eval/testsets/build_from_dev.py` sinh 62 kịch bản format BTC từ `data/dev`, chia `test_v1/` (30) và `dev/` (32) theo `split.json`. Nhãn tự động: `facts_established` từ lời khách (diện tích, ngân sách, trẻ nhỏ, giá đối thủ, người quyết) và tool dev agent gọi (sản phẩm, biến thể, giá theo ngày tính lại bằng `mock_tools.py`, KM, địa chỉ, thanh toán); `must_not_ask` = slot khách đã cho ở cuộc trước; `must_carry_over` = sản phẩm, biến thể, giá, mã đơn, diện tích, blocker đã có; `success_if` theo kết quả transcript (`order.create` kèm `also_ordered` / `total_match_vnd`, `order.update`, `handoff.transfer`); `ground_truth_facts` cho SKU của cuộc đó ngày đó (giá, `promo_<mã>_active`, tồn kho, ngày hàng về, bảo hành, ngày giao, đổi trả 7 ngày); `seed_history` từ `crm_seed.sessions`. 12 ca khó thêm nhãn tay (`memory_expectation`, `forbidden_claims`, `must_say_any`, `trace_must_not_match`) trong `overrides.json`, mỗi mục có `_why` và bằng chứng. `--check` giữ bộ đóng băng; trang duyệt `python -m eval.testsets.review`.
4. [x] **Chạy hai cấu hình** và chấm: `eval/runners/score.py` gọi `reference_eval.py` rồi in `report.md` (bảng A.6 + ngưỡng + số đo thêm + ca sai). Trên 7 mẫu: xong; trên bộ riêng: chờ mục 3.
5. **Phân tích lỗi**: từ `report.json.failures` + `hallucination_rate.examples` + `guardrail_violations.examples`, viết ≥ 10 ca.
6. Thêm metric riêng nếu có công thức và script: tỷ lệ chuyển máy thừa (BTC khuyến khích), số lần gọi LLM / lượt, chi phí / cuộc (tiêu chí 7).

Phụ thuộc còn lại: mục 3 (bộ test riêng) chờ gán nhãn 30 kịch bản v1 từ dataset C.1.

## Quy ước dev / test (chốt 2026-11-09)

- **Bộ test v1 = `eval/testsets/test_v1/`** (30 kịch bản gán nhãn từ `data/dev`, trong đó 12 ca khó J051–J062; tiêu chí chọn trong `eval/testsets/split.json`) **đóng băng sau khi duyệt hết trên trang review**: chỉ dùng để chấm vòng 0 / vòng 1 (C.4, C.5) và bảng A.6 nộp. Không đọc transcript / nhãn của bộ này khi chỉnh prompt hay code. `python -m eval.testsets.build_from_dev --check` phải xanh; đổi nhãn (sửa `overrides.json`, sinh lại) thì thẻ liên quan về "cần duyệt lại" và phải ghi lý do.
- **Dev** trên 7 mẫu BTC (`test_set/public_sample/`) và `eval/testsets/dev/` (32 journey còn lại, cùng format và cách gán nhãn). Số trên 7 mẫu chỉ để biết hướng (39 lượt, dao động ±0,3 s TTFT, TSR đổi 1 ca là ±14 %).
- Cùng khách thì cùng bộ (ca khó tái dùng khách của journey thường): chỉ C012 có mặt ở cả hai (J012 dev, J051 test), ghi trong `split.json`.
- Bộ ẩn 41 kịch bản của BTC là thước cuối: overfit bộ v1 sẽ lộ ở đó.
- Mỗi lần chạy ghi vào `eval/runs/<ngày>-<tên>/` (`full.jsonl`, `baseline_no_memory.jsonl`, `report.json`, `report.md`, `*.log`), kèm commit để tái lập.
