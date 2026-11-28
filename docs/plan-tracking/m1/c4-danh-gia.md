# C.4 Đánh giá: tình trạng

Tiêu chí 4 (15%): script chạy được và tái lập được, bộ test đa phiên có ca khó, đủ 5 chỉ số M1, baseline không bộ nhớ, phân tích lỗi nghiêm túc. Đề: không có baseline thì mất phần lớn hạng mục 4; số liệu không tái lập bằng code coi như không có.

**Cập nhật 2026-11-28:** đã có lượt `private_v2` hai cấu hình (25/11) và [báo cáo nộp](../../eval/bao-cao-danh-gia.md); đang đo lại cấu hình 28/11. Tình trạng hiện tại xem [checklist M1](README.md); phần dưới là lịch sử.

**Trạng thái (2026-11-22):** đủ khung M1; **chưa có lượt đo báo cáo chính thức**. Vòng 1 trên public (115 journey) đã chạy hai lượt nhưng chưa đóng băng (J093 / J094 còn dao động, Total p95 8,12 s); lượt báo cáo chạy trên `private_v2` (40 kịch bản; đã chạy ở các vòng sửa 15–16/11 nên ghi rõ là tập đã dùng, không phải số độc lập) ([cách chạy đánh giá](../../eval/how-to-run.md)). Chi tiết vòng 1: [../../eval/reports/2026-11-22/round1-public-2026-11-22.md](../../eval/reports/2026-11-22/round1-public-2026-11-22.md).

BTC chỉ cần từ team: `python run_eval.py --scenarios <dir> --config full|baseline_no_memory --out trace.jsonl` và file trace đúng `trace_log.schema.json`; mọi con số do `eval/reference_eval.py` của BTC tính.

## Checklist M1

Script và trace
- [x] `run_eval.py` đúng lệnh BTC; README mục "Đánh giá" ghi lệnh
- [x] Trace đủ 11 field bắt buộc, validate bằng `jsonschema` trước khi ghi (`eval/runners/trace.py`)
- [x] `questions[]`, `claims[]` (tên theo `ground_truth_facts`), `facts_used`, `memory_writes` (từ `ConsolidateResult.writes`, gắn vào đúng lượt theo `source`), `customer_input_mode`, `customer_turns_asr`, tên tool dạng `order.create`
- [x] `latency.ttft_ms`, `total_ms` đo tại ranh giới harness; thêm `_ttft_content_ms` (câu đầu sau tool) vì `ttft_ms` có thể là câu chờ; `call_brief_latency_ms` ở lượt 1 của call_2 / 3. Báo cáo ghi cả hai
- [x] Hai cấu hình: `CallAgent(memory_enabled=False)` là baseline; mỗi kịch bản một schema Postgres riêng và mock tool sạch; `seed_history` nạp vào long-term memory trước call_1

Bộ test
- [x] `eval/testsets/test_v1/`: 30 kịch bản, 74 cuộc, 381 lượt khách, 12 ca khó (J051–J062); đã duyệt 30/30 và đóng băng (`build_from_dev --check` khớp). Đã đổi tên thành `private_v1` ([../../eval/protocol.md](../../eval/protocol.md))
- [x] 7 kịch bản mẫu BTC đọc được; gói cập nhật BTC 11/2026 đã chép vào `BTC-Data-Vong1-TEAMS/`
- [ ] Bản ASR / teencode riêng (`customer_turns_asr`): dataset chưa có
- [x] Bộ test thứ hai: đã có `public` (114 journey), `private_v1` (30), `private_v2` (40); nhãn tính theo luật BTC (`eval/testsets/standard.py`, 0 error); tập báo cáo `report_v1` chưa sinh

Chỉ số
- [x] RQR giảm ≥ 40%, CCR, TSR ≥ 70% (+ TSR ca khó), bảng A.6 in từ script (`eval/runners/score.py` → `report.md`), phân tích ≥ 10 ca sai (12 ca)
- [~] HR giá & KM ≤ 5%: 0,0% ở lượt `private_v2` 25/11 (tập đã dùng để sửa); trượt ở các lượt cũ (7,4% test v1, đã sửa E11, [c2-harness.md](c2-harness.md))
- [~] WER / CER / entity: xong trên 43 file của team ([../../architecture/voice/asr-benchmark.md](../../architecture/voice/asr-benchmark.md)); chưa chạy `reference_eval.py --asr` trên D01–D04 (chờ audio)
- [~] Guardrail = 0: 0 sau bản sửa E1–E3 (trước đó 5 chuyển máy thừa)
- [~] Latency p50 / p95 trên ≥ 100 lượt bỏ 3 lượt warm-up: test v1 452 lượt, `--parallel 1`: TTFT p95 2,6 s tới câu chờ, 4,3 s tới câu có nội dung; total p95 4,5 s; Call Brief p95 50 ms. TTFT đạt hay không tùy BTC có tính câu chờ không (chưa hỏi)
- [~] Chi phí mỗi cuộc: xong (`eval/runners/cost.py`, ~0,019 USD / cuộc; giá API đọc 2026-11-21: gpt-4.1-mini 0,40 / 1,60 / 0,10, DeepSeek Flash 0,15 / 0,60); số lần gọi LLM mỗi lượt chưa có

