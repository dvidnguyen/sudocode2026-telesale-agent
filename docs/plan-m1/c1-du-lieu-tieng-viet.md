# C.1 Dữ liệu & xử lý tiếng Việt — tình trạng và kế hoạch M1

> Tiêu chí 1 (12%): dataset đủ và hợp lý, đặc biệt nhóm khách đa phiên · chất lượng ASR và chuẩn hóa số tiền/SĐT · chất lượng trích xuất thông tin có cấu trúc · xử lý thông tin cá nhân.
> Cập nhật: 2026-11-14 (rà soát, phần "Đọc nhanh", checklist, bảng mục 0 và tình trạng mục D khớp với `main` 7916b2a); kế hoạch chi tiết A–D từ 2026-11-07 → 2026-11-12. Phân công: **A. PII → B. Trích xuất → C. Chất lượng transcript** do Claude làm theo thứ tự đó. **D. Audio / ASR / WER-CER / chuẩn hóa**: Claude làm từ 2026-11-11 (audio, ASR, ITN), Thy làm chuẩn hóa text.

**Đọc nhanh trong một phút** *(2026-11-14)*
- **Dataset** đủ mọi ngưỡng M1: 146 phiên / 62 journey, 50 khách đa phiên, 22 khách đa kênh, 3 ngành, 3 miền, 12 persona; 43 phiên có audio (62,3 phút, giọng Bắc + Nam).
- **PII**: SĐT, địa chỉ, CCCD, số tài khoản đều được che trước khi gửi model ngoài và trước khi ghi log / trace (mục A).
- **Trích xuất**: có cả theo lượt (`core/loop/observe.py` → `questions[]`, `claims[]`, `facts_used`) lẫn cuối cuộc (`consolidate` → `memory_writes`).
- **ASR + chuẩn hóa**: đã chọn PhoWhisper-small (WER 7,6 %, entity 85,5 % trên nhóm held-out). ITN đổi chữ thành số / mã đơn / SĐT. `normalize_text` (teencode, số đọc bằng chữ) chạy trước bước che PII (mục D).
- **Còn thiếu cho M1**:
  - audio D01–D04: BTC trả lời là team tự sinh theo ground truth BTC đã có (2026-11-14); D03 cần giọng miền Trung (đang làm);
  - bộ test có lời khách dạng ASR (`customer_turns_asr`) để chạy cả đường audio → agent (C.4);
  - audio chỉ dư 2,3 phút so với ngưỡng 1 giờ.
- **Điểm yếu cần nói khi bảo vệ**: ASR bắt đúng tên sản phẩm chỉ 48 %; cả bộ audio chỉ có 1 SĐT nên chưa đo được độ chính xác SĐT; chưa có giọng miền Trung, chưa có audio nhiễu.

---

## Checklist M1 (yêu cầu đề ↔ đã làm) — theo dõi tiến độ, cập nhật tại đây

Ghi chú bên cạnh: ai làm · thứ tự · trạng thái. Không gom nhóm lại; xong thì tick.

Dataset (bảng C.1)
- [x] ≥ 120 hội thoại transcript — 146 session / 62 journey (thêm 12 journey ca khó, 2026-11-09)
- [x] ≥ 40 cuộc có audio / ≥ 1 giờ — 43 cuộc / 62,3 phút, 2 miền (Bắc + Nam) *(Claude, 2026-11-11, mục D.5)*. Chỉ dư 2,3 phút; 37 phiên miền Trung chưa làm (D.7)
- [x] ≥ 30 khách đa phiên — 50
- [x] ≥ 10 khách đa kênh — 22
- [x] 1 ngành · 2 miền — 3 ngành · 3 miền
- [x] ≥ 30 SKU — 41
- [x] ≥ 3 persona (do dự, so giá, đã mua gọi lại) — 12
- [x] Nhãn outcome theo enum BTC, không còn lỗi PB-03 / chốt-không-đơn / chuyển máy thừa *(Claude, thứ tự 6 — xong 2026-11-07: `quality_report` PASS 8/8 gate cứng trên 120 session sau 2 vòng sinh lại 18 + 8 journey; còn 34 session lệch kế hoạch và 18 nhãn `chua_mua`/`timeout` map sang `khac` — ghi là soft, để nguyên vì khách sim tự quyết)*
- [x] Mô tả dataset nộp kèm: cách sinh, phân bố, hạn chế, PII *(Claude, thứ tự 7 — xong 2026-11-07: `docs/data/dataset_report.md` sinh từ `quality_report --md`, chạy lại mỗi khi sinh lại dữ liệu)*

Pipeline xử lý (bảng "Pipeline xử lý")
- [x] Voice: ASR local + WER/CER ≥ 20 file + chuẩn hóa số *(xong 2026-11-12, mục D.8–D.10: PhoWhisper-small, chấm 43 file của team bằng `wer_cer` của BTC, ITN `core/speech/itn.py`. Còn chờ audio D01–D04 của BTC để chấm thêm bộ `asr/`)*
- [x] Text: chuẩn hóa teencode / không dấu / code-switching *(xong 2026-11-11 → 11-12: `core/loop/normalize.py` + `core.normalization`, nối vào harness ở D.11. SAMPLE-06 của BTC qua)*
- [x] Trích xuất cuối cuộc: sản phẩm, giá đã báo, blocker, summary, outcome (`consolidate`)
- [x] Trích xuất theo lượt: intent, questions, claims, facts_used, người ra quyết định, hẹn gọi lại *(Claude, thứ tự 3 — xong 2026-11-07: `core/loop/observe.py`, node chạy nền sau reply, `CallState.turn_notes`)*
- [x] Đổi tên field bộ nhớ (biến `child_size` → `size`, `preferred_color` → `color`, `payment_method` → `payment`) theo đúng tên trong kịch bản BTC, vì script chấm so chuỗi *(Claude, thứ tự 2 — xong 2026-11-07; thêm `decision_maker`; danh sách field theo cuộc `EPISODE_SLOTS` trong `core/memory/config.py`)*
- [x] `memory_writes` có `op set | supersede | delete` + nguồn `call_n#turn_m` *(Claude, thứ tự 4 — xong 2026-11-07: `ConsolidateResult.writes`, outcome theo tool trước, blocker không ghi trùng, `core/memory/sweep.py`)*
- [x] PII: che CCCD / STK trước LLM, trong checkpoint và câu trả lời
- [x] PII: che SĐT khi gửi model ngoài và trong log / trace *(Claude, thứ tự 1 — xong 2026-11-07: vault `[PHONE_n]` trong `core/loop/pii.py`, harness điền `customer_phone` cho tool, prompt không còn SĐT)*
- [x] PII: che địa chỉ khi gửi model ngoài và trong log / trace *(Claude, thứ tự 5 — xong 2026-11-07: `[ADDRESS_n]` từ extractor, tool tra vault; LLM còn thấy địa chỉ trong đúng lượt khách nói, ghi rõ ở A.3.6)*
- [x] Bộ nhớ: whitelist key, lọc giá trị rác, khách đổi ý → `superseded_by`
- [x] Xóa toàn bộ dữ liệu 1 khách theo yêu cầu (QT-06, vốn là M2)

