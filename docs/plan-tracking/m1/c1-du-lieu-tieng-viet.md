# C.1 Dữ liệu và xử lý tiếng Việt: tình trạng

Tiêu chí 1 (12%): dataset đủ và hợp lý (nhất là khách đa phiên), chất lượng ASR và chuẩn hóa số tiền / SĐT, trích xuất có cấu trúc, xử lý thông tin cá nhân. Cập nhật 2026-11-14 (khớp `main` 7916b2a); thêm cập nhật gộp đợt sinh với bộ test mới cùng ngày. Phần A–C do Claude làm; phần D (audio, ASR, ITN) Claude làm từ 2026-11-11, chuẩn hóa text do Thy.

**Đã có, đủ mọi ngưỡng M1:** 146 phiên / 62 journey (50 khách đa phiên, 22 đa kênh, 3 ngành, 3 miền, 12 persona); 43 phiên có audio (62,3 phút, giọng Bắc + Nam). PII (SĐT, địa chỉ, CCCD, STK) che trước model ngoài và trước log / trace. Trích xuất cả theo lượt và cuối cuộc. ASR PhoWhisper-small (WER 7,6%, entity 85,5% trên nhóm held-out); ITN chữ → số, mã đơn, SĐT; `normalize_text` chạy trước bước che PII.

**Còn thiếu cho M1:** audio D01–D04 của BTC (BTC trả lời: team tự sinh theo ground truth BTC; D03 cần giọng miền Trung, đang thêm vào ZeroTTS); bộ test có lời khách dạng ASR thật (`customer_turns_asr`); audio chỉ dư 2,3 phút so với ngưỡng 1 giờ.

**Điểm yếu cần nói khi bảo vệ:** ASR bắt đúng tên sản phẩm chỉ 48%; cả bộ audio chỉ có 1 SĐT nên chưa đo được độ chính xác SĐT; chưa có giọng miền Trung, chưa có audio nhiễu.

## Tình trạng theo bảng C.1 của đề

| Hạng mục M1 | Yêu cầu | Có | Bằng chứng |
|---|---|---|---|
| Hội thoại transcript | ≥ 120 | ✅ 146 session / 62 journey (thêm 12 journey ca khó 2026-11-09) | `data/dev/*.jsonl`, [../../data-simulator/dataset-report.md](../../data-simulator/dataset-report.md) |
| Có audio | ≥ 40 cuộc, ≥ 1 giờ | ✅ 43 cuộc / 62,3 phút, Bắc + Nam (ZeroTTS); Trung chưa | `data/asr_team/manifest.jsonl` |
| Khách đa phiên | ≥ 30 | ✅ 50 | [../../data-simulator/generation-plan.md](../../data-simulator/generation-plan.md) |
| Khách đa kênh | ≥ 10 | ✅ 22 | như trên |
| Ngành · miền | 1 ngành · 2 miền | ✅ 3 ngành · 3 miền (Bắc 33, Trung 46, Nam 41) | như trên |
| Catalog | ≥ 30 SKU | ✅ 33–41 SKU dùng trong hội thoại (catalog BTC 40 SKU) | như trên |
| Persona | ≥ 3 | ✅ 12 persona BTC | `simulator/personas.json` |
| Voice: ASR local + WER/CER ≥ 20 file + chuẩn hóa số | bắt buộc M1 | ✅ PhoWhisper-small, 43 file của team; ⚠️ chưa chấm bộ D01–D04 của BTC | `core/asr/`, `core/speech/itn.py`, [../../architecture/voice/asr-benchmark.md](../../architecture/voice/asr-benchmark.md) |
| Text: chuẩn hóa teencode / không dấu / code-switching | bắt buộc M1 | ✅ chạy trước che PII ở `respond_stream` và `perceive` | `core/agent/normalize.py` |
| Trích xuất có cấu trúc | bắt buộc M1 | ✅ theo lượt + cuối cuộc; ⚠️ claim giá từng gán nhầm sản phẩm (E11, đã sửa, [c2-harness.md](c2-harness.md)) | `core/agent/observe.py`, `core/memory/consolidate.py` |
| PII: che SĐT / CCCD / địa chỉ khi lưu log và gửi model ngoài | bắt buộc M1 | ✅ `[PHONE_n]`, `[ADDRESS_n]`, `****1234` | `core/agent/pii.py` |
| Bộ nhớ: ghi gì / không ghi gì; khách đổi ý → vô hiệu giá trị cũ | bắt buộc M1 | ✅ whitelist key + `VALID`; `superseded_by` | `core/memory/consolidate.py`, `core/memory/db.py` |
| Xóa toàn bộ dữ liệu 1 khách (QT-06) | M2 (đã làm) | ✅ | `core/agent/tools.py` |

