# C.2 Harness Agent: tình trạng và việc còn lại

Tiêu chí 2 (22%, nặng nhất): vòng lặp harness có kiểm soát, Session Continuity (bắt buộc), bộ nhớ phân tầng, guardrail và fallback. Cập nhật 2026-11-14 (số đo mới nhất 2026-11-14 trên dev, nhãn v1.1). Thiết kế hiện tại: [../../architecture/pipeline/harness-graph.md](../../architecture/pipeline/harness-graph.md).

**Đã có:** graph `perceive → [retrieve] → route → turn → (tools ⇄ agent) → guard`, nhận diện khách (kể cả SĐT dùng chung), Call Brief có kiểm tra tính mới, bộ nhớ ba tầng, guard và fallback, 9 tool BTC qua MCP, router, playbook có version, stream từng câu kèm câu chờ.

**Chưa chắc:** TTFT. Tới câu chờ p95 2,2–2,7 s (đạt); tới câu có nội dung 4,0–4,3 s (không đạt). Kết quả tùy BTC có tính câu chờ không; câu này chưa hỏi BTC.

## Số đo mới nhất

Dev (30 kịch bản, nhãn v1.1, `--parallel 4`, gpt-4.1-mini, chỉ cấu hình full; `eval/runs/2026-11-14-dev-v11-{before,after1,after}/`):

| Chỉ số | Before (`main` 7916b2a) | After | Ngưỡng M1 |
|---|---|---|---|
| TSR | 76,7% (23/30) | 80,0% (24/30); lượt trước 86,7% | ≥ 70% |
| HR giá & KM | 7,0% (3/43) | **0,0% (0/46)** | ≤ 5% |
| HR mọi claim | 8,5% | 4,6% | — |
| RQR | 8,2% | **3,8%** | giảm ≥ 40% so baseline (chưa chạy baseline) |
| CCR | 70,5% | **85,7%** | — |
| Ghi bộ nhớ cuối cuộc lỗi | 2 | **0** | — |
| Chuyển máy thừa, vi phạm guardrail | 0 | 0 | 0 |
| `GraphRecursionError` | 0 | 2 (J022, đã thêm luật chuyển máy một lần) | — |

TSR dao động ±2 kịch bản giữa hai lượt cùng code, nên một lượt 30 kịch bản không đủ để so chênh lệch nhỏ. TSR còn fail: J013, J029, J035 (không tạo đơn đúng), J018 (tổng đơn, E15), J030, J038 (không đặt lịch).

Kiểm tra 20 kịch bản sau các bản sửa 2026-11-12 (10 test v1 gồm 5 ca khó, 10 dev, có baseline; `eval/runs/2026-11-12-mix20/`; chọn nghiêng về ca từng fail nên không đại diện): TSR 86,7% (baseline 66,7%), TSR ca khó 100%, RQR giảm 43,1% so baseline, chuyển máy thừa 8 → 0, HR giá & KM 6,1% (2/33, cả hai là E11, đã sửa sau đó), TTFT p95 2,7 s, total p95 4,0 s, Call Brief p95 48 ms.

Dev 32 kịch bản sau E4, E6, E8, E13 (`eval/runs/2026-11-12-dev-after/`): TSR 96,0%, HR giá 0,0%, RQR 6,0% (baseline cùng model 7,3%: dev không phân biệt được hai cấu hình vì lời khách tự nhắc lại thông tin; trên test v1 RQR giảm 88,7%), total p95 4,2 s.

7 kịch bản mẫu BTC (2026-11-07 đến 11-09): RQR 33,3 → 6,7%, CCR 81–86%, TSR 85,7% (SAMPLE-03 lỗi do `order_id` kịch bản ghi cứng, BTC đã xác nhận là lỗi script), HR giá & KM 0%, guardrail 0, Call Brief p95 50 ms, total p95 4,5 s.

## Checklist M1

Session Continuity
- [x] Nhận diện khách gọi lại qua SĐT, Zalo ID, FB ID (`SAMPLE-04`); SĐT dùng chung; khách lạ có hồ sơ tạm `N-…` (`core/identity/`)
- [x] Call Brief đúng `call_brief.schema.json`, ≤ 5 s (4–17 ms), kiểm tra tính mới (KM, giá, tồn kho, đơn), dựng cả giữa cuộc khi khách vừa thành "đã biết"
- [x] Mở đầu bằng xác nhận tiếp nối, `must_not_ask`, chỉ xác nhận không hỏi mở
- [x] 7 kịch bản mẫu chấm bằng `reference_eval.py` (kết quả ở trên)