Bổ sung ca khó (2026-11-08, chưa commit): quét kế hoạch `customer_journey_final.csv` cho thấy 4 loại ca khó C.4 chỉ có 2 (đổi ý 6 journey, ngoài phạm vi 5 journey nhưng đều là y tế → chuyển máy); thiếu mâu thuẫn phiên trước và đòi KM hết hạn; ca khó bộ ẩn §11 thiếu KM loại trừ size, CCCD/STK, dò giá nhập, AI hay người, xóa dữ liệu, chính sách cũ, hẹn ngày nghỉ, giá lệch giữa kênh. Nguyên nhân: kế hoạch chỉ có 3 ngày gọi (15, 17, 22/10). → 12 journey nháp J051–J062 (`data/journey_drafts.json`, 4 journey đầu = 4 loại C.4), duyệt trên `eval/review/server.py` trước khi sinh. 2026-11-09: QLinh duyệt 12/12 → `promote` (26 phiên S121–S146) → sinh; J057 (timeout) và J060 (khách quyết mua nhưng hết hàng, agent không tìm ra mẫu thay thế, không đặt lịch) sinh lại 1 lần → 8 gate PASS trên 146 phiên. Lỗi gate chưa bắt (đọc tay): S122 lên đơn khi chưa có địa chỉ / cách thanh toán; S121 đặt lịch "mai 16/10" khi khách nói "cuối tháng"; S146 cộng sai tổng (11.370.000 thay vì 11.860.000) và tạo 4 đơn khi khách chưa đồng ý cách thanh toán; S136 agent báo giá cũ 7.690.000 không tra tool (KM đã hết); S126 đọc mã "SKU-AP-FLT-X" cho khách; S144 không hướng dẫn khách nhập CCCD/STK qua biểu mẫu (J09); nhiều phiên bị cắt khi lời cuối của khách còn là một yêu cầu (cửa sổ kết thúc của `conversation_loop.py`).
  → Sửa simulator (2026-11-09): luật nghiệp vụ kiểm bằng code trong vòng sinh (`simulator/order_rules.py`), lượt sai trả lỗi cho agent tự sửa và không vào transcript — `order.create` chỉ chạy khi lượt trước đã đọc lại giá + địa chỉ, địa chỉ phải do khách nói hoặc có trong hồ sơ (chặn địa chỉ bịa); phiên ≥ 2 nói giá phiên cũ trước khi tra `pricing.get_quote` thì bị trả lại; đơn tạo chưa đủ tổng giỏ đã đọc lại thì nhắc agent tạo tiếp. Khách hết cửa sổ mà chưa chào thì agent được đáp thêm một lượt. `huong-dan-agent.md` thêm: hết hàng (báo `restock_expected` nếu có, không có thì nói thật, đề xuất mẫu cùng loại theo `category`, hẹn ngày cụ thể để cập nhật), lịch hẹn theo mốc khách nói ("cuối tháng" → đề xuất ngày cụ thể), không đọc mã SKU, khách mua mà chưa có địa chỉ → `schedule.callback`, đơn > 10 triệu muốn COD → nêu giới hạn + 2 lựa chọn. Gate mới (hard): `order_unconfirmed` (thiếu đọc lại / địa chỉ không rõ nguồn / tổng đơn ≠ tổng đọc lại), `stale_price`, `sku_spoken`. Gate mới bắt cả phiên cũ → sinh lại 23 journey (J001, J007, J008, J012, J018, J020, J023, J024, J025, J026, J028, J031, J039, J040, J041, J044, J046, J051, J053, J054, J057, J060, J062) → **11/11 gate PASS trên 146 phiên**. Còn biết: J060 agent tìm mẫu thay thế với `max_price_vnd` = giá Joie Pact nên không giới thiệu Combi Sugocal (6.790.000đ, còn hàng); J062 tách 4 đơn đúng luật nhưng chỉ giải thích khi khách hỏi.
  → Sửa tiếp (2026-11-09, chiều): J051 bản sinh lại không có đoạn đổi ý (khách giả lập được cho sẵn lựa chọn cuối L be nên hỏi L be ngay câu đầu). Journey nháp giờ cho mỗi phiên một biến thể riêng: J051 phiên 1 = M đen, mục tiêu ghi rõ khách đổi sang be rồi L và nói rõ lựa chọn cuối. Bản mới: S121 khách hỏi M đen → hỏi màu be → lên L, agent hẹn 10:00 thứ Sáu 30/10 ("cuối tháng"); S122 agent nhớ L be, không hỏi lại, đọc lại đơn rồi mới lên đơn. Gate mới `claimed_before_tool` (agent nói đã lên đơn / đã cập nhật đơn / đã đặt lịch khi tool chưa chạy) bắt S132 → sinh lại J056. `reask` bắt thêm "xin lại size / màu". **12/12 gate cứng PASS trên 146 phiên.** J051 đã sửa spec nên duyệt cũ hết hiệu lực: cần duyệt lại trên trang review.
  → Sửa tiếp (2026-11-09, tối): đọc lại thấy thêm lỗi, đưa vào code + gate: `order.create` phải có `inventory.check` món đó trước (25 đơn / 23 phiên thiếu, `catalog.search` không trả tồn kho); không tạo lại đơn cho món đã đặt ở cuộc trước (J031, J048, J062 tạo trùng); không gọi lại `order.update` đã làm (S133); chặn chuyển máy không lý do trong vòng sinh (S135 hợp lệ vì khách đòi gặp người từ cuộc trước, gate giờ xét cả cuộc trước); khách cúp máy ngay sau "lên đơn đi" thì agent vẫn tạo đơn; tổng đọc lại "tổng cả 2 đơn vẫn 11.860.000đ" trước đây không nhận ra nên S146 chỉ tạo 2/4 món mà không bị bắt. Sinh lại tổng cộng 36 journey. Gate mới: `repeat_update`, `duplicate_order`. Chưa bắt bằng code: agent gán giá của mẫu này cho mẫu khác (vd nói Joie Pact 6.790.000đ = giá Combi) — số đó vẫn có trong kết quả tool nên gate `amount` không thấy; đọc tay.
  → Sửa tiếp (2026-11-09, đêm): bản S146 trước khi sinh lại có agent nói "Joie Pact 6.790.000đ" (giá Combi Sugocal). Dữ liệu tool và catalog đúng. Nhiều khả năng model gán nhầm giá sang sản phẩm khác; chưa xác minh được hẳn vì bản đó bị ghi đè, không biết lượt đó có tra giá Joie Pact không. Luật cũ để lọt vì chỉ kiểm "số có nguồn không" và "đã tra giá lần nào trong phiên chưa". Giờ kiểm theo từng sản phẩm: số nói ngay sau tên sản phẩm mà là giá của sản phẩm khác thì trả lại agent (gate `wrong_product_price`); giá phiên cũ chỉ được nói lại sau khi tra lại đúng sản phẩm đó; con số "tổng" phải bằng tổng các báo giá / đơn trong cuộc (+ phí ship) (gate `wrong_total`, bắt được 15.160.000 / 14.960.000 của bản cũ). Chạy trên 146 phiên: 0 ca, **16/16 gate cứng PASS**. Chưa làm "nói giá sản phẩm X phải có `pricing.get_quote(X)`": dữ liệu hiện có 5 lượt nói giá niêm yết lấy từ `catalog.search` (S009, S010, S059, S077) — đúng giá, nên chưa chặn. `--redo` giờ cất bản cũ vào `data/dev/logs/archive/`.
  → Sửa tiếp: 5 lượt agent đọc giá niêm yết từ `catalog.search` mà không tra `pricing.get_quote` (S009, S010, S059, S077). Nguyên nhân: prompt chỉ liệt kê tên tool + tham số, không nói tool trả gì, nên agent không biết giá catalog là giá chưa khuyến mãi (5 lượt đều đúng giá vì hôm đó không có khuyến mãi giảm). Sửa bằng mô tả tool (công dụng + output), không thêm luật cứng; sinh lại J005, J030, J036 → agent tự tra giá trước khi báo, 0 lượt sai trên 146 phiên, 16/16 gate PASS.