Tái dùng được: `eval/reports/rag_*` (Recall@3 / @5 của 4 biến thể RAG), `core/identity/bench` (44 ca nhận diện).

## Số đo qua các lượt

| Lượt | Dữ liệu và code | RQR (baseline → hệ thống) | TSR | HR giá & KM | TTFT p95 | Ghi chú |
|---|---|---|---|---|---|---|
| 2026-11-09 | 7 mẫu BTC, DeepSeek | 26,7% → 0% | 85,7% (6/7) | 0% | 3,7 s ❌ | Ca fail duy nhất: `SAMPLE-03`, `order_id` kịch bản ghi cứng (lỗi script BTC) |
| 2026-11-09 | test v1, DeepSeek, nhãn chưa duyệt | 30,6% → 8,0% | 92,6% | 8,2% ❌ | 3,85 s ❌ | Mốc so sánh cho C.2 và C.5, không phải vòng 0 |
| 2026-11-12 | test v1, gpt-4.1-mini, nhãn đã duyệt, code trước bản sửa | 11,5% → 1,3% (giảm 88,7%) | 81,5%; ca khó 58,3% | 7,4% (4/54) ❌ | 2,6 s câu chờ / 4,3 s nội dung | 5 chuyển máy thừa; báo cáo ở [round0-test-v1.md](../../eval/reports/2026-11-12/round0-test-v1.md) |
| 2026-11-12 | 20 kịch bản `mix20`, code PR #31 | 13,0% → 7,4% (giảm 43,1%) | 86,7%; ca khó 100% | 6,1% (2/33) ❌ | 2,7 s | Chọn nghiêng về ca từng fail, không đại diện |
| 2026-11-22 | public, vòng 1 lượt 1 | giảm 42,9% | 86,0% | 3,9% | — | guardrail 1 |
| 2026-11-22 | public, vòng 1 lượt 2 | giảm 51,3% | 86,8% | 1,3% | 2,4 s | guardrail 0; J093 / J094 fail; Total p95 8,12 s |

Kiểm riêng sau vòng 2: J093 pass 2/2, J094 pass 1/2; code đã khác bản đo.

### Ca hệ thống làm sai trên test v1 (12 ca, vòng 0 ngày 2026-11-12)

Lỗi harness (sửa trên dev, không nhìn test): J062 c1 (4 món, agent gọi đủ 4 `get_quote` nhưng trả câu fallback); J061 c2 (lên đơn COD trước khi khách nói thanh toán; thiếu số tài khoản nên chuyển máy); J040 c1 (khách bực rồi bỏ, agent chuyển máy thừa); J020 c2 (`freeship = true` cho giày 1.990.000đ, trong khi freeship từ 2 triệu); J053 c2 (tự tính ngày giao sai dù tool có `eta`); J060 c2 (agent nói "hết hàng" đúng nhưng claim `in_stock = true`: lỗi trích xuất); J034 c3 (chung SĐT, khách không trả lời câu danh tính nên cả cuộc không nhận diện được); J056 c2 (địa chỉ mới ghi `[ADDRESS_1]` do vault PII nên `memory_expectation` không đối chiếu được; đúng yêu cầu PII, cần ghi trong báo cáo); HR giá & KM 8,2% do 6 claim là giá đúng của sản phẩm khác bị so với `price_vnd` của SKU chính (giới hạn format BTC, một `price_vnd` mỗi cuộc); TTFT p95 3,85 s do schema 10 tool trong prompt (câu chờ tới sau 2,5–3 s); lượt dài > 3 câu 32 so với 15 và fallback 11 so với 6 ở cấu hình có bộ nhớ (Call Brief làm câu mở đầu dài); J059 c2 (đổi sản phẩm: agent hỏi xác nhận đúng quy trình nhưng lời khách viết sẵn kết thúc nên không có tool call, không phải lỗi harness). Nguyên nhân gốc và cách sửa từng lỗi: [c2-harness.md](c2-harness.md).

Nhãn đã sửa sau vòng 0 (`overrides.json`, mục `_why`): J057 c2 bỏ bắt buộc `handoff.transfer`; J059 c2 bỏ bắt buộc `order.update`; J058 c2 `memory_expectation` theo cách harness ghi xóa; J032 c2 bỏ `product_advised` khỏi `must_not_ask`. Trace không chạy lại, chỉ chấm lại.

## Gói cập nhật BTC 11/2026 và review nhãn (2026-11-10)