## A. PII

Quyết định: phân loại và chính sách theo nơi đến, vì tool và nghiệp vụ vẫn cần số thật (tạo đơn, xét KM theo vùng, nhận diện khách).

| Loại | Gửi LLM ngoài | Checkpoint | Long-term memory | Trace / log | Tool args |
|---|---|---|---|---|---|
| CCCD, STK, số dài | che `****1234` | che | không ghi | che | không cần |
| SĐT | token `[PHONE_n]` | token; số thật ở `state.pii` | không ghi số; định danh bằng `customer_id` | `agent_text` / `customer_text`: token; `tool_calls.args`: số thật (BTC cần để `args_match`) | số thật, **harness điền** |
| Địa chỉ | token `[ADDRESS_n]` (từ extractor theo lượt) | token; chuỗi thật ở `state.pii` | chuỗi thật vào `profile_facts.address` (kho nội bộ, cần để giao hàng) | token | chuỗi thật, harness điền |
| Tên, xưng hô | nguyên | nguyên | nguyên | nguyên | — |

Giữ tên vì xưng hô đúng tên là yêu cầu nghiệp vụ và đề chỉ liệt kê SĐT / CCCD / địa chỉ; long-term memory là kho nội bộ, đề yêu cầu che khi *lưu log* và *gửi model ngoài*. Cách hiểu này ghi trong báo cáo, **chưa xác minh với BTC**.

**Cơ chế vault.** `state.pii = {"[PHONE_1]": "0984726714", "[ADDRESS_1]": "12 Nguyễn Huệ, Q1"}`; mọi nơi khác mang token. LLM không cần biết SĐT: harness điền `customer_phone` từ `state.customer.phone` hoặc `phone_ref="[PHONE_n]"`, giống cách điền `on`. Đã làm (2026-11-07): `core/agent/pii.py` (`redact(text, vault)`, cùng số cùng token trong cuộc); `app.respond` che trước `HumanMessage`; nhận diện đọc SĐT từ vault; prompt không còn SĐT, tool wrapper bỏ `customer_phone` khỏi schema LLM thấy; kết quả tool có SĐT được thay token; địa chỉ: khi `facts.address` có giá trị thì thay trong `HumanMessage` bằng `[ADDRESS_n]` (địa chỉ lọt vào prompt của đúng lượt đó để LLM đọc lại xác nhận đơn, PB-09; từ lượt sau chỉ còn token). `memory_writes` xuất ra trace ghi `[ADDRESS_n]`. LangSmith: prompt đã mang token; tắt khi chạy bộ chấm (`LANGSMITH_TRACING=false`).

Không làm ở M1: che tên khách; che SĐT trong `tool_calls.args` của trace (BTC cho phép và cần để chấm); mã hóa at-rest cho Postgres.

## B. Trích xuất có cấu trúc

Đề yêu cầu M1 rút được: intent, sản phẩm quan tâm, size / màu, mức giá đã báo, thời điểm hẹn gọi lại, người ra quyết định ("để hỏi chồng"), kết quả cuộc gọi.

**Tên field bộ nhớ = tên trong kịch bản BTC**, vì script chấm so chuỗi `facts_used` với `must_carry_over` và `questions[].slot` với `must_not_ask`. Đã đổi `child_size` → `size`, `preferred_color` → `color`, `payment_method` → `payment`; thêm `decision_maker`.

| Field | Tầng | TTL |
|---|---|---|
| `room_area_m2`, `has_children`, `budget_vnd` | profile | 365 / ∞ / 30 ngày |
| `size`, `color`, `payment`, `address` | profile | 90 / 90 / 180 / 180 |
| `honorific` | profile | ∞ |
| `product_advised`, `variant_sku`, `price_quoted_vnd`, `promo_code`, `order_id`, `callback_at` | episode (event từ tool) | — |
| `blocker`, `objection`, `decision_maker`, `competitor_price_vnd` | episode | — |