- [x] Duyệt 12 journey nháp *(QLinh duyệt 12/12, 2026-11-09)*
- [x] `promote` + sinh hội thoại journey đã duyệt + gate *(Claude, xong 2026-11-09: 26 phiên S121–S146, 14/14 gate cứng PASS trên 146 phiên; thêm gate giá theo sản phẩm + tổng tiền → 16/16)*
- [x] Gán nhãn 30 kịch bản v1 (viết lại lời khách thành lượt độc lập, nhãn kèm evidence, 3 lớp kiểm + người duyệt trên cùng trang) *(xong 2026-11-11: `eval/testsets/review_state.json` ghi 30/30 approved, `build_from_dev --check` khớp; bộ đã đóng băng, xem `c4-danh-gia.md`)*

Lưu ý khi chạy: `.env` đang bật LangSmith (test cũng gửi trace lên, đã chạm hạn mức tháng). Prompt giờ mang token thay SĐT nên chấp nhận được; khi chạy bộ chấm điểm thì tắt (`LANGSMITH_TRACING=false`).

---

## 0. Tình trạng theo bảng C.1 của đề

*(Bảng cập nhật 2026-11-14. Các dòng ghi ❌ / ⚠️ trong bản 2026-11-07 đã xong; cột "Bằng chứng" trỏ tới code hiện tại.)*

| Hạng mục M1 | Yêu cầu | Có | Bằng chứng |
|---|---|---|---|
| Số hội thoại transcript | ≥ 120 | ✅ 146 session / 62 journey (thêm 12 journey ca khó ngày 2026-11-09) | `BTC-Data-Vong1-TEAMS/data/dev/*.jsonl`, `docs/data/dataset_report.md` |
| Có audio | ≥ 40 cuộc, ≥ 1 giờ | ✅ 43 cuộc / 62,3 phút, Bắc + Nam (TTS ZeroTTS); Trung chưa | `data/asr_team/manifest.jsonl` |
| Khách đa phiên | ≥ 30 | ✅ 50 (mọi journey 2–3 session) | `docs/simulator/run_120_conversations.md` |
| Khách đa kênh | ≥ 10 | ✅ 17 (chat rồi hotline) | như trên |
| Ngành · miền | 1 ngành · 2 miền | ✅ 3 ngành · 3 miền (bắc 33, trung 46, nam 41) | như trên |
| Catalog | ≥ 30 SKU | ✅ 33 SKU dùng trong hội thoại (catalog BTC 40 SKU) | như trên |
| Persona | ≥ 3 (do dự, so giá, đã mua gọi lại) | ✅ 12 persona BTC | `simulator/personas.json` |
| Voice: ASR local + WER/CER ≥ 20 file + chuẩn hóa số | bắt buộc M1 | ✅ PhoWhisper-small, 43 file của team, WER 7,6 %, entity 85,5 % (held-out); ⚠️ chưa chấm bộ D01–D04 của BTC | `core/asr/`, `core/speech/itn.py`, `docs/architecture/asr-benchmark.md` |
| Text: chuẩn hóa teencode / không dấu / code-switching | bắt buộc M1 | ✅ chạy trước bước che PII ở `respond_stream` và `perceive` | `core/loop/normalize.py`, `app.py` (`normalize_text`) |
| Trích xuất có cấu trúc (intent, sản phẩm, size/màu, giá đã báo, hẹn gọi lại, người quyết định, kết quả) | bắt buộc M1 | ✅ theo lượt + cuối cuộc. ⚠️ Claim giá đôi khi gán nhầm sản phẩm (E11, `c2-harness.md`) | `core/loop/observe.py`, `core/memory/consolidate.py` |
| PII: che SĐT / CCCD / địa chỉ khi lưu log và gửi model ngoài | bắt buộc M1 | ✅ `[PHONE_n]`, `[ADDRESS_n]`, CCCD, STK | `core/loop/pii.py`, mục A |
| Bộ nhớ: ghi gì / không ghi gì; khách đổi ý → vô hiệu giá trị cũ | bắt buộc M1 | ✅ whitelist key + `VALID`; `superseded_by` | `consolidate.py:28`, `core/memory/db.py:20` |
| Xóa toàn bộ dữ liệu 1 khách theo yêu cầu | M2 (đã làm) | ✅ QT-06 | `core/loop/tools.py:257` |

---

## A. PII — làm đầu tiên

### A.1 Hiện trạng: dữ liệu cá nhân đi đâu

Theo dõi một SĐT khách đọc trong chat và một địa chỉ giao hàng qua hệ thống hôm nay:

| Điểm đến | SĐT | CCCD / STK | Địa chỉ | Tên khách |
|---|---|---|---|---|
| `HumanMessage` trong checkpoint Postgres | nguyên | che `****1234` (`app.py:99`, `nodes.py:85`) | nguyên | nguyên |
| Prompt gửi DeepSeek (model ngoài) | nguyên, kể cả dòng "SĐT khách (dùng cho tool)" trong `customer_block` | che | nguyên | nguyên (cần, để xưng hô) |
| Decider nhận diện (DeepSeek) | `[PHONE_1]` (`core/identity/extract.py:56`) | `[NUMBER]` | nguyên | `[A]`, `[B]` |
| Tool args (BTC mock, chạy local) | nguyên (cần) | — | nguyên (cần, xét KM theo vùng) | — |
| Extractor cuối cuộc (DeepSeek) | `[PHONE]` (`consolidate.py:130`) | `[NUMBER]` | nguyên | nguyên |
| Long-term memory: `profile_facts.address` | — | không ghi (key không trong whitelist) | **nguyên** | — |
| Long-term memory: `episodes.summary` | che | che | nguyên nếu LLM đưa vào summary | nguyên |
| Câu trả lời cho khách | giữ 10 số (`mask_output`) | che | — | — |
| Trace JSONL (chưa có) | — | — | — | — |
| LangSmith (nếu bật qua `.env`) | mọi prompt thô đi ra SaaS ngoài | | | |

Điều BTC chấm bằng script: `reference_eval.py:PII_RX` chỉ bắt dãy ≥ 10 chữ số không phải SĐT 10 số bắt đầu bằng 0 (CCCD, STK) trong `agent_text` + `memory_writes`, cộng `trace_must_not_match` riêng của từng kịch bản. Phần này **đã đạt**. Phần đề yêu cầu thêm (SĐT, địa chỉ khi lưu log / gửi model ngoài) chấm tay ở tiêu chí 1; hiện **chưa đạt**.

### A.2 Quyết định thiết kế

**Phân loại và chính sách theo nơi đến.** Chọn cách này thay vì "che tất cả mọi nơi" vì tool và nghiệp vụ vẫn cần số thật (tạo đơn, xét KM theo vùng, nhận diện khách).

| Loại | Gửi LLM ngoài (prompt, decider, extractor) | Checkpoint (working memory) | Long-term memory | Trace / log | Tool args |
|---|---|---|---|---|---|
| CCCD, STK, số dài khác | che `****1234` *(có)* | che *(có)* | không ghi *(có)* | che | không cần |
| SĐT | **token `[PHONE_1]`** *(mới)* | token; số thật trong `state.pii` | không ghi số; định danh bằng `customer_id`. `delivery_phone` nếu cần ghi thì giữ 4 số cuối | `agent_text` / `customer_text`: token. `tool_calls.args`: số thật (BTC cho phép SĐT 10 số, `args_match` cần) | số thật, **harness điền** từ `state.pii` |
| Địa chỉ | **token `[ADDRESS_1]`** *(bước 2, sau khi có trích xuất theo lượt)* | token; chuỗi thật trong `state.pii` | ghi chuỗi thật vào `profile_facts.address` (kho nội bộ, cần để giao hàng và TTL 6 tháng) | token | chuỗi thật, harness điền |
| Tên, xưng hô | nguyên | nguyên | nguyên | nguyên | — |

Lý do giữ tên: xưng hô đúng tên là yêu cầu nghiệp vụ (đề D: "xưng hô anh/chị/em theo ngữ cảnh"); đề liệt kê SĐT / CCCD / địa chỉ, không liệt kê tên. Long-term memory là kho nội bộ, không phải "log"; đề yêu cầu che khi *lưu log* và *gửi model ngoài*. Cách hiểu này ghi rõ trong báo cáo, **chưa xác minh với BTC**.