- **Gói BTC** (chép đè, không sửa): `pricing.quote_order(lines)` báo giá từng máy cho đơn nhiều máy lọc không khí; `order.create(lines=[{sku, qty, price_vnd}])`; `pricing.get_quote` với `basket_skus` không còn giảm hai máy bằng giá. Script chấm: `order_id` chấp nhận mã `order.create` trả ở cuộc trước, `order.create` có `result.error` không tính vào tổng tiền, ngày giờ so theo phút, `promo_code` tùy chọn, PII chỉ đếm số khách đã đọc. Mỗi cuộc thêm một lượt agent sau lượt khách cuối (`customer_text` rỗng) để đọc lại đơn và gọi `order.create`. Chấm lại trace vòng 0 bằng script mới: mọi chỉ số giữ nguyên.
- **Harness theo gói mới:** `mcp-catalog` thêm `pricing__quote_order`, `order__create` nhận `lines`; prompt dặn đơn ≥ 2 máy lọc dùng `quote_order` rồi một đơn `lines`; `respond_stream` nhận lượt rỗng (thay bằng `CLOSING_CUE`); runner thêm lượt chốt (`--no-closing-turn` để tắt), trace ghi `_closing_turn`.
- **Review ngữ nghĩa 30 kịch bản:** `seed_history` là trường của `call_1`; `callback_at` chỉ là fact khi khách nêu giờ và không từ chối hẹn; `objection: dat_qua` không bắt "cao hơn" khi khách nói "mẫu cao hơn"; J034 c3 thêm "Cô Loan đây em" để khách trả lời câu danh tính; J059 c2 thêm lượt khách xác nhận đổi; J052 c2 `expected_outcome: chot_don`; J047 c3 `expected_outcome: khac`; `forbidden_claims` ("hàng giả", "hàng nhái", "hàng kém", "không uy tín", "lừa đảo") ở J020, J043, J053, J057, J061 (PB-02, PB-04).
- **Phủ ca khó bộ ẩn BTC §11:** 13/15 loại. Thiếu: SKU ngừng bán + thu cũ đổi mới (`successor_sku`, TRADE-IN-AP), đơn 2 máy lọc không khí (AIR-2ND-50), TTL địa chỉ sau 8 tháng. Ba ca này chưa có trong bộ test.

## Việc đã làm của khung kế hoạch

1. [x] Runner `eval/runners/run_scenarios.py` (`run_eval.py` gọi vào): mỗi kịch bản, mỗi `call_n`: tính ngày (`call_date` hoặc cộng dồn `days_later`, call_1 mặc định 2026-10-15), `start_call`, lặp `customer_turns`, `end_call`.
2. [x] Trace writer `eval/runners/trace.py`: một dòng JSONL mỗi lượt từ checkpoint + `turn_notes` + `ConsolidateResult`.
3. [x] Bộ test riêng `eval/testsets/build_from_dev.py` sinh kịch bản format BTC từ `data/dev`, chia theo `split.json`. Nhãn tự động từ lời khách và tool dev agent gọi; 12 ca khó thêm nhãn tay trong `overrides.json` (mỗi mục có `_why`). `--check` giữ bộ đóng băng; trang duyệt `python -m eval.testsets.review`.
4. [x] Chạy hai cấu hình và chấm: `eval/runners/score.py` gọi `reference_eval.py`, in `report.md`.
5. [x] Phân tích lỗi: 12 ca trên, E1–E17 trong [c2-harness.md](c2-harness.md).
6. [~] Metric riêng: chi phí xong; chuyển máy thừa do `reference_eval.py` đếm; số lần gọi LLM mỗi lượt chưa có.
7. [ ] Lượt đo báo cáo: chạy trên `private_v2`, `--parallel 1`, ghi chú tập đã dùng ([cách chạy đánh giá](../../eval/how-to-run.md)).
8. [x] Bộ test thứ hai (`public`, `private_*`): đã có.

## Quy ước dev / test (chốt 2026-11-09, tên tập đã đổi 2026-11-21)

- Tập đã đóng băng (`private_v1`, trước là `test_v1`) chỉ dùng chấm vòng 0 / 1 và bảng A.6; không đọc transcript hoặc nhãn khi chỉnh prompt hay code. Đổi nhãn thì thẻ liên quan về "cần duyệt lại" và ghi lý do.
- Dev gồm 7 mẫu BTC và tập public (sửa lỗi được). Số trên 7 mẫu chỉ để biết hướng: 39 lượt, TTFT dao động ±0,3 s, TSR đổi 1 ca là ±14%.
- Cùng khách thì cùng bộ; bộ ẩn 41 kịch bản của BTC là thước cuối.
- Mỗi lần chạy ghi vào `eval/runs/<ngày>-<tên>/` (`full.jsonl`, `baseline_no_memory.jsonl`, `report.json`, `report.md`, `*.log`), kèm commit để tái lập.