`claims[]` dùng tên trong `ground_truth_facts`: `price_vnd`, `list_price_vnd`, `promo_active`, `promo_<CODE>_active`, `in_stock`, `restock_date`, `delivery_days`, `warranty_months`, `return_days`, `exchange_fee_vnd`, `freeship`, `policy_version`.

**Hai nguồn, luật trước LLM sau.** Claim giá / KM / tồn kho / ngày về hàng lấy từ kết quả tool khớp số trong câu trả lời, không nhờ LLM (đây là phần HR ≤ 5% chấm). Claim chính sách, câu hỏi và slot do LLM. Intent và `facts_used`: LLM có danh sách slot trong Call Brief làm gợi ý.

**Node `observe` chạy nền sau `guard`:** mỗi lượt một lần gọi LLM (JSON) ra `intent`, `questions`, `claims`, `facts`, `facts_used` → `CallState.turn_notes[n]`. Chạy nền nên không cộng vào Total latency; `respond` lượt sau và `end_call` đợi `observe` lượt trước xong.

**Consolidate v2:** `end_call` trả `ConsolidateResult(writes, events, deleted)`. `facts` lấy từ `turn_notes` theo lượt; cùng slot đổi giá trị trong cuộc thì ghi `set` rồi `supersede` (`op` trong `memory_writes`, `source` = `call_n#turn_m`). `outcome` theo luật trước (có `order_created` → `chot_don`; có `handoff` → `chuyen_may`; có `callback_scheduled` → `hen_goi_lai`; không thì lấy của LLM). Blocker mới gộp với blocker đang mở. `summary` lỗi thì `episodes.summary` NULL và `python -m core.memory.sweep` quét lại. Giữ một lần gọi LLM cuối cuộc cho summary và `considering` (xếp hạng sản phẩm).

Kiểm trên 7 mẫu BTC: `SAMPLE-01` call_2 có `facts_used ⊇ {product_advised, price_quoted_vnd, room_area_m2, blocker}`, không `questions[].slot` nào thuộc `must_not_ask`.

## C. Chất lượng dataset

`simulator/quality_report.py` (một lệnh) kiểm các gate cứng: outcome thuộc enum BTC (`chua_mua`, `timeout` map sang `khac`); `chot_don` ⇔ `order.create` thành công; `hen_goi_lai` ⇒ `schedule.callback`; `chuyen_may` chỉ ở journey cần hoặc khi khách yêu cầu; mọi số tiền agent nói có trong tool; không có CCCD / STK nguyên; phiên ≥ 2 không hỏi mở lại slot đã có; 3 ≤ lượt ≤ 24. Sinh lại journey vi phạm bằng `--journeys … --redo`. **Kết quả: 16/16 gate cứng PASS trên 146 phiên** ([báo cáo](../../data-simulator/dataset-report.md)).

Nguyên nhân sửa ở agent sim (không sửa transcript tay): `huong-dan-agent.md` và `prompt_builder.py` (PB-03: khách bảo để sau thì hỏi giờ rồi `schedule.callback`; PB-09 chốt đơn; chỉ chuyển máy khi có lý do; timeout client LLM 60 s). Luật nghiệp vụ kiểm bằng code trong vòng sinh (`simulator/order_rules.py`): `order.create` chỉ khi lượt trước đã đọc lại giá + địa chỉ, địa chỉ phải do khách nói hoặc có trong hồ sơ, phải có `inventory.check` món đó trước, không tạo trùng, không gọi lại `order.update` đã làm, giá phiên cũ chỉ nói lại sau khi tra lại. Gate thêm: `order_unconfirmed`, `stale_price`, `sku_spoken`, `claimed_before_tool`, `repeat_update`, `duplicate_order`, `wrong_product_price`, `wrong_total`. Lỗi từng chốt bằng mô tả tool (công dụng + output) thay vì luật cứng (agent đọc giá niêm yết từ `catalog.search` vì prompt không nói tool trả gì). Đã sinh lại 36 journey.