Bộ nhớ
- [x] Working (checkpoint Postgres, cửa sổ 16 lượt), episodic (`episodes` + `episode_events`), profile (TTL, `superseded_by`)
- [x] Whitelist key; không ghi khi SĐT chung hoặc khách tạm; đổi ý trong cuộc ghi cặp `set` / `supersede`; địa chỉ ghi giá trị thật để `memory_expectation` so được
- [~] Fact từ tool (giá đã báo, đơn) vào state: mới dặn trong prompt, chưa có state riêng

Công cụ, guardrail, fallback
- [x] 9 tool BTC + `privacy__delete_data` qua MCP; tool nhận `on`; handoff brief đúng schema; lọc `crm` / `order__status` theo khách
- [x] Chặn bịa giá (guard), nhận là người, lộ nội bộ; LLM lỗi retry rồi câu cố định; `MAX_STEPS = 40`; tool lỗi trả `{"error"}`
- [x] Chuẩn hóa text đầu vào ([../../architecture/input/input-pipeline.md](../../architecture/input/input-pipeline.md))
- [ ] KM-06 (giá sàn) và KM-02 (chương trình chưa bắt đầu) còn lọt vào prompt qua RAG
- [~] Claim KM, tồn kho, freeship, ngày giao: extractor ghi bằng luật, HR chấm được; guard chặn trước khi nói thì chưa

Hiệu năng
- [x] Call Brief ≤ 5 s; total p95 ≤ 8 s
- [~] TTFT p95 ≤ 3 s: xem trên

## Lỗi đã biết (E1–E17)

Mỗi lỗi sửa theo quy ước: sửa mô tả tool và playbook trước, luật code chỉ là lưới an toàn; mỗi lỗi có unit test.

| ID | Lỗi | Trạng thái | Sửa ở đâu |
|---|---|---|---|
| E1–E3 | Router bỏ dấu nên "hẹn" thành `hen` khớp bệnh hen, "chuyển chỗ làm" thành `chuyen cho`; nhánh `khac` còn `handoff__transfer`; chuyển máy thừa | **Đã sửa** (thừa 8 → 0) | `handoff_cues` trong `config/playbook.md`; tool chuyển máy chỉ ở nhánh `chuyen_may` |
| E4 | Khách đổi ý nhiều lần, bộ nhớ không ghi `variant_sku` cuối | **Đã sửa** (unit test; chưa journey end-to-end) | `core/memory/variants.py`, `consolidate`, brief |
| E5 | Khẳng định chứng nhận (QCVN, giấy kiểm nghiệm) không có nguồn | **Đã sửa** | Playbook PB-05; guard kiểm QCVN / TCVN / ISO / FDA phải có trong tài liệu hoặc tool |
| E6 | Tạo đơn khi khách chưa chọn thanh toán, mặc định COD | **Đã sửa** | Playbook: hỏi cách thanh toán trước `order.create` |
| E7 | Gọi lặp tool lỗi tới `GraphRecursionError` | **Đã sửa** | `ToolNode` bọc `stop_repeated`: cùng tool và tham số đã lỗi 2 lần thì trả `repeated_failure` |
| E8 | Khách đòi số tài khoản shop, agent đọc số của chính khách | **Đã sửa** | Playbook: không có số thì nói rõ, mời nhắn Zalo OA |
| E9 | Model tự cộng tổng 4 món sai 10.000 | Chưa sửa (hiếm) | Hướng: harness tính tổng |
| E10 | Chu kỳ thay lõi bị ghi thành `warranty_months` | **Đã sửa** | Claim bảo hành phải có chữ "bảo hành" cùng câu với số tháng |
| E11 | Giá phụ kiện bị ghi thành giá sản phẩm chính | **Đã sửa** (HR 0/46) | `consolidate` ghi sản phẩm khách gọi đúng tên; `focus_sku_of` ưu tiên Call Brief, bỏ qua phụ kiện |
| E12 | Câu chờ phát cả ở lượt không gọi tool (111/473 lượt dev) | Chưa sửa, chờ BTC trả lời về TTFT | Hướng: chỉ phát khi chắc có tool |
| E13 | "Lấy thêm 1 máy" sau đơn cũ thành số lượng 2 | **Đã sửa** | Wrapper `order__create` so số lượng với lời khách (`qty_mismatch`, cảnh báo một lần) |
| E14 | Hỏi xác nhận lặp ("em lên đơn chuyển khoản luôn ạ?") | **Đã sửa** ở playbook (RQR 3,8%) | Playbook 2026-11-14.1 |
| E15 | "Lấy đôi size 38" thành số lượng 2 | Đã sửa ở playbook; J018 vẫn tổng sai ở một lượt đo | Playbook 2026-11-14.2; kiểm số lượng từng dòng đơn chưa làm |
| E16 | Model tự đặt mã "SKU-F409", agent nói "hết hàng" | **Đã sửa** | `_resolve_sku` kiểm mã trong catalog; `inventory__check` phân giải; lỗi nói rõ "mã không tồn tại" |
| E17 | Ghi bộ nhớ cuối cuộc lỗi: `variants.fold` nhận size dạng số (38) → `AttributeError` | **Đã sửa** (lỗi 2 → 0) | `core/memory/variants.py`; nguồn sự kiện `rule` thêm vào `EVENT_SOURCES` |
| — | Bỏ lỡ `schedule.callback` (J006, J011, J038, J048): router xếp "10 giờ chị đợi, có giá gì thì báo" vào nhánh giá; model nói "đã ghi lịch" mà không gọi tool | **Đã sửa** | Router: câu có giờ hẹn vào `hen_goi_lai`; guard: nói "đã đặt lịch / đã tạo đơn" mà chưa có tool chạy thành công thì sinh lại |
| — | `handoff.transfer` gọi 6 lần trong một lượt (J022) | Đã sửa, chưa đo end-to-end | Mỗi cuộc chuyển một lần, lần sau trả ticket cũ |