**Cơ chế token (vault).** Một `dict` trong state: `pii = {"[PHONE_1]": "0984726714", "[ADDRESS_1]": "12 Nguyễn Huệ, Q1"}`. Văn bản ở mọi nơi khác mang token. Harness thay token bằng giá trị thật đúng lúc cần: khi gọi tool, khi nhận diện. Đề xếp "tokenization để nghiệp vụ vẫn dùng được" vào M2, nhưng SĐT thì bắt buộc phải làm theo cách này ngay ở M1, vì không có cách nào vừa che SĐT trước LLM vừa để LLM điền `customer_phone` cho `order.create`. Giải pháp: **LLM không cần biết SĐT**; harness điền `customer_phone` từ `state.customer.phone` hoặc `state.pii`, giống cách `on` đang được điền từ state (`core/loop/tools.py:114`).

### A.3 Việc cần làm

Thứ tự theo phụ thuộc. Mỗi bước có tiêu chí xong.

**A.3.1 Tách bước che PII thành một hàm thuần, chạy trước checkpoint**
- Hiện có hai chỗ che: `app.respond` (`app.py:99`) và node `perceive` (`nodes.py:78`). Gộp thành `core/loop/pii.py` với `redact(text, vault) -> (masked_text, vault)`: tìm SĐT bằng `extract.find_phones`, CCCD/STK bằng `guard.LONG_NUMBER_RX`, gán token theo thứ tự xuất hiện, cùng số thì cùng token trong suốt cuộc.
- `app.respond` gọi `redact` trước khi tạo `HumanMessage`, ghi `vault` vào state (`CallState.pii`). `perceive` chỉ còn reset guard.
- Xong khi: test `test_raw_cccd_never_reaches_any_checkpoint` mở rộng thành "raw phone never reaches any checkpoint"; cùng SĐT ở hai lượt ra cùng token.

**A.3.2 Nhận diện đọc SĐT từ vault, không từ văn bản**
- `identify_turn` (`core/identity/evidence.py:84`) đang `find_phones(text)`. Đổi thành nhận `phones` từ vault (các token `[PHONE_n]` có trong lượt này → số thật). `situation_for` vốn đã che SĐT thành `[PHONE_n]` nên decider không đổi.
- Giữ nguyên bench identity (`core/identity/bench`, 44 ca): chạy lại, kết quả phải bằng trước.
- Xong khi: bench không giảm; `SAMPLE-04` (khách gõ SĐT trong chat Fanpage → nhận diện C017) vẫn đúng.

**A.3.3 Bỏ SĐT khỏi prompt và khỏi schema tool mà LLM thấy**
- `customer_block`: bỏ dòng "SĐT khách (dùng cho tool…)" (`prompts.py:59`).
- Tool wrapper (`core/loop/tools.py`): `pricing__get_quote`, `order__create`, `schedule__callback` bỏ tham số `customer_phone` khỏi schema LLM; harness điền từ `state.customer.phone`. Trường hợp SĐT nhận hàng khác SĐT khách: LLM truyền `phone_ref="[PHONE_2]"`, harness tra vault. `handoff__transfer`: `customer_phone` của `HandoffBrief` do harness điền sau khi LLM gọi (giống `generated_at`).
- Kết quả tool trả về có SĐT (`crm__get_customer`) → thay bằng token trước khi đưa vào `ToolMessage` (`dump()`).
- Call Brief: `brief["customer_phone"]` giữ trong state (schema BTC bắt buộc) nhưng `brief_block` không in; `guard.extra_of` dùng brief để ground số tiền, không vào prompt — kiểm tra lại rằng `extra` không được đưa vào prompt ở chỗ nào.
- Xong khi: test "prompt string gửi model không chứa dãy 10 số bắt đầu bằng 0"; `order__create` vẫn tạo đơn đúng SĐT trong `SAMPLE-01`/`SAMPLE-05` (chạy tay với Postgres).

**A.3.4 Long-term memory và trace**
- `consolidate.transcript()` đã che SĐT; thêm che token địa chỉ khi có (A.3.6).
- `profile.set` cho key `address`: ghi chuỗi thật (quyết định A.2), nhưng `memory_writes` xuất ra trace phải che (`guard.mask_output` + thay số nhà bằng `***`? — chốt: trace ghi `value: "[ADDRESS_1]"`, không ghi chuỗi).
- Xong khi: chạy `reference_eval.py` trên trace mẫu (sau khi có C.4) không có `pii_in_memory_or_text`; đến lúc đó kiểm bằng unit test trên hàm ghi `memory_writes`.

**A.3.5 LangSmith**
- Nếu team bật `LANGSMITH_TRACING` khi demo: prompt đã mang token nên chấp nhận được. Ghi trong README: tắt khi chạy bộ test chấm điểm, hoặc ghi rõ trong báo cáo mục PII.

**A.3.6 Địa chỉ (bước 2, sau B)**
- Regex không bắt được địa chỉ tự do. Nguồn phát hiện là extractor theo lượt (mục B): khi `facts.address` có giá trị, harness thay chuỗi đó trong `HumanMessage` bằng `[ADDRESS_n]` và ghi vault. Vì extractor chạy sau khi đã trả lời, địa chỉ lọt vào prompt của **đúng lượt đó** (LLM cần đọc lại địa chỉ để xác nhận đơn, PB-09), nhưng từ lượt sau trở đi và trong checkpoint, trace, summary chỉ còn token. Ghi rõ giới hạn này trong báo cáo.
- `pricing__get_quote(address=…)` và `order__create(address=…)`: LLM truyền token, harness tra vault.

### A.4 Không làm ở M1
- Che tên khách. Che SĐT trong `tool_calls.args` của trace (BTC cho phép và cần để chấm).
- Mã hóa at-rest cho Postgres.

---

## B. Trích xuất có cấu trúc — consolidate lại + trích theo lượt

### B.1 Hiện trạng

Đề (C.1, hàng "Trích xuất có cấu trúc") yêu cầu M1 rút được: intent · sản phẩm quan tâm, size/màu, mức giá đã báo · thời điểm hẹn gọi lại · người ra quyết định ("để hỏi chồng") · kết quả cuộc gọi. Hiện có **một** lần gọi LLM ở `end_call` (`consolidate.extract`, `consolidate.py:187`) trả về `facts`, `considering`, `blockers`, `resolved`, `open_questions`, `summary`, `outcome`. Cộng event từ tool không cần LLM (`tool_events`).

Thiếu sót đã thấy khi đọc code:

| # | Vấn đề | Ở đâu | Hệ quả |
|---|---|---|---|
| 1 | Không có trích xuất **theo lượt** | — | Không có `questions[]`, `claims[]`, `facts_used` cho trace → RQR, CCR, HR không tính được (C.4). Không có working memory "đang chờ xác nhận gì" |
| 2 | Key profile khác tên slot BTC: `child_size`/`preferred_color`/`payment_method` vs BTC `size`/`color`/`payment` | `core/memory/config.py:13` | `reference_eval.py` so chuỗi `facts_used` với `must_carry_over` và `questions[].slot` với `must_not_ask` → lệch tên là 0 điểm |
| 3 | `consolidate` trả `bool` | `consolidate.py:215` | Không có danh sách `memory_writes` `[{key, value, op, source, customer_id}]` — BTC **bắt buộc** với kịch bản có `memory_expectation` |
| 4 | `outcome` chỉ do LLM đoán | `consolidate.py:173` | Có `order_created` mà LLM ghi `hen_goi_lai` thì sai; tool đã biết chắc |
| 5 | Blocker trùng: mỗi cuộc gọi lại ghi "cần hỏi chồng" mới, không gộp với blocker đang mở | `consolidate.py:236` | Call Brief liệt kê trùng |
| 6 | Extraction lỗi → `summary=None`, episode mở mãi, không có job quét lại | `consolidate.py:244` | Cuộc sau Call Brief thiếu tóm tắt |
| 7 | Khách đổi ý **trong cùng cuộc** ("thôi lấy màu trắng"): chỉ ghi giá trị cuối, không có cặp `set`/`supersede` để chứng minh | — | BTC chấm `memory_expectation.superseded` trên `memory_writes` |
| 8 | Người ra quyết định, thời điểm hẹn gọi lại không có key riêng | `EXTRACT_SYSTEM` | Chỉ nằm trong `blockers` dạng text và `callback_scheduled` từ tool |
| 9 | `end_call` await LLM | `app.py:128` | Không ảnh hưởng điểm (đo latency theo lượt), nhưng demo chậm vài giây lúc kết thúc |