**Ca khó (2026-11-08 → 09):** 4 loại ca khó C.4 mới có 2 loại; thêm 12 journey nháp J051–J062 (`data/journey_drafts.json`), QLinh duyệt 12/12 → `promote` (26 phiên S121–S146) → sinh. J051 sửa spec nên duyệt cũ hết hiệu lực; gán nhãn 30 kịch bản v1 xong 2026-11-11 (30/30 approved, đóng băng, [c4-danh-gia.md](c4-danh-gia.md)).

Còn biết: J060 agent tìm mẫu thay thế với `max_price_vnd` = giá Joie Pact nên không giới thiệu Combi Sugocal (6.790.000đ); J062 tách 4 đơn đúng luật nhưng chỉ giải thích khi khách hỏi; chưa có gate "nói giá sản phẩm X phải có `pricing.get_quote(X)`" (5 lượt nói giá niêm yết từ `catalog.search`, đúng giá nên chưa chặn).

## D. Audio, ASR, WER / CER / entity, chuẩn hóa

PR #29, #30 đã merge vào `main`. Audio và đáp án ASR theo format BTC cho 43 phiên (`data/asr_team/`; cách làm [../../architecture/voice/audio.md](../../architecture/voice/audio.md); tải audio: `scripts/download_asr_audio.sh`).

Tạo audio và đáp án:
- [x] D.1 Chuẩn hóa trước TTS dùng chung (`core/speech/`): đọc số theo miền (Bắc nghìn / linh, Nam ngàn / lẻ), SĐT, mã đơn kiểu BTC, tiền nói tắt, ngày giờ, đơn vị; bảng cách đọc tên `lexicon.json`; 31 test.
- [x] D.2 `spoken_text` cho từng lượt (`simulator/audio/spoken.py`): code đọc số trước, LLM chuyển văn nói, `check_turn` kiểm, viết lại 1 lần, vẫn sai thì dùng bản code.
- [x] D.3 TTS ZeroTTS ra WAV mỗi phiên kèm manifest mốc thời gian (`synth.py`); 7 giọng, agent dùng anhquan (Nam).
- [x] D.4 `ground_truth.json` + `audio/<id>.segments.json` cùng format BTC (`ground_truth.py`); entity lấy bằng code (`price_vnd`, `phone`, `order_id`, `room_area_m2`, `date`, `time`, `payment`, `sku`); tự kiểm bằng `wer_cer` của BTC: WER 0%, entity 100%.
- [x] D.5 Chạy 43 phiên Bắc + Nam (2026-11-11): 62,3 phút, 13 phiên ca khó, 488 lượt, 0 fallback; 480 entity theo lượt nhưng chỉ 1 SĐT.
- [ ] D.6 Bản giống cuộc gọi điện thoại: hạ 8–16 kHz và trộn nhiễu cho ~1/3 phiên, thêm hội thoại `noisy: true` (BTC có 4/12 hội thoại nhiễu); nguồn tiếng nhiễu phải có license.
- [ ] D.7 Giọng miền Trung cho 37 phiên còn lại: clone qua ZeroWeight Audio Studio từ giọng một người trong team (có đồng ý), nghe thử xem có giữ thanh điệu không; không thì để M2.

ASR và chấm (thứ tự D.9 → D.8 → D.10 → D.11, vì SAMPLE-06 của BTC đưa vào agent text kiểu ASR ("xiao mi bốn pờ rô", "năm triệu rưỡi") nên ngay ở M1 bộ ẩn đã chấm khả năng hiểu text này):
- [x] D.9 ITN chữ → số, tên (`core/speech/itn.py`), chiều ngược của TN, dùng chung `lexicon.json`. Xong 2026-11-12: cận trên 490/491 (sót "Fatz" đọc là "phát"), khứ hồi pass, SAMPLE-06 pass. Chỉ đổi cụm chắc chắn là số hoặc mã (≥ 9 chữ số, tiền có đơn vị, "X tháng Y", "X giờ", "mét vuông", mã đơn, alias); không đổi số lẻ ("hai người").
- [x] D.8 ASR local, chọn bằng số đo thật (2026-11-12): PhoWhisper-small qua `core.asr` (cắt đoạn 30 s, `device=auto`). Held-out WER 7,6%, entity 85,5%; faster-whisper small WER 8,8%, entity 67,5%. Chi tiết: [asr-benchmark.md](../../architecture/voice/asr-benchmark.md). So công bằng: audio hạ 16 kHz mono một lần, `language=vi`, temperature 0, không prompt mồi, đo khi model đã nạp.
- [x] D.10 Chấm WER / CER / entity (`eval/runners/score_asr.py`, `asr_report.py`), xong 2026-11-12 trên bộ team: `text` của `hypotheses.json` là kết quả ASR đã qua TN; trước khi gọi `wer_cer` đổi đáp án lẫn hypotheses về một dạng (ngàn → nghìn, "trăm lẻ" → "trăm linh", ghi vào `normalization_rule`); entity từ ITN trên ASR **thô**; alias chỉ tinh chỉnh trên nhóm chọn model, báo trên phiên còn lại (13 phiên ca khó là nhóm riêng không dùng để tinh chỉnh). Chờ audio D01–D04 để chấm thêm bộ `asr/` của BTC.
- [x] D.11 Nối vào harness (2026-11-12): `normalize_text` chạy trước che PII ở `respond_stream` và `perceive`; ASR entity 85,7% (bản cũ 52,8%); chat 0 entity bị mất ([../../architecture/input/input-pipeline.md](../../architecture/input/input-pipeline.md)).