## Việc còn lại

Theo thứ tự ưu tiên (cách chạy đo lại: [../../eval/how-to-run.md](../../eval/how-to-run.md)):

1. **TTFT:** hỏi BTC có tính câu chờ không. Nếu không: E12 (chỉ phát câu chờ khi chắc có tool) và rút schema tool (~2,4K token mỗi lần gọi; `handoff__transfer` 714) để lượt có tool nhanh hơn, harness tự dựng HandoffBrief.
2. **CCR:** agent không nhắc lại rào cản cũ (giá đối thủ, phản đối) ở cuộc 2 dù brief có; cần luật playbook "nhắc lại rào cản khi khách quay lại" (không đọc vẹt). `objection` đang bị ghi hai giá trị.
3. **Che KM-06 và KM-02** khỏi prompt: `docs_block` trong `core/knowledge/retriever.py`.
4. **Lưu kết quả tool vào state** (báo giá, đơn, lịch đã có) và đưa vào prompt dạng tóm tắt để không gọi lại `catalog__search`; vẫn gọi `pricing__get_quote` trước khi báo giá hoặc tạo đơn.
5. **Khách trì hoãn** ("để chị xem thêm", PB-03): hỏi khung giờ rồi `schedule__callback`. Đã sửa cho ca có nêu giờ; khách không nêu giờ vẫn chưa gọi tool.
6. **`phone_owner` 94 → 88%** sau khi tắt thinking: tách câu hỏi "số của ai" và "số dùng để làm gì" trong decider.
7. **Journey cần thêm vào dev để tái hiện:** khách đổi ý 2–3 lần rồi chốt ở cuộc sau (E4); hỏi ngoài tài liệu rồi hỏi lại (E5); chốt mua chưa nói thanh toán rồi đổi sang chuyển khoản (E6–E8); "chuyển chỗ làm" (E2); tổng 4–5 món (E9).
8. **Chạy lại bộ test** sau mỗi đợt sửa bằng `eval/runners/run_samples.py` và `run_scenarios`, cập nhật `eval/runs/<ngày>/` và bảng trên.
9. `customer_identities` (liên kết Zalo / FB học được): chỉ làm nếu bộ ẩn có ca khách tự cho FB ID mà CRM không có.

## Cách đo sau sửa

1. Sửa từng lỗi theo lớp gây lỗi, kèm unit test.
2. Chạy dev và journey mới cùng model, temperature 0, RAG `sparse_colbert`; `python -m eval.runners.gate`; một lượt `--parallel 1` cho latency.
3. Điền số vào bảng trên; lỗi nào không đổi hoặc tụt thì ghi lý do.
4. Khi C.1–C.4 ổn và đóng băng: chạy test v1 hai cấu hình một lần (~2,7 USD) làm vòng 0 cho C.5.

## Nguồn

Số trước và sau sửa từng đợt: `eval/runs/2026-11-12-*` (`dev-after`, `dev-orderflow`, `dev-orderflow-qty`, `dev-handoff`, `mix20`) và `2026-11-14-dev-v11-*`; báo cáo C.4: [../../eval/reports/2026-11-12/round0-test-v1.md](../../eval/reports/2026-11-12/round0-test-v1.md). Lượt dev 2026-11-11 (before 9 kịch bản, after 32): bảng ở CHANGELOG; lượt 3–4 ngày đó không chấm được vì DeepSeek hết số dư (harness giờ dừng cả lượt khi gặp 401 / 402 / 403).