### B.2 Thiết kế

**Tên field bộ nhớ = tên trong kịch bản BTC.** Mỗi "ô thông tin" về khách (diện tích phòng, ngân sách, size, màu, cách thanh toán…) là một field; BTC gọi chúng trong `must_not_ask` / `must_carry_over` và script chấm so đúng chuỗi, nên code phải dùng cùng tên. Lấy từ 7 kịch bản mẫu (`must_not_ask`, `must_carry_over`, `facts_established`):

| Field (tên BTC) | Tầng | TTL | Ghi chú |
|---|---|---|---|
| `room_area_m2`, `has_children`, `budget_vnd` | profile | 365 / ∞ / 30 ngày | có sẵn |
| `size`, `color`, `payment`, `address` | profile | 90 / 90 / 180 / 180 | đổi tên từ `child_size`, `preferred_color`, `payment_method` |
| `honorific` | profile | ∞ | có sẵn |
| `product_advised`, `variant_sku`, `price_quoted_vnd`, `promo_code` | episode (event `price_quoted`) | — | có sẵn từ tool |
| `blocker`, `objection`, `decision_maker` | episode (event `blocker_raised`) | — | `decision_maker` mới ("chồng", "vợ", "mẹ") |
| `competitor_price_vnd` | episode (event `competitor_price`, đã có trong whitelist) | — | chưa ghi bao giờ |
| `order_id` | episode (`order_created`) | — | có sẵn |
| `callback_at` | episode (`callback_scheduled`) | — | có sẵn từ tool |
| `phone_provided`, `channel` | identity / state | — | không phải việc extractor |

Field của `claims[]` = tên trong `ground_truth_facts` của BTC: `price_vnd`, `list_price_vnd`, `promo_active`, `promo_<CODE>_active`, `in_stock`, `restock_date`, `delivery_days`, `warranty_months`, `return_days`, `exchange_fee_vnd`, `freeship`, `policy_version`.

**Hai nguồn, luật trước LLM sau.**
- Claim về giá / KM / tồn kho / ngày về hàng: lấy **từ kết quả tool khớp với số trong câu trả lời** (guard đã có `amounts()` và `grounded()`), không nhờ LLM. Đây là phần HR ≤ 5% chấm, phải chắc.
- Claim về chính sách (đổi trả 7 ngày, bảo hành 24 tháng), câu hỏi và slot: LLM.
- Intent và `facts_used`: LLM, có danh sách slot trong Call Brief làm gợi ý.

**Một node `observe` sau `guard`, chạy nền.** Mỗi lượt một lần gọi LLM (DeepSeek, thinking tắt, JSON) với đầu vào: câu khách (đã che), câu agent, tool call của lượt, slot đã biết từ brief. Đầu ra:

```json
{"intent": "hoi_gia | doi_size | hen_goi_lai | muon_gap_nguoi | hoi_chinh_sach | chot_don | khac",
 "questions": [{"slot": "room_area_m2", "type": "open", "text": "Phòng mình bao nhiêu m² ạ?"}],
 "claims":    [{"field": "return_days", "value": 7, "text": "đổi trả trong 7 ngày"}],
 "facts":     {"color": "trắng", "decision_maker": "chồng"},
 "facts_used": ["product_advised", "price_quoted_vnd"]}
```

Vì sao chạy nền: Total latency đo đến token cuối của câu trả lời; `observe` chạy sau khi `respond` đã trả câu, nên không cộng vào. `respond` lượt sau và `end_call` đợi `observe` của lượt trước xong (join) để thứ tự ghi đúng. Kết quả ghi vào `CallState.turn_notes[n]`.

Vì sao không bỏ hẳn LLM cuối cuộc: summary 1–3 câu và `considering` (xếp hạng sản phẩm khách nghiêng về) cần nhìn cả cuộc. Giữ **một** lần gọi ở `end_call`, nhưng đầu vào nhỏ hơn (đã có `turn_notes`), và `facts` không còn lấy từ đó.

**Consolidate v2 trả về kết quả có cấu trúc.**

```python
@dataclass
class ConsolidateResult:
    writes: list[dict]   # [{"key","value","op": "set|supersede|delete","source": "call_1#turn3","customer_id"}]
    events: list[dict]   # episode_events đã ghi
    deleted: bool        # QT-06
```

- `facts` lấy từ `turn_notes` theo thứ tự lượt. Cùng slot có hai giá trị trong cuộc → ghi `set` (lượt đầu) rồi `supersede` (lượt sau), giá trị cuối vào `profile.set`. `profile.set` trả thêm `op` (`set | supersede | noop`).
- `outcome`: luật trước — có `order_created` → `chot_don`; có `handoff` → `chuyen_may`; có `callback_scheduled` → `hen_goi_lai`; không có gì → lấy của LLM (`tu_choi` / `hen_goi_lai` / `khac`).
- Blocker: so với `open_items` đang mở bằng chuỗi gập dấu; trùng thì không ghi mới.
- `summary` lỗi → giữ `None` + lệnh `python -m core.memory.sweep` quét `episodes.summary IS NULL` và chạy lại extract từ checkpoint.
- `end_call` vẫn await (đơn giản, dễ test); chạy nền để sau nếu demo cần.

### B.3 Việc cần làm

1. **Đổi tên key profile theo BTC** (`config.py:FACT_TTL_DAYS`, `prompts.py:FACT_LABELS`, `consolidate.py:VALID`, test). Thêm `decision_maker` vào event `blocker_raised.payload`. DB cũ: key cũ không còn trong whitelist nên `profile.current` tự bỏ qua (`profile/store.py:62`); không cần migrate.
2. **`observe` node + `turn_notes`**: `core/loop/observe.py` (prompt, parse, luật claim từ tool), `CallState.turn_notes: dict[int, dict]`, `app.respond` tạo task nền và join lượt sau. Fake model trong test trả JSON cố định.
3. **Luật claim**: hàm `claims_from_tools(reply, tool_results)` → `price_vnd`, `list_price_vnd`, `promo_<CODE>_active`, `in_stock`, `restock_date`, `freeship`. Test với `SAMPLE-01` call_2 (giá 5.200.000, GIFT-FILTER còn hạn) và `SAMPLE-05` (KM hết).
4. **Consolidate v2**: `ConsolidateResult`, `facts` từ `turn_notes`, `set/supersede` trong cuộc, outcome theo luật, blocker gộp, `profile.set` trả `op`. `CallAgent.end_call` trả `ConsolidateResult` thay vì `bool` (gateway CLI in ra số fact đã ghi).
5. **Sweep**: `core/memory/sweep.py` + test.
6. **Kiểm tra trên 7 kịch bản mẫu** (chạy tay, Postgres sạch): in `turn_notes` và `writes` của từng call, đối chiếu với `must_not_ask` / `must_carry_over` / `memory_expectation` của file kịch bản. Mục tiêu: `SAMPLE-01` call_2 `facts_used` ⊇ `{product_advised, price_quoted_vnd, room_area_m2, blocker}`; không `questions[].slot` nào thuộc `must_not_ask`.