**Yêu cầu M1 (đề C.1 + `DIEU-CHINH-DE.md` mục 8):** ASR local (không train; LLM được dùng API, ASR thì không); audio ≥ 40 cuộc / ≥ 1 giờ của team (TTS được phép), ≥ 2 miền; đo WER / CER / entity trên 12 hội thoại BTC (4 có nhiễu) cộng ≥ 20 file của team, công bố chuẩn hóa; entity (tiền, SĐT, exact match) quan trọng hơn WER; ITN bắt buộc; đầu ra ASR đi cùng harness với `customer_input_mode: asr_transcript`, thời gian ASR báo riêng; chuẩn hóa teencode / viết tắt / không dấu / code-switching (bộ ẩn có ca `customer_turns_asr`). Diarization, streaming, sửa lỗi ASR bằng từ điển là M2.

## E. Còn thiếu cho M2

Phần dataset M2 gộp vào một đợt sinh ~200 phiên cho bộ test mới (đã có `public`, `private_v1`, `private_v2`; xem [../../eval/how-to-run.md](../../eval/how-to-run.md)). Catalog giữ nguyên 40 SKU của BTC, nên dòng "≥ 100 SKU" không đạt (chấp nhận).

| Hạng mục M2 | Hiện có | Thiếu |
|---|---|---|
| Transcript ≥ 250 | 146 | ~105 phiên |
| Audio ≥ 100 cuộc / ≥ 3 giờ | 43 cuộc / 62 phút | ~60 cuộc / 2 giờ (làm hết 80 phiên hotline vẫn ~1,8 giờ, phải sinh thêm) |
| Khách đa phiên ≥ 60 / đa kênh ≥ 30 | 50 / 22 | 10 / 8 khách |
| 3 miền ở audio | 2 | giọng Trung (D.7) |
| Audio nhiễu ≥ 20% | 0% | D.6 |
| Persona M2 | ✅ có cả hai | — |
| Voice: diarization | có đáp án `segments.json` để chấm | model tách người nói |
| Voice: sửa lỗi ASR bằng từ điển | `lexicon.json` có cách đọc từng tên | dùng chiều ngược sau ASR (cùng chỗ ITN) |
| Voice: audio nhiễu, streaming | chưa; ZeroTTS stream được phía TTS (~90–170 ms tới âm thanh đầu) | ASR chịu nhiễu (`wer_noisy`), ASR streaming + VAD |
| Trích xuất: loại phản đối + cách xử lý, sentiment, cam kết | có một phần (`objection`, cam kết trong `observe.py`); chưa kiểm đủ theo đề | rà lại ba field, thêm "cách xử lý phản đối" |
| PII: tokenization, xóa 1 khách | `forget(customer_id)` cho bộ nhớ; có token hóa SĐT / địa chỉ | kiểm "xóa 1 khách" có xóa hết log, checkpoint, trace |

Thứ tự: làm xong D.8–D.11 cho M1; sinh thêm phiên một lần theo cùng một kế hoạch journey để bù 4 dòng dataset; chạy lại ba lệnh audio (`spoken`, `synth`, `ground_truth`) cho phiên hotline mới.