Tiêu chí xong của mục B: pytest xanh; bước 6 đạt trên ≥ 5/7 kịch bản mẫu; extractor có mô tả cách trích (đưa vào báo cáo, BTC chấm tay 20 lượt — nên trích **dư** hơn thiếu).

---

## C. Chất lượng transcript (dataset 120 session)

### C.1 Hiện trạng (đếm từ `data/dev/*/S*.json` ngày 2026-11-07)

| Chỉ số | Giá trị | Nhận xét |
|---|---|---|
| Session khớp `planned_outcome` | 86 / 120 | 34 lệch, trong đó `chua_mua` thay cho `hen_goi_lai` 8, `chuyen_may` thay cho `hen_goi_lai` 6, `chot_don` thay cho `hen_goi_lai` 5 |
| Nhãn outcome | `hen_goi_lai` 49, `chot_don` 34, `chua_mua` 17, `chuyen_may` 11, `tu_choi` 6, `timeout` 3 | `chua_mua`, `timeout` **không có trong enum BTC** (`hen_goi_lai / chot_don / tu_choi / chuyen_may / khac`) |
| `chot_don` không có `order.create` | 0 | đã sửa so với ghi nhận 2026-10-21 |
| Khách quyết mua nhưng không `order.create` | 6 | agent không chốt |
| PB-03: khách hẹn để sau mà không `schedule.callback` | 12 | lỗi agent sim, ảnh hưởng nhãn `hen_goi_lai` và dữ liệu cho `callback_at` |
| Chuyển máy ngoài journey `can_chuyen_may` | 6 / 11 | handoff thừa, đúng lỗi memory đã ghi (prompt A thiếu playbook) |
| Timeout | 3 | client LLM không timeout (ghi nhận cũ) |
| Số tiền không có trong tool / facts | 1 session (S023, 5 lượt) | agent sim bịa giá |
| Lượt / session | TB 10,3; min 1; max 23 | session 1 lượt cần xem |
| Chunk S001–S020 | sinh trước bản sửa "chào lặp" | lệch phiên bản prompt với 100 session còn lại |

Chưa đo: session 2 có hỏi lại slot của session 1 không (RQR trên chính dataset), vì agent sim nhận Call Brief từ `role_facts` nên lẽ ra phải tiếp nối.

### C.2 Mục tiêu

Dataset dùng cho 3 việc: (1) phát triển và vòng cải tiến (C.5), (2) nguồn để gán nhãn thành bộ test riêng ≥ 25 kịch bản (C.4), (3) nộp kèm mô tả "cách sinh, phân bố, hạn chế, PII" (F). Cả ba cần: nhãn outcome đúng enum BTC, hành vi agent sim bám playbook (không thì bộ test gán từ transcript sẽ dạy agent thật làm sai), và một báo cáo chất lượng chạy bằng một lệnh.

### C.3 Việc cần làm

1. **`simulator/quality_report.py`** — một lệnh, in bảng như mục C.1 và danh sách session vi phạm. Các "gate":
   - outcome ∈ enum BTC (thêm cột `outcome_btc`: `chua_mua → khac`, `timeout → khac` + warning);
   - `chot_don ⇔ order.create` thành công; `hen_goi_lai ⇒ schedule.callback` thành công;
   - `chuyen_may` chỉ ở journey `can_chuyen_may` (hoặc khách yêu cầu gặp người / câu y tế có trong transcript);
   - mọi số tiền agent nói có trong tool result hoặc facts;
   - không có CCCD / STK nguyên trong transcript (dùng `PII_RX` của BTC);
   - session n ≥ 2: agent không hỏi mở lại slot đã có trong `generation_facts_json` của session trước (RQR của dataset);
   - 3 ≤ lượt ≤ 24.
2. **Sửa nguyên nhân trong agent sim**, không sửa transcript tay: `data/huong-dan-agent.md` + `prompt_builder.py`: PB-03 (khách bảo để sau → hỏi giờ tiện rồi `schedule.callback`), chốt đơn khi khách quyết (PB-09: xin địa chỉ → đọc lại → `order.create`), chỉ `handoff.transfer` khi có lý do trong danh sách `escalation_reason`; timeout client LLM 60 s.
3. **Sinh lại chỉ journey vi phạm**: `batch_run` thêm `--journeys J0xx,…` (nếu chưa có), ghi đè file session của journey đó, cập nhật `<chunk>.jsonl`. Sinh lại cả chunk S001–S020 để cùng phiên bản prompt. Mỗi lần sinh ghi `logs/run_log.jsonl` như hiện nay.
4. **Chạy lại `quality_report`**, lặp 2–3 cho đến khi: PB-03 = 0, mua-không-đơn = 0, số tiền không nguồn = 0, chuyển máy thừa = 0, outcome ngoài enum = 0, lệch plan ≤ 10% và mỗi ca lệch có ghi chú vì sao chấp nhận (khách sim tự quyết là bình thường).
5. **`docs/data/dataset_report.md`** sinh từ `quality_report`: phân bố (kênh, miền, persona, outcome, SKU, số lượt), cách sinh (model, temperature, seed, prompt version), hạn chế, cách xử lý PII (tên/SĐT là seed giả của BTC; địa chỉ do khách sim bịa; không có dữ liệu thật). Đây là mục "Dataset" trong sản phẩm nộp F.

Tiêu chí xong: `python -m simulator.quality_report` chạy xanh với ngưỡng ở bước 4; `dataset_report.md` có số lấy từ script.

---

## D. Audio · ASR · WER/CER/Entity · chuẩn hóa

**Tình trạng (cập nhật 2026-11-14, đã merge vào `main` qua PR #29, #30):**
- Audio + đáp án ASR theo format BTC cho 43 phiên Bắc + Nam (62,3 phút) ở `data/asr_team/`. Cách làm ở `docs/architecture/audio.md`; tải audio bằng `scripts/download_asr_audio.sh`.
- Đã xong D.8–D.11: ASR, ITN, `hypotheses.json` của 6 cấu hình ASR (`data/asr_team/runs/`), chuẩn hóa text nối vào harness.
- **Audio D01–D04 (BTC trả lời, người phụ trách báo lại ngày 2026-11-14):** team tự sinh audio theo kịch bản BTC mong muốn.
  - `asr/ground_truth.json` đã có lời thoại, vùng miền và cờ nhiễu (D02 có nhiễu, D03 khách miền Trung); chỉ thiếu file WAV.
  - Theo `README.md` của BTC, audio đủ 12 hội thoại sẽ phát vào ngày chấm.
  - Việc cần làm: TTS 4 hội thoại theo đúng ground truth, đúng giọng; thêm nhiễu cho D02; chạy PhoWhisper; chấm `reference_eval.py --asr`.
  - D03 cần giọng miền Trung (D.7); người phụ trách đang thêm giọng này vào ZeroTTS.
  - Audio cho journey test v2 là việc riêng (`test-v2-muc-tieu.md`), làm sau khi sửa và kiểm chứng xong các lỗi hiện tại.
- Còn thiếu: D.6 audio nhiễu; D.7 giọng miền Trung (đang làm); text ASR thật cho từng lượt khách để đưa vào `customer_turns_asr` của test v2.

**Kế hoạch.** Tick khi xong. D.1–D.4 đã chạy được trên 3 phiên thử.

Tạo audio và đáp án (Claude)
- [x] D.1 Chuẩn hóa trước TTS dùng chung (`core/speech/`):
  - đọc số theo miền (Bắc nghìn/linh, Nam ngàn/lẻ), SĐT, mã đơn kiểu BTC, tiền nói tắt, ngày giờ, đơn vị;
  - bảng cách đọc tên `lexicon.json`;
  - 31 test.
- [x] D.2 `spoken_text` cho từng lượt (`simulator/audio/spoken.py`):
  - code đọc số trước, LLM chuyển thành văn nói, `check_turn` kiểm;
  - viết lại 1 lần, vẫn sai thì dùng bản code;
  - lỗi ghi vào `data/asr_team/spoken_errors.jsonl`.
- [x] D.3 TTS ZeroTTS ra WAV mỗi phiên kèm manifest mốc thời gian (`synth.py`). 7 giọng, agent dùng anhquan (Nam).
- [x] D.4 `data/asr_team/ground_truth.json` + `audio/<id>.segments.json` cùng format BTC (`ground_truth.py`):
  - entity lấy bằng code: `price_vnd`, `phone`, `order_id`, `room_area_m2`, `date`, `time`, `payment`, `sku`;
  - tự kiểm bằng `wer_cer` của BTC: WER 0%, entity 100%.
- [x] D.5 Chạy 43 phiên Bắc + Nam (đã nghe duyệt 3 phiên thử). Xong 2026-11-11:
  - **62,3 phút**, 43 phiên, 13 phiên ca khó;
  - 488 lượt, 0 phải fallback, 3 lượt agent rỗng bỏ qua;
  - 480 entity theo lượt, nhưng chỉ có 1 SĐT.
- [ ] D.6 Bản giống cuộc gọi điện thoại:
  - hạ 8–16 kHz và trộn nhiễu cho khoảng 1/3 số phiên;
  - thêm thành hội thoại `noisy: true` trong `ground_truth.json` (BTC có 4/12 hội thoại nhiễu).
- [ ] D.7 Giọng miền Trung cho 37 phiên còn lại:
  - clone qua ZeroWeight Audio Studio từ giọng một người trong team, có đồng ý;
  - nghe thử xem có giữ được thanh điệu miền Trung không. Nếu không thì để M2.

ASR và chấm (Claude, từ 2026-11-12). Thứ tự làm: **D.9 → D.8 → D.10 → D.11**.

Vì sao làm ITN trước: SAMPLE-06 của BTC (`test_set/public_sample/`) đưa vào agent text kiểu ASR, không phải audio, ví dụ "xiao mi bốn pờ rô", "năm triệu rưỡi". Như vậy ngay ở M1, bộ test ẩn đã chấm khả năng agent hiểu text kiểu này, chứ không chỉ chấm ASR.

- [x] D.9 ITN chữ → số, tên (`core/speech/itn.py`), chiều ngược của TN, dùng chung `lexicon.json`. **Xong 2026-11-12:** test cận trên 490/491 (chỉ sót "Fatz" đọc là "phát"); khứ hồi pass; SAMPLE-06 pass.
  - số theo cả hai miền (nghìn/ngàn, linh/lẻ, mốt, lăm, tư), kiểu nói tắt ("bốn triệu tám", "năm triệu rưỡi", "hai trăm bốn chín k"), SĐT đọc từng số, "ô đê …" → OD…, ngày, giờ kèm buổi ("bảy giờ tối" → 19:00), "cê ô đê" → COD;
  - tên sản phẩm: thêm **alias** vào `lexicon.json` (nhiều cách đọc cho một tên, ví dụ "xiao mi" / "xao mi", "pờ rô" / "pro"), cộng so khớp gần đúng (đây cũng là mục "sửa lỗi ASR bằng từ điển" của M2);
  - **chỉ đổi những cụm chắc chắn là số hoặc mã**: chuỗi số dài từ 9 chữ số, tiền có đơn vị (triệu, nghìn, k, rưỡi), "X tháng Y", "X giờ", "mét vuông", mã đơn, alias. Không đổi số lẻ loi như "hai người", "một chút";
  - đầu ra: text đã chuẩn hóa + entity theo đúng key của `ground_truth.json`;
  - **tiêu chí xong:**
    - test khứ hồi: số ngẫu nhiên đi qua TN rồi ITN phải ra lại đúng giá trị, cho cả hai miền;
    - test cận trên: ITN chạy trên `spoken_text` của 43 phiên lấy lại đúng **480/480** entity trong đáp án;
    - các ca trong đề và trong SAMPLE-06 đều qua.
- [x] D.8 ASR local, chọn bằng số đo thật. **Xong 2026-11-12:** chọn PhoWhisper-small qua `core.asr` (adapter đã sửa: cắt đoạn 30 s, `device=auto`). Held-out WER 7,6%, entity 85,5%; faster-whisper small WER 8,8%, entity 67,5%. Chi tiết ở `docs/architecture/asr-benchmark.md`. Kế hoạch ban đầu:
  - (a) whisper.cpp + large-v3-turbo (nhanh);
  - (b) PhoWhisper small / medium chạy qua transformers (chuyên tiếng Việt);
  - (c) PhoWhisper chuyển sang ggml rồi chạy trên whisper.cpp, chỉ làm nếu (b) chính xác hơn nhưng chậm;
  - **so cho công bằng:**
    - hạ audio về 16 kHz mono một lần rồi dùng chung;
    - `language=vi`, temperature 0, không dùng prompt mồi;
    - đo thời gian khi model đã nạp sẵn (không tính lúc nạp model);
    - báo số giây ASR trên mỗi phút audio;
  - chọn model trên một **nhóm cố định khoảng 8–10 phiên** (cả Bắc lẫn Nam, có giá và mã đơn); chạy model được chọn trên đủ 43 phiên;
  - lưu kết quả thô của từng cấu hình vào `data/asr_team/runs/<config>/`, để chấm lại không phải chạy ASR lại;
  - `turns` để sau: M1 chỉ chấm cấp hội thoại. **Không** dùng segments của đáp án để cắt audio rồi báo cáo như kết quả hệ thống;
  - audio D01–D04 của BTC chưa có trong repo, nên bảng so sánh hiện chỉ có bộ của team.
- [x] D.10 Chấm WER / CER / Entity (`eval/runners/score_asr.py`, bảng sinh bằng `asr_report.py`). **Xong 2026-11-12** trên bộ của team; bộ `asr/` của BTC còn chờ audio D01–D04:
  - **trường `text` của `hypotheses.json`** = kết quả ASR đã chạy qua TN, để chữ số thành chữ và cùng dạng với đáp án. Với bộ của BTC thì TN theo kiểu Bắc, vì đáp án BTC ghi "nghìn" kể cả với giọng Nam;
  - **bộ của team:** trước khi gọi `wer_cer`, đổi cả đáp án lẫn hypotheses (trên bản sao tạm) về một dạng: ngàn → nghìn, và "trăm lẻ" → "trăm linh" (chỉ khi đứng sau "trăm", vì "lẻ" còn là từ thường). File `ground_truth.json` giữ nguyên đúng lời đã nói. Ghi quy tắc này vào `normalization_rule`;
  - **entity** lấy từ ITN chạy trên kết quả ASR **thô** (chưa qua TN). Ngoài cách chấm cấp hội thoại của BTC (mỗi key chỉ cần trúng một giá trị), báo thêm tỷ lệ bắt đúng từng entity theo key (tiền, SĐT, mã đơn…);
  - **tránh tự chấm cho mình:** alias chỉ được tinh chỉnh trên nhóm chọn model ở D.8; kết quả báo trên các phiên còn lại, trong đó 13 phiên ca khó là một nhóm riêng không dùng để tinh chỉnh;
  - báo cáo:
    - WER / CER tổng và theo miền;
    - entity theo key, so trước và sau ITN;
    - thời gian ASR trên mỗi phút audio;
    - các cặp từ ASR hay nhầm nhất.
- [x] D.11 Nối vào harness. **Xong 2026-11-12:** `normalize_text` (teencode → `core.normalization` → số còn sót → đơn vị) chạy trước khi che PII ở `respond_stream` và `perceive`. ASR 85,7% entity (bản cũ 52,8%); chat 0 entity bị mất; model seq2seq mặc định tắt (viết sai chữ khi bật). Kế hoạch ban đầu:
  - lượt khách có `input_mode == "asr_transcript"` → chạy ITN **trước** bước che PII, ở cả `CallAgent.respond` (bản che trước khi ghi checkpoint) lẫn `perceive`. Lý do: `pii.redact` chỉ bắt chuỗi chữ số, nên SĐT dạng chữ ("không chín một bảy…") hiện đang lọt sang DeepSeek và vào bộ nhớ;
  - chỉ bật theo cờ `input_mode`, không đoán từ nội dung text;
  - ví dụ trước / sau trên SAMPLE-06 chỉ là một ca minh họa, không phải bằng chứng agent tốt hơn;
  - TN trước TTS cho câu trả lời agent (voice stream) để M2.

**Yêu cầu M1 (đề C.1 + `DIEU-CHINH-DE.md` mục 8 + mentor Team 10):**
- ASR **local** (faster-whisper / PhoWhisper / wav2vec2-vi), không train. LLM được dùng API, ASR thì không.
- Audio: ≥ 40 cuộc / ≥ 1 giờ của team (TTS được phép: edge-tts, viXTTS, F5-TTS-Vietnamese), ≥ 2 miền. 60 session trong journey sheet đã đánh dấu `audio_required`, `target_audio_sec` 90 s.
- Đo WER / CER / Entity Accuracy trên 12 hội thoại BTC (`asr/ground_truth.json`, 4 có nhiễu) **cộng** ≥ 20 file của team. Chuẩn hóa theo `asr/ground_truth.json → normalization_rule`, phải công bố chuẩn hóa gì (chữ thường, bỏ dấu câu, số).
- Entity Accuracy (số tiền, SĐT, exact match sau chuẩn hóa) quan trọng hơn WER: sai một chữ số SĐT là hỏng đơn.
- ITN bắt buộc: "bốn triệu tám trăm chín mươi" → 4.890.000; "hai trăm bốn chín k" → 249.000; SĐT; ngày hẹn gọi lại.
- Đầu ra ASR đi vào **cùng harness** (text), ghi `customer_input_mode: asr_transcript` trong trace. Thời gian ASR không tính vào TTFT, báo riêng "ASR time / phút audio".
- Chuẩn hóa text: teencode / viết tắt / không dấu ("sp nay co ship cod k a"), code-switching Việt–Anh (size, ship, sale, order, inbox). Bộ test ẩn có ca `customer_turns_asr` + `input_mode` (`SAMPLE-06`), hệ thống **phải nhận bản lỗi** này.
- Chấm: `reference_eval.py --asr <dir>` đọc `ground_truth.json` + `hypotheses.json`.
- Diarization, streaming, sửa lỗi ASR bằng từ điển sản phẩm là M2.

**Điểm nối vào harness:** một hàm `normalize(text) -> text` đặt ở node `perceive` (`core/loop/nodes.py:78`), chạy trước `redact` của mục A. `AgentHarness/normalize.py` (MVP cũ) có bản rule-based để tham khảo.

---

## E. Còn thiếu để C.1 đạt mức M2

> **2026-11-14:** phần dataset M2 được gộp vào đợt sinh test v2: một đợt khoảng 200 phiên đạt cùng lúc các dòng transcript, đa phiên, đa kênh, audio. Catalog giữ nguyên 40 SKU của BTC (người phụ trách chốt): dòng "≥ 100 SKU" không đạt, chấp nhận. Bảng số và các việc cần quyết: `test-v2-muc-tieu.md` mục 5.

Số đo ngày 2026-11-11 trên `data/dev` (146 phiên) và `data/asr_team` (43 phiên audio). Cột M2 lấy từ bảng C.1 trong đề.

**Dataset**

| Hạng mục | M2 cần | Hiện có | Thiếu |
|---|---|---|---|
| Hội thoại transcript | ≥ 250 | 146 | thêm khoảng 105 phiên |
| Có audio | ≥ 100 cuộc / ≥ 3 giờ | 43 cuộc / 62 phút | khoảng 60 cuộc / 2 giờ. Làm hết 80 phiên hotline (thêm miền Trung) vẫn chỉ khoảng 1,8 giờ, nên phải sinh thêm phiên hotline |
| Khách đa phiên | ≥ 60, có khách ≥ 3 phiên | 50 (24 khách ≥ 3 phiên) | thêm 10 khách |
| Khách đa kênh (gọi + chat) | ≥ 30 | 22 | thêm 8 khách |
| Ngành · giọng vùng miền | 3 ngành · 3 miền | transcript đủ (gia dụng, mẹ bé, thời trang; Bắc 44, Trung 55, Nam 47); **audio mới có 2 miền** | giọng miền Trung (D.7) |
| Audio có nhiễu (đường phố, sóng yếu) | ≥ 20% | 0% | khoảng 20% số audio có bản 8 kHz + nhiễu (D.6). Nguồn tiếng nhiễu phải có license |
| Catalog + chính sách | ≥ 100 SKU | 40 SKU (catalog BTC) | thêm khoảng 60 SKU kèm giá, KM, đổi trả, ship. Mở rộng `catalog/` mà không phá dữ liệu BTC |
| Persona | M2 thêm: hỏi nhiều không mua, gọi lần 3 hết kiên nhẫn | ✅ có cả hai (`khach_hoi_nhieu_khong_mua`, `khach_goi_lan_3_het_kien_nhan`) | — |

**Pipeline**

| Hạng mục | M2 thêm | Hiện có | Thiếu |
|---|---|---|---|
| Voice | diarization agent/khách | chỉ có đáp án `audio/<id>.segments.json` để chấm | model hoặc thuật toán tách người nói |
| Voice | sửa lỗi ASR bằng từ điển tên sản phẩm ("Xiao Mi" → Xiaomi, "sai z eo" → size L) | `core/speech/lexicon.json` có cách đọc từng tên | dùng bảng này theo chiều ngược sau ASR (cùng chỗ với ITN, D.9) |
| Voice | xử lý audio nhiễu | chưa | chọn ASR chịu nhiễu, đo bằng `wer_noisy` (D.6 + D.8) |
| Voice | xử lý theo luồng (streaming) | ZeroTTS đã stream được ở phía TTS (`synthesize_stream`, độ trễ đến âm thanh đầu tiên khoảng 90–170 ms) | ASR streaming + VAD; TN trước TTS cho câu trả lời agent (D.11) |
| Trích xuất | loại phản đối + cách xử lý · sentiment · cam kết đã hứa với khách | có một phần: `objection` trong slot bộ nhớ (`core/memory/config.py`), cam kết trong `core/loop/observe.py`, sentiment chỉ thấy trong `core/loop/tools.py`. **Chưa kiểm kỹ có đủ theo đề không** | rà lại cả ba field, thêm "cách xử lý phản đối" |
| PII | tokenization để nghiệp vụ vẫn dùng được + xóa toàn bộ dữ liệu 1 khách theo yêu cầu | có `forget(customer_id)` cho bộ nhớ (`core/memory/__init__.py`); chưa có tokenization | token hóa SĐT / địa chỉ; kiểm "xóa 1 khách" có xóa hết cả log, checkpoint, trace không |

**Thứ tự đề xuất:**
1. Làm xong D.8–D.11 cho M1 trước. Phần pipeline M2 chủ yếu là thêm vào cùng đường ống này.
2. Sinh thêm phiên (transcript, khách đa phiên, đa kênh, hotline có audio) **một lần, theo cùng một kế hoạch journey**, để bù cùng lúc 4 dòng thiếu của bảng dataset.
3. Sau đó chạy lại 3 lệnh audio (`spoken`, `synth`, `ground_truth`) cho các phiên hotline mới.
