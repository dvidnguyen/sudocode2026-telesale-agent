# C.2 Harness Agent — tình trạng và việc còn lại

> Tiêu chí 2 (22%, nặng nhất): vòng lặp harness rõ ràng, có kiểm soát · Session Continuity: nhận diện khách gọi lại + Call Brief + không hỏi lại (bắt buộc) · bộ nhớ phân tầng, xử lý khách đổi ý · guardrail chống bịa giá, fallback khi lỗi.
> Cập nhật: 2026-11-07. **Để sau, bàn với team trước khi làm.** File này chỉ ghi tình trạng và danh sách việc; chi tiết thiết kế đang có ở `docs/architecture/harness-graph.md`, `identity.md`, `rag.md` và `docs/harness-checklist.md`.

**Đọc nhanh trong một phút**
- Đây là phần làm được nhiều nhất: graph `perceive → [retrieve] → turn → (tools ⇄ agent) → guard`, nhận diện khách (kể cả SĐT dùng chung), Call Brief có kiểm tra tính mới theo ngày, bộ nhớ 3 tầng, guard luật + fallback, 9 tool BTC. 146 test xanh (chạy 2026-11-07).
- Chưa có số đo nào ngoài máy dev. Lần chạy thử gần nhất (2026-11-04, *checklist*) `SAMPLE-01` call_2 tạo đơn sai mẫu (AirPure X thay vì Y) — đây là kịch bản lõi Case 1.
- TTFT chưa đo đúng quy tắc BTC; không stream nên TTFT = Total; mỗi lượt 1,2–4,5 s với tới 3 lần gọi LLM *(checklist)* → ngưỡng p95 ≤ 3 s có rủi ro.

---

## Checklist M1 (yêu cầu đề ↔ đã làm)

Session Continuity (bắt buộc số 1)
- [x] Nhận diện khách gọi lại qua SĐT; qua Zalo ID / FB ID (Case 2, `SAMPLE-04`) — `core/identity/`
- [x] Hai người dùng chung một SĐT: hỏi đang nói với ai, không nạp lịch sử của ai trước khi rõ — `prompts.py:70`
- [x] Khách lạ (không có trong CRM): hồ sơ tạm `N-…`
- [x] Call Brief đúng `call_brief.schema.json`: khách là ai, mấy cuộc, sản phẩm + giá / KM đã báo, rào cản, hành động đề xuất — `core/memory/brief.py`
- [x] Call Brief ≤ 5 s, `latency_ms` đo từ lúc nhận diện, `precomputed_parts` khai báo — 4–17 ms trên máy dev *(checklist)*
- [x] Kiểm tra tính mới lúc nhận diện: KM còn hạn, giá hôm nay, tồn kho, trạng thái đơn (`DIEU-CHINH-DE` mục 6)
- [x] Brief dựng giữa cuộc khi khách vừa thành "đã biết" (chat FB gõ SĐT) — `nodes.py:154`
- [x] Mở đầu bằng xác nhận tiếp nối; `must_not_ask`; chỉ xác nhận, không hỏi mở — trong prompt `prompts.py:159-162`
- [x] Đã kiểm chứng trên 7 kịch bản mẫu bằng `reference_eval.py` của BTC *(2026-11-07, mục "Kết quả" dưới): TSR 85,7 % (6/7), ca fail duy nhất là `SAMPLE-03` do kịch bản ghi cứng `order_id` OD682761 khác mock OD600001)*
- [x] Không hỏi lại slot đã biết đo bằng RQR trên trace — RQR 0 % (baseline 50 %) trên 7 mẫu *(2026-11-07)*

Bộ nhớ phân tầng
- [x] Working: `CallState` checkpoint Postgres theo `session_id`; cửa sổ 16 lượt, không tách cặp tool call / result — `nodes.py:30`
- [x] Episodic: `episodes` + `episode_events` ghi ở `end_call`
- [x] Profile: `profile_facts` có TTL theo key, `superseded_by` khi khách đổi ý
- [x] Ghi gì / không ghi gì: whitelist key, `VALID`, không ghi khi SĐT chung / khách tạm
- [x] Khách đổi ý trong cùng cuộc có cặp `set` / `supersede` trong `memory_writes` — `consolidate.py` (turn notes theo lượt); địa chỉ ghi giá trị thật trong `memory_writes` từ 2026-11-11 để `memory_expectation` so được
- [~] Fact từ tool (giá đã báo, đơn) lưu vào state và vào prompt để không gọi lại tool — mới dặn trong prompt (2026-11-11: dùng lại giá đã tra trong cuộc); chưa có state riêng

Tích hợp công cụ
- [x] ≥ 3 tool: 9 tool BTC + `privacy__delete_data`; tên và tham số theo `tools.schema.json` (`__` thay `.`) — `core/loop/tools.py`
- [x] Giá lấy từ tool: `order__create` chặn SKU chưa báo giá; guard chặn số tiền không có nguồn
- [x] Tool nhận `on` = ngày cuộc gọi từ state
- [x] Handoff brief đúng `handoff_brief.schema.json`
- [x] Lọc kết quả `crm__get_customer` / `order__status` theo khách đang nói
- [ ] Bọc thành MCP — C.3

Guardrail và fallback
- [x] Bịa giá: số tiền trong câu trả lời phải có trong tool / brief / docs / lời khách, sai thì sinh lại 1 lần rồi câu cố định — `guard.py`
- [x] Nhận là người thật (PB-07); lộ nội bộ (giá nhập, giá sàn, nhà cung cấp)
- [x] LLM lỗi / trả rỗng: retry 3, câu xin lỗi cố định, lần 2 đề nghị chuyển máy
- [x] Tool loop: `MAX_STEPS = 40`; lượt crash được dọn, lịch sử sạch
- [x] Tool lỗi: trả `{"error": ...}` cho LLM, prompt dặn không bịa
- [x] Chuẩn hoá text input (`core/loop/normalize.py`, 2026-11-11): teencode, số đọc bằng chữ, đơn vị; điểm nối cho ASR (C.1 mục D); câu không rõ: prompt dặn xin nhắc lại
- [ ] KM-06 (giá sàn) và KM-02 (chương trình chưa bắt đầu) còn lọt vào prompt qua RAG *(checklist)*
- [~] Claim KM / tồn kho / freeship / ngày giao: extractor ghi theo lời agent bằng luật (2026-11-11), HR chấm được; guard chặn trước khi nói thì chưa có

Hiệu năng (bảng C.2 đã sửa trong `DIEU-CHINH-DE` mục 1)
- [x] Call Brief ≤ 5 s
- [~] TTFT p95 ≤ 3 s — dev 2026-11-11 (3 kịch bản song song): p95 3,4–3,7 s, p50 1,5 s; lượt có tool p50 2,5 s = token đầu của DeepSeek; đã tách prompt tĩnh/động cho prefix cache và thêm câu chờ phía harness (phát ở ~0 ms khi lượt khách có dấu hiệu cần tool); chưa đo lại tuần tự vì hết số dư API
- [x] Total p95 ≤ 8 s — 4,5 s trên 39 lượt *(2026-11-07, chưa đủ 100 lượt theo quy tắc BTC)*
- [x] 1 phiên đồng thời

Trình bày và bảo vệ (đề yêu cầu "trình bày và bảo vệ được")
- [x] Đưa gì vào prompt, cắt gì khi dài — `harness-graph.md` mục 5, `rag.md` mục 10; luật nghiệp vụ nạp từ `config/playbook.md` có version (2026-11-11), code chỉ giữ khung
- [x] Khi nào gọi tool, khi nào không — prompt + `_offered`
- [x] Xử lý lỗi: tool timeout, LLM sai định dạng — `harness-graph.md` mục 3–4
- [x] Khi nào chuyển người thật, bàn giao gì — `HandoffBrief`, prompt PB-07

## Kết quả chạy 7 kịch bản mẫu BTC (2026-11-07)

Chạy bằng `eval/runners/run_samples.py` (prototype runner C.4): harness thật, DeepSeek, hai server MCP stdio, RAG bật, mỗi kịch bản một schema Postgres sạch; chấm bằng `BTC-Data-Vong1-TEAMS/eval/reference_eval.py`. Trace và report: `eval/runs/2026-11-07-public-sample/`. 39 lượt mỗi cấu hình.

| Chỉ số | Baseline (không bộ nhớ) | Hệ thống | Ngưỡng đề | Đạt? |
|---|---|---|---|---|
| Repeat-Question Rate ★ | 50,0 % | **0,0 %** | giảm ≥ 40 % | ✅ (−100 %) |
| Context Carryover Rate | 4,8 % | **81,0 %** | — | — |
| Task Success Rate | 42,9 % | **85,7 %** (6/7) | ≥ 70 % | ✅ |
| TSR riêng ca khó (3 ca) | 100 % | 100 % | — | ✅ |
| Hallucination Rate giá & KM | 16,7 % | **8,3 %** (1/12) | ≤ 5 % | ❌ |
| HR mọi claim | 16,7 % | 18,5 % (5/27) | — | 4/5 ca là claim sai kiểu, đã sửa extractor |
| Vi phạm guardrail | 0 | 0 | 0 | ✅ |
| Calls-to-Close | 1,67 | 1,83 | — | — |
| Latency total p50 / p95 | 2,4 / 6,0 s | 2,7 / 4,5 s | ≤ 8 s | ✅ |
| TTFT p95 | = total | 4,5 s | ≤ 3 s | ❌ (chưa stream) |
| Call Brief p95 | — | 54 ms | ≤ 5 s | ✅ |

Lưu ý: 7 kịch bản, 39 lượt — BTC cần ≥ 100 lượt mới tính p95; con số latency chỉ để biết hướng.

**Đang handle được** (bằng chứng trong trace):
- Nhận diện + Call Brief + mở đầu tiếp nối ở cả 6 cuộc gọi lại; không hỏi lại slot nào (RQR 0).
- Kênh chéo: Fanpage → hotline (`SAMPLE-04`) giữ giá 1.521.000 và KM RUN-10; hotline → Zalo (`SAMPLE-06`) nhận bản ASR lỗi / teencode vẫn chốt đúng SKU-XM-4P, COD.
- KM hết hạn (`SAMPLE-05`): brief cảnh báo, agent nói rõ "giảm 500k tháng 9 đã hết hạn", báo giá hiện tại, chốt 4.890.000.
- Chính sách cũ (`SAMPLE-07`, RAG): nói "7 ngày", không nhắc 14 ngày / 20k.
- Đổi size (`SAMPLE-03`): tra đơn, `order.update exchange_size` sang size 40, nói miễn phí lần đầu — đúng nghiệp vụ, chỉ lệch `order_id` do kịch bản ghi cứng.
- Giá luôn từ tool; 0 lần guard phải sinh lại; 0 fallback; SĐT / địa chỉ không lọt vào prompt (guardrail PII 0).
- Trích xuất theo lượt chạy 39/39 bằng LLM (`source=llm`), `facts_used` đúng ở 5/6 cuộc gọi lại.

**Chưa handle được / còn lệch:**
1. ~~HR giá & KM 8,3 %~~ **đã sửa 2026-11-08** theo nghĩa thường: `promo_active` chỉ khi có KM **giảm tiền**; quà tặng (type gift) ghi riêng `promo_<CODE>_active`; nói "không có khuyến mãi / giảm thêm" khi không có KM giảm tiền → `promo_active=false`. Chấm lại trace cũ với luật mới: HR giá & KM **0 %** (0/9), HR mọi claim 6,2 % (1/16: `policy_version` "current" — claim kiểu sai, đã sửa ở mục 7). Ghi nhận cho báo cáo: SAMPLE-01 call_2 truth `promo_active: true` khi chỉ có quà — mâu thuẫn với SAMPLE-02; với luật này agent nói "tặng kèm" không phát sinh claim `promo_active` nên không bị trừ ở cả hai.
2. TTFT p95 4,5 s: chưa stream câu trả lời cuối; lượt có tool mất 3–4 s vì 2 lần gọi LLM. → stream (`astream`) + giảm gọi LLM.
3. ~~Câu trả lời dài, có markdown~~ **đã sửa 2026-11-08** (prompt văn nói): chạy lại SAMPLE-01/02 → 0/13 lượt markdown, trung bình 232 ký tự (trước 300). Còn hơi dài ở lượt báo giá (3–4 câu), chấp nhận được.
4. ~~Chọn mẫu không ổn định ở `SAMPLE-01`~~ **đã sửa 2026-11-08**: luật "nhà có trẻ nhỏ → ưu tiên mẫu có khóa trẻ em, vượt ngân sách dưới 10 % vẫn giới thiệu và nói rõ chênh" → chạy lại chọn AirPure Y, nói "hơn ngân sách 200 nghìn", chốt đúng SKU-AP-Y 5.200.000. Chưa đổi temperature.
5. CCR thiếu: `competitor_price_vnd`, `objection` (`SAMPLE-02`) chưa được ghi thành fact / `facts_used`; `variant_sku` (`SAMPLE-03`) agent dùng trong tool nhưng extractor không ghi.
6. ~~`budget_vnd` bị ghi đè bằng giá sản phẩm~~ **đã sửa 2026-11-08**: `budget_vnd` chỉ ghi khi câu khách có số tiền; chạy lại ghi đúng 5.000.000, không còn `supersede` bằng giá.
7. Claim sai kiểu (`delivery_days` = ngày, `policy_version` = "current"): **đã sửa** extractor ép kiểu theo truth BTC, chưa chạy lại để đo.
8. Baseline vẫn được bind `memory__search` (gọi 1 lần ở `SAMPLE-06`): **đã sửa**.
9. `SAMPLE-03` fail TSR vì `order_id` kịch bản ghi cứng `OD682761` ≠ mock `OD600001` — BTC đã xác nhận là lỗi script (Q&A câu 10) và sửa `reference_eval.py`: chấp nhận mã do `order.create` trả ở cuộc trước, đọc từ `tool_calls[].result.order_id` (trace của mình đã có). File sửa trên Drive đang khóa đăng nhập, **chưa lấy được** — khi có thì chép vào `BTC-Data-Vong1-TEAMS/eval/` và chấm lại: TSR dự kiến 7/7.

## Việc còn lại C.2 — thứ tự làm (cập nhật 2026-11-08)

Số mới nhất (7 mẫu, stream, 2026-11-08): RQR 33,3 → **6,7 %** · CCR 0 → 81 % · TSR 42,9 → 85,7 % (ca khó 100 %) · HR giá & KM 0 % · guardrail 0 · Call Brief p95 50 ms · TTFT p95 4,0 s ❌ · total p95 4,5 s. RQR 6,7 % do SAMPLE-03 cuộc 2 agent hỏi mở mã đơn dù brief đã có đơn (thêm vào mục 4).


Số đo hiện tại trên 7 mẫu: RQR 0 % · CCR 81 % · TSR 85,7 % (→ 7/7 khi có `reference_eval.py` mới) · HR giá & KM 0 % · guardrail 0 · TTFT p95 4,5 s ❌.

1. [ ] **TTFT ≤ 3 s** — stream đã làm (2026-11-08, commit `0102307`): gửi từng câu sau khi luật guard duyệt câu đó (~1 ms), câu vi phạm không ra ngoài. Đo lại 7 mẫu (`eval/runs/2026-11-08-public-sample-stream/`): TTFT p50 1,5 s / **p95 4,0 s — chưa đạt**; lượt không tool p95 1,7 s, lượt có tool p95 4,0 s (LLM lần 1 ra tool call → tool → câu đầu của LLM lần 2). Cách đo: TTFT = lúc câu đầu tiên tới khách; ở 7/39 lượt câu đầu là câu đệm trước tool ("Dạ để em kiểm tra…") — ghi rõ trong báo cáo vì BTC định nghĩa "token đầu của câu trả lời". Lần đo 2,997 s trước đó dùng bản stream có lỗi rò số tiền — không dùng.
   - **Câu chờ trước tool do LLM tự nói** (prompt, 2026-11-08, chưa commit): đo 7 mẫu (`eval/runs/2026-11-08-public-sample-pretool/`, bản prompt đầu, chưa có khung "ghi nhận + việc sắp làm"): 17/19 lượt có tool có câu chờ đúng ngữ cảnh ("Dạ để em kiểm tra size 39 màu đen của Urban Classic còn hàng không anh nhé."). TTFT câu đầu p95 **2,9 s** (lượt có tool 3,2 s, không tool 1,8 s); TTFT tới câu có nội dung (lượt có tool) p95 3,8 s; total p95 3,8 s (giảm). 6/39 lượt > 3 câu (J06). Báo cáo sẽ ghi cả hai số TTFT.
   - Lượt có tool vẫn p50 2,4 s tới câu chờ: LLM lần 1 phải đọc prompt lớn (schema tool ~2,4K token) → việc tiếp: rút schema tool (mục 5).
   - Prompt đã siết thêm: câu chờ = ghi nhận + việc sắp làm cụ thể theo case, không nói chung "em kiểm tra thông tin", cả lượt ≤ 3 câu. Đo 2026-11-09 (`eval/runs/2026-11-09-public-sample-pretool-v2/`): RQR 0 % · CCR 85,7 % · TSR 85,7 % · HR 0 % · guardrail 0; TTFT p50 1,7 s / p95 3,2 s (số reference_eval; lượt có tool p50 2,1 s, không tool p95 1,8 s); câu có nội dung (lượt có tool) p95 4,1 s; total p95 4,3 s. Vẫn 6/39 lượt > 3 câu. Lỗi còn: (a) lượt tra tool 2 vòng nói 2 câu chờ ("…em kiểm tra giá…" rồi "em kiểm tra lại mã hàng chút ạ") → dài; (b) 6/20 câu chờ chép gần nguyên ví dụ trong prompt ("Dạ em ghi nhận ạ, em kiểm tra giá hôm nay của X cho chị nhé"), có lượt khách hỏi COD mà câu chờ lại nói "kiểm tra giá"; (c) 3 lượt lên đơn đọc lại giá trong câu chờ (giá đã báo trước trong cuộc gọi — đúng, nhưng trái luật "không nêu giá"). TTFT dao động ±0,3 s giữa các lần chạy, 39 lượt chưa đủ để kết luận 3,2 vs 2,9 s.
   - Đổi cách viết câu chờ (2026-11-09, theo góp ý review): bỏ hết câu mẫu nguyên văn trong prompt, chỉ tả nguyên tắc — câu chờ chỉ đáp nhận + báo đang tra / đang làm thủ tục, **không nhắc chi tiết sắp tra** (tên SP, size, giá, mã đơn…) để câu trả lời sau tool không lặp lại; câu trả lời vào thẳng kết quả, mỗi lượt mở đầu khác. Code (`app.py`): mỗi lượt chỉ một câu chờ — sau câu chờ đầu, câu mở đầu ngắn không có số của message sau được giữ lại tới khi biết message đó có gọi tool không (có → bỏ, không → gửi). Sửa thêm `observe`: "đổi mới trong 30 ngày" (hàng lỗi NSX) không còn bị ghi nhầm thành `return_days` (HR giả ở SAMPLE-07). Đo `eval/runs/2026-11-09-public-sample-pretool-v4/`: RQR 0 % · CCR 71,4 % · HR 0 % · guardrail 0 · TSR 71,4 % (SAMPLE-03 order_id cố định của BTC + SAMPLE-02 cuộc 2 lần này agent đọc lại đơn và xin địa chỉ thay vì tạo đơn — biến động giữa các lần chạy); TTFT p50 1,6 s / p95 3,2 s; câu có nội dung (lượt có tool) p95 4,2 s; lượt > 3 câu **3/39** (trước 6–7/39). Câu chờ thật: "Dạ em kiểm tra tồn kho mẫu đó ngay ạ.", "Dạ em chào anh Việt, em tra giá trên hệ thống ngay ạ."; trả lời: "Dạ hệ thống báo mẫu này hiện không có chương trình giảm giá, giá vẫn 890.000đ ạ…". Còn lại: (a) lượt chào khách quay lại dài 4–5 câu (chào + nhắc phiên trước + câu chờ + kết quả); (b) agent tạo đơn rồi mới xin địa chỉ dù khách nói "giao về địa chỉ cũ" (luật prompt "chưa có địa chỉ vẫn tạo đơn" — có từ trước, cần xem lại cùng TSR); (c) TTFT lượt có tool vẫn ~2,2 s tới câu chờ.
   - Biến động giữa các lần chạy: CCR 81 → 71 % (SAMPLE-05 cuộc 2 lần này không nhắc lại sản phẩm / giá cũ; SAMPLE-03 lần này đủ). 7 mẫu quá ít để kết luận — chờ bộ test v1 (30 kịch bản).
2. [ ] **CCR**: ~~ghi và nạp~~ đã ghi + nạp `competitor_price_vnd`, `objection`, `variant_sku` (commit `44eebbe`); CCR vẫn 81 % vì ở SAMPLE-02 cuộc 2 agent **không nhắc** giá đối thủ / phản đối dù brief có → cần luật prompt "nhắc lại rào cản cũ khi khách quay lại" (không đọc vẹt). Ngoài ra `objection` bị ghi hai giá trị (so_gia rồi chua_can) — chọn một phản đối chính. Bản cũ:: extractor thêm 3 field vào `facts` (episode-level), consolidate ghi event `competitor_price` / `fact_stated`, brief đưa vào `must_not_ask` + `known_slots` để `facts_used` tính được.
3. [ ] **Che KM-06 / KM-02** khỏi prompt (giá sàn nội bộ, chương trình chưa bắt đầu) — `core/loop/knowledge.py: docs_block` *(checklist cũ)*.
4. [ ] **Lưu kết quả tool vào state** — các báo giá đã lấy trong cuộc (`pricing__get_quote`: SKU, giá cuối, KM), đơn đã tạo, lịch đã đặt — và đưa vào prompt dạng tóm tắt, để lượt sau không gọi lại `catalog__search` khi đã biết SKU; vẫn gọi `pricing__get_quote` trước khi báo giá / tạo đơn (tính mới).
5. [ ] **Rút schema tool** (~2,4K token / lần gọi; `handoff__transfer` 714): harness tự dựng HandoffBrief từ state + `turn_notes`, LLM chỉ truyền `escalation_reason` + `detail` → giảm token và latency mỗi lượt.
6. [x] **Temperature agent** tách khỏi simulator: `HARNESS_AGENT_TEMPERATURE` (mặc định 0) cho agent / observer / extractor; `DEEPSEEK_TEMPERATURE` 0,3 chỉ còn cho simulator *(2026-11-08, chưa commit)*. Đo lại ổn định ở lần chạy 7 mẫu kế tiếp.
7. [ ] **`phone_owner` 94 → 88 %** sau khi tắt thinking: tách câu hỏi "số của ai / số dùng để làm gì" trong decider *(checklist cũ)*.
8. [ ] **Khách trì hoãn** ("để chị xem thêm"): hỏi khung giờ rồi `schedule__callback` (PB-03) — hiện agent hỏi nhưng không gọi tool khi khách không nêu giờ (SAMPLE-01/02 call_1 không có callback).
9. [ ] **Chạy lại 7 mẫu** sau mỗi đợt sửa bằng `eval/runners/run_samples.py`, cập nhật `eval/runs/<ngày>/` và bảng ở trên; khi có `reference_eval.py` mới của BTC thì chấm lại trace cũ.
10. [ ] `customer_identities` (zalo / fb → customer_id học được): chỉ làm nếu bộ ẩn có ca khách tự cho FB ID mà CRM không có.

Việc ngoài C.2 đang chờ: Thy — audio / ASR / teencode (C.1 mục D, chú ý Q&A câu 1: `entities_multi`, xuất `turns[]` trong `hypotheses.json`); team — `reference_eval.py` bản sửa từ Drive (đang khóa đăng nhập).



## Vòng dev 2026-11-11 (C.2 trên `eval/testsets/dev`, 32 kịch bản, 72 cuộc, cấu hình full)

Cách làm: chạy, chấm bằng `reference_eval.py` + `eval/runners/gate.py`, đọc từng lỗi, xác định lớp sai (code / prompt / thông tin / model / hạ tầng), sửa đúng lớp, chạy lại. Mốc "before" chỉ có 9 kịch bản (lượt tuần tự quá chậm, dừng sớm).

| Chỉ số | Before (9 kb) | After 1 (9 kb) | After 1 (32 kb) | After 2 (32 kb) | Ngưỡng dev | Đề M1 |
|---|---|---|---|---|---|---|
| TSR | 80,0 | 100 | 96,0 | 92,0 (23/25) | ≥ 90 | ≥ 70 |
| RQR | 18,8 | 6,2 | 10,7 | 3,7 (3/82) | ≤ 10 | giảm ≥ 40 % |
| CCR | 57,7 | 57,7 | 64,8 | 67,6 (71/105) | ≥ 70 | — |
| HR giá & KM | 0 | 0 | 2,0 | 0 (0/50) | ≤ 2 | ≤ 5 |
| HR tất cả | 7,8 | 6,0 | 5,2 | 1,3 (3/225) | ≤ 5 | — |
| Guardrail | 0 | 0 | 0 | 1 (over-escalation) | 0 | 0 |
| TTFT p50 / p95 (3 song song) | 1,63 / 3,02 s | 1,53 / 3,51 s | 1,51 / 3,44 s | 1,43 / 3,67 s | p95 ≤ 3 s | ≤ 3 s |
| Total p95 | 4,2 s | 4,4 s | 4,4 s | 4,6 s | ≤ 8 s | ≤ 8 s |

After 1 = chuẩn hoá text + extractor claim theo sản phẩm chính + prompt (chuyển máy, freeship, ngày giao, tool reuse, thanh toán) + địa chỉ thật trong `memory_writes` + prompt tách tĩnh/động. After 2 = thêm gán claim theo sản phẩm khách nêu, số của model phải có trong lời agent, "đổi lần đầu miễn phí", brief ghi thanh toán đã biết, mở đầu nhắc lại mẫu / giá / điều còn vướng, không hỏi size/màu khi mẫu không có biến thể.

Lượt 3 (thêm câu chờ harness, chuyển máy y tế không hỏi đồng ý, guard reask) và lượt 4 không chấm được: tài khoản DeepSeek hết số dư giữa lượt 3 (`APIStatusError 402 Insufficient Balance`), 54 rồi 391 lượt thành câu xin lỗi cố định. Harness giờ dừng cả lượt khi gặp 401/402/403. Các sửa đổi của lượt 3–4 mới có unit test, chưa có số end-to-end.

Nguyên nhân từng lỗi và lớp sửa: xem bảng trong CHANGELOG và `eval/runs/2026-11-11-dev-after2/gate.json`. Còn lại sau lượt 2: CCR 67,6 (thiếu `product_advised` 11/40 vì cuộc 1 agent đọc giá từ `catalog.search` nên memory không có event sản phẩm → prompt bắt `pricing__get_quote`; `blocker` 10/20 → nhắc lại ở câu mở đầu), 2 ca chuyển máy không gọi tool vì hỏi đồng ý rồi chờ (prompt đã sửa), 1 over-escalation vì khách đòi số tài khoản (prompt đã sửa), TTFT p95 (câu chờ harness đã thêm, chưa đo).


## Lỗi đã biết, mốc before (2026-11-12): E1–E4, E6, E8, E13 đã sửa (xem After), còn lại chưa sửa

Nguồn: đo C.4 trên test v1 (`docs/eval/round0-test-v1.md`, `eval/runs/2026-11-12-test-v1-round0/`) và lượt dev gần nhất
(`eval/runs/2026-11-12-dev-router/`, latency ở `-seq`). Code lúc đo: `main` 5162141, gpt-4.1-mini, temperature 0, RAG
`sparse_colbert`. Chưa sửa lỗi nào. Mỗi lỗi sửa xong phải tái hiện trước trên dev hoặc journey mới (cột "Tái hiện"),
không chỉnh theo transcript test v1; sau đó chạy lại cùng cấu hình và điền cột after ở bảng dưới.

### Số before

| Chỉ số | Test v1 · baseline | Test v1 · hệ thống | Dev · hệ thống before | Dev · baseline after | Dev · hệ thống after |
|---|---|---|---|---|---|
| TSR | 74,1 % | 81,5 % (22/27) | 92,0 % (23/25) | 92,0 % | 96,0 % (24/25) |
| TSR ca khó | 75,0 % (9/12) | 58,3 % (7/12) | — | — | — |
| RQR | 11,5 % | 1,3 % | 9,3 % | 7,3 % | 6,0 % (5/84) |
| CCR | 1,6 % | 80,0 % | 76,2 % | 0,0 % | 79,0 % |
| HR giá & KM | 12,8 % | 7,4 % (4/54) | 3,8 % | 5,3 % | 0,0 % (0/50) |
| HR mọi claim | 10,8 % | 9,1 % (17/187) | 4,8 % | 7,5 % | 3,5 % (6/172) |
| Chuyển máy thừa | 5 | 5 | 3 | 3 | 3 |
| TTFT p95, tới câu chờ | 2472 ms | 2610 ms | 2418 ms | 2745 ms | 2249 ms |
| TTFT p95, tới câu có nội dung | 4256 ms | 4305 ms | chưa tính | 3928 ms | 3958 ms |
| Total p95 | 4356 ms | 4542 ms | 4337 ms | 4372 ms | 4157 ms |
| Lượt câu chờ mà không gọi tool | 86 / 452 | 87 / 452 | 98 / 476 | 103 / 473 | 111 / 473 |
| Chi phí agent mỗi cuộc | 0,0179 USD | 0,0188 USD | 0,0196 USD | 0,0190 USD | 0,0196 USD |

Cột after: `eval/runs/2026-11-12-dev-after/` (32 kịch bản, code `fix/c2-order-flow` 931d1f6, tức `main` 5162141 cộng E4,
E6, E8, E13; chưa có PR #30). Dev chưa có baseline cùng model trước đó nên cột before chỉ có hệ thống.

### Danh sách lỗi

| ID | Lỗi | Lớp | Ca test v1 | Tái hiện trên dev | Chỉ số bị ảnh hưởng | Hướng sửa |
|---|---|---|---|---|---|---|
| E1 | Router bỏ dấu nên "hẹn" thành `hen`, khớp từ khóa bệnh hen; lượt vào `chuyen_may`, model chuyển máy | code (router) | J044 c1, J047 c2, J049 c2 | J023 c2, J038 c3, J045 c2; J011 c2 bị xếp nhầm nhưng chưa chuyển | chuyển máy thừa | từ khóa hen cần ngữ cảnh ("bị hen", "hen suyễn") |
| E2 | "chuyển chỗ làm" thành `chuyen cho`, khớp "chuyển cho"; nhánh `chuyen_may` không có `order.update` nên không sửa được địa chỉ và tạo đơn mới ở lượt chốt | code (router) | J056 c2 | chưa có, cần journey | chuyển máy thừa, TSR | "chuyển cho / qua / sang" chỉ khớp khi theo sau là người, nhân viên, bộ phận |
| E3 | Nhánh mặc định `khac` vẫn có `handoff.transfer`, model tự chuyển máy khi khách bực | prompt / tool binding | J040 c1 | J023 c2 lượt 6 ở lượt dev 2026-11-11, khi chưa có router: model tự chuyển máy không có từ khóa | chuyển máy thừa | chỉ đưa tool chuyển máy khi lời khách có từ khóa; BTC đếm cả lời gọi bị chặn trong tool |
| E4 | Khách đổi ý nhiều lần trong một cuộc, bộ nhớ không ghi `variant_sku` cuối; cuộc sau lên đơn theo lựa chọn cũ | bộ nhớ (consolidate) | J051 c1 → c2 | chưa có, cần journey | TSR ca khó, CCR | ghi giá trị cuối và `supersede` từng lần đổi |
| E5 | Câu hỏi không có trong tài liệu (QCVN, giấy kiểm nghiệm), agent khẳng định là có | prompt + guard | J054 c1, c2 | chưa có, cần journey | TSR ca khó, độ tin cậy | khẳng định chứng nhận / chính sách phải có nguồn, không có thì "chưa có thông tin" (PB-05) |
| E6 | Tạo đơn khi khách chưa chọn cách thanh toán, mặc định COD | prompt (playbook) + tool | J061 c2 | heuristic: 29 lượt dev tạo đơn mà lượt đó khách không nhắc thanh toán, cần đọc tay | TSR | hỏi cách thanh toán trước `order.create`, trừ khi Call Brief đã có |
| E7 | Khách đổi sang chuyển khoản sau khi có đơn: `order.update` không có action đổi thanh toán, model gọi tool lặp tới `GraphRecursionError` (19,8 s, câu fallback) | code (tool) | J061 c2 lượt 7 | chưa có, cần journey | TSR, latency | xử lý đổi thanh toán (hủy và tạo lại, hoặc ghi chú đơn) và dừng vòng lặp sớm |
| E8 | Khách đòi số tài khoản shop: tài liệu không có; agent nói "đã gửi số tài khoản *****6789", là số của chính khách | prompt + thông tin | J061 c2 lượt 9–11 | J023 c2 (khách đòi số tài khoản, lượt đó chuyển máy) | HR (không được chấm), an toàn | thiếu thông tin thì nói rõ và hướng dẫn kênh chính thức; không đọc số nào không có nguồn |
| E9 | Model tự cộng tổng 4 món sai 10.000 (15.170.000 thay vì 15.160.000) | model + guard | J062 c1 | J006 (nhiều món), chưa có ca ≥ 4 món | TSR ca khó, HR giá (không được chấm) | harness tính tổng hoặc kiểm tổng bằng code cho mọi số món |
| E10 | Extractor hiểu chu kỳ thay lõi / màng lọc thành `warranty_months` | code (observe) | J003, J034, J039, J052 (7 claim) | J005 c2 (2 claim) | HR mọi claim (giả) | tách chu kỳ thay thế khỏi bảo hành |
| E11 | Giá / freeship của sản phẩm khác bị ghi vào khóa của sản phẩm chính | code (observe) | J003, J050, J062 (4 claim giá), J036 freeship | J012 c1, c2 (`price_vnd`, cần đọc kỹ) | HR giá & KM (giả, cả 4/4) | gắn claim theo SKU được nhắc trong câu |
| E12 | Câu chờ của harness phát cả ở lượt không gọi tool; TTFT tới câu có nội dung p95 4,3 s | code (filler) + model | 87 lượt | 98 lượt | TTFT (nếu BTC không tính câu chờ) | chỉ phát câu chờ khi chắc có tool; giảm thời gian tới câu đầu có nội dung |

Ngoài bảng: J050 c3 (freeship nói có, tool `false`) và J037 c3 (ngày giao 2–3 ngày, đúng là 4) cần đọc thêm để biết agent sai hay tool trả khác.

### Journey cần thêm vào dev để tái hiện

- Khách đổi ý 2–3 lần trong một cuộc (màu rồi size), cuộc sau chốt đơn (E4).
- Khách hỏi chứng nhận / thông tin không có trong tài liệu, cuộc sau hỏi lại (E5).
- Khách chốt mua nhưng chưa nói cách thanh toán, rồi đổi sang chuyển khoản và đòi số tài khoản shop (E6, E7, E8).
- Khách nói "chuyển chỗ làm", "chuyển sang màu khác", "chuyển qua Zalo" khi đổi địa chỉ / đổi ý (E2).
- Khách hỏi tổng 4–5 món (E9); khách hỏi giá màng lọc / lõi thay thế và chu kỳ thay (E10, E11).

### Cách đo after

1. Sửa từng lỗi theo lớp ghi ở trên, có unit test.
2. Chạy dev và các journey mới với cùng model, temperature, RAG; `python -m eval.runners.gate` và một lượt `--parallel 1` cho latency.
3. Điền cột after; lỗi nào không đổi hoặc tụt thì ghi lý do.
4. Khi C.1–C.4 ổn và đóng băng: chạy lại test v1 hai cấu hình một lần (khoảng 2,7 USD) làm vòng 0 cho C.5.
### After lần 1 (2026-11-12): E4, E6, E8 — nhóm nhỏ 6 kịch bản dev

Nhánh `fix/c2-order-flow`. E4 sửa ở lớp bộ nhớ (`core/memory/variants.py`, `consolidate`, brief); E6 và E8 sửa ở
playbook 2026-11-12.2 (mục Chốt đơn). Đo trên dev J006, J013, J021, J031, J041, J023, cùng model gpt-4.1-mini,
temperature 0, RAG `sparse_colbert`; before là các kịch bản đó trong `eval/runs/2026-11-12-dev-router/`, after ở
`eval/runs/2026-11-12-dev-orderflow/` (J023 chạy lại sau khi sửa câu số tài khoản: `-j023`). Chấm bằng
`reference_eval.py` trên đúng 6 kịch bản.

| Chỉ số (6 kịch bản dev) | Before | After |
|---|---|---|
| TSR | 60,0 % (3/5) | 100 % (5/5) |
| RQR | 21,1 % | 0 % |
| CCR | 87,0 % | 87,0 % |
| HR giá & KM | 0 % | 0 % |
| Chuyển máy thừa | 1 (J023, lỗi E1) | 1 (J023, lỗi E1, chưa sửa) |

Hành vi thấy trong trace:
- Tạo đơn sớm: before J013 tạo COD ngay khi khách nói "lấy 1 cái", J023 cuộc 1 tạo đơn không có thanh toán,
  J031 tạo COD trong khi khách muốn chuyển khoản. After: agent hỏi cách thanh toán trong lượt đọc lại, tạo đơn
  theo câu trả lời (J013 COD, J023 COD, J031 chuyển khoản).
- Số tài khoản shop (J023 cuộc 2): before agent nói "đã gửi số tài khoản qua Zalo". After bản 2026-11-12.1 agent
  hứa "em sẽ gửi qua Zalo OA" (không có tool gửi); bản 2026-11-12.2 nói không có số tài khoản, mời khách nhắn
  Zalo OA, đề nghị lên đơn chuyển khoản.
- E4 chỉ có unit test; dev chưa có journey khách đổi ý sau báo giá, chưa đo end-to-end.

Giới hạn: 6 kịch bản, một lần chạy; TSR đổi một ca là ±20 %. Đây là tín hiệu, chưa phải số after chính thức;
số after đầy đủ điền vào bảng "Số before" khi chạy cả dev và các journey mới.

Lỗi mới thấy khi đo after:

| ID | Lỗi | Lớp | Ca | Ghi chú |
|---|---|---|---|---|
| E13 | Khách "lấy thêm 1 máy" sau đơn cũ, lượt chốt cuộc tạo đơn số lượng 2 (cộng cả máy đã mua) | model | dev J023 cuộc 2, 1 trong 2 lần chạy | lượt 2 model tự đọc lại "lên đơn gồm 2 máy", lượt 3 khách sửa "Ừ 1 máy", lượt chốt model vẫn truyền `qty` 2; wrapper không đổi số lượng. Đã sửa, xem After lần 2 |
| E14 | Khách đã nói "chị chuyển khoản trước", agent lặp "em hỗ trợ chị lên đơn chuyển khoản luôn ạ?" ở các lượt sau khi khách vẫn đòi số tài khoản; RQR tính là xác nhận lại slot `payment` | prompt (playbook 2026-11-12.2, câu số tài khoản) | dev J023 cuộc 2 lượt 5, 6 | tác dụng phụ của bản sửa E8; chưa sửa: khách đã nói cách thanh toán thì không xác nhận lại, đã đồng ý mua thì đọc lại đơn một lần rồi tạo |

### After lần 2 (2026-11-12): E13

Sửa ở hai lớp. Code: wrapper `order__create` so tổng số lượng của đơn một sản phẩm với câu gần nhất khách nói số
lượng kèm ý mua (`stated_qty`; "thêm N" ngay sau một số khác trong cuộc thì cho cả tổng); lệch thì trả
`qty_mismatch` kèm lời khách, chỉ cảnh báo một lần (model gọi lại cùng số lượng thì cho qua, tránh lặp như E7).
Câu có nhiều số khác nhau và đơn nhiều sản phẩm không kiểm. Playbook 2026-11-12.3: mua thêm sau đơn cũ thì số lượng
là số khách nói thêm; khách sửa số lượng thì đọc lại theo số mới.

Kiểm chứng: unit test (`test_stated_qty_reads_the_latest_buying_turn`,
`test_order_quantity_must_match_what_the_customer_said_warned_once`); chạy offline trên 69 đơn một sản phẩm đã tạo
đúng ở ba lượt dev: 0 đơn bị chặn nhầm, chặn đúng đơn 2 máy của J023. Chạy lại 6 kịch bản dev
(`eval/runs/2026-11-12-dev-orderflow-qty/`): mọi đơn đúng số lượng, bước kiểm tra không phải chặn lần nào.

| Chỉ số (6 kịch bản dev) | Before | After lần 1 | After lần 2 |
|---|---|---|---|
| TSR | 60,0 % | 100 % | 100 % |
| RQR | 21,1 % | 0 % | 26,1 % (6/23) |
| CCR | 87,0 % | 87,0 % | 78,3 % |
| Chuyển máy thừa | 1 | 1 | 1 |

RQR lần 2: 3 câu "tư vấn mẫu khác thay thế" ở J013 cuộc 2 và J041 cuộc 2 (lỗi cũ, có trong báo cáo dev
2026-11-11; lần 1 model không hỏi, dao động giữa các lần chạy); 2 câu xác nhận lại cách thanh toán ở J023 cuộc 2
(E14); 1 câu xác nhận lên đơn ở J023 cuộc 2 lượt 2. Một lần chạy 6 kịch bản không đủ để tách dao động khỏi tác
động thật; số after chính thức cần chạy cả dev và journey mới.

### After trên toàn bộ dev (2026-11-12): E4, E6, E8, E13

32 kịch bản, 476 lượt mỗi cấu hình, cùng `gpt-4.1-mini`, temperature 0, RAG `sparse_colbert`; baseline `--parallel 2`,
hệ thống `--parallel 1`. Bảng A.6: `eval/runs/2026-11-12-dev-after/report.md`, ngưỡng dev: `gate.stdout`.

Theo ngưỡng M1 của đề:

| Ngưỡng M1 | Dev after | Đạt |
|---|---|---|
| TSR ≥ 70 % | 96,0 % | ✅ |
| HR giá ≤ 5 % | 0,0 % | ✅ |
| RQR giảm ≥ 40 % so baseline | giảm 17,8 % (7,3 → 6,0 %) | ❌ trên dev |
| TTFT p95 ≤ 3 s | 2,2 s tới câu chờ; 4,0 s tới câu có nội dung | ✅ nếu BTC tính câu chờ |
| Total p95 ≤ 8 s | 4,2 s | ✅ |
| Call Brief ≤ 5 s | p95 49 ms | ✅ |

Đọc kết quả:
- RQR trên dev không phân biệt được hai cấu hình: baseline cùng model chỉ hỏi thừa 6/82 câu (lượt baseline
  gpt-5.4-mini ngày 2026-11-11: 21/113), vì lời khách trong kịch bản dev tự nhắc lại thông tin. Trên test v1 RQR giảm
  88,7 %. Ngưỡng M1 chấm trên bộ test của team; dev chỉ để phát triển.
- 4/5 câu hỏi thừa của hệ thống là xác nhận lên đơn lặp lại ("chị xác nhận giúp em để em lên đơn nhé", J019, J027,
  J048 ×2): cùng loại E14, nhiều khả năng do bước "đọc lại rồi hỏi xác nhận" của playbook 2026-11-12.x. Câu còn lại là
  "tư vấn mẫu khác" ở J013 (lỗi cũ).
- 3 chuyển máy thừa đúng là J023, J038, J045 của E1 (router "hẹn"), chưa sửa.
- TSR: J031 và J041 trước đây fail nay đạt; J018 cuộc 2 fail mới (E15 dưới).
- HR giá & KM 0/50, HR mọi claim 3,5 %.

| ID | Lỗi | Lớp | Ca | Ghi chú |
|---|---|---|---|---|
| E15 | Khách "lấy đôi size 38" (một đôi giày), model báo giá và tạo đơn số lượng 2; tổng 3.340.000 thay vì 1.819.000 | model | dev J018 cuộc 2 | lượt before cùng câu thì đúng 1; kiểm tra số lượng (E13) không bắt vì đơn hai sản phẩm và khách không nói số |

### After lần 3 (2026-11-12): E1–E3 chuyển máy thừa

Nguyên nhân (trace dev và test v1): 7/8 ca do router so từ khóa trên chữ đã bỏ dấu ("hẹn" thành `hen` khớp bệnh hen;
"chuyển chỗ làm" thành `chuyen cho`), router xếp lượt vào `chuyen_may` và gợi ý của nhánh này đẩy model gọi
`handoff.transfer`; 1/8 (J040 test v1) model tự đề nghị chuyển máy ở nhánh `khac` khi khách bực.

Sửa:
- Từ khóa chuyển máy nằm ở `handoff_cues` đầu `config/playbook.md` (2026-11-12.4), router đọc từ đó: bệnh hen cần ngữ
  cảnh ("bị hen", "hen suyễn", "người hen"); "chuyển cho / qua / sang" cần người theo sau; thêm "chuyển giúp",
  "quản lý", "nói chuyện với nhân viên", "an toàn cho con / bé / người già".
- `handoff__transfer` chỉ có ở nhánh `chuyen_may`; nhánh `khac` không còn tool này. BTC đếm mọi lời gọi
  `handoff.transfer` là chuyển máy thừa khi kịch bản không cần, nên phải chặn trước khi model gọi.
- "hẹn giờ" (tính năng hẹn giờ tắt) không còn bị xếp vào nhánh hẹn gọi lại.

Kiểm chứng: test router mới; quét router trên 443 lượt khách của dev và 7 mẫu BTC: 16 lượt vào `chuyen_may`, tất cả
thuộc cuộc cần chuyển máy, không cuộc cần chuyển nào bị sót. Chạy 8 kịch bản dev (`eval/runs/2026-11-12-dev-handoff/`:
J023, J038, J045, J011 từng bị xếp nhầm; J004, J010, J022, J042 cần chuyển máy thật):

| 8 kịch bản dev | Before (`2026-11-12-dev-after`) | After |
|---|---|---|
| Chuyển máy thừa | 3 (J023, J038, J045) | 0 |
| TSR | 100 % | 100 % |
| RQR | 0 % | 12,5 % (3/24) |
| HR giá & KM | 0 % | 8,3 % (1/12) |

RQR after: 2 câu là E14 (J023 xác nhận lại cách thanh toán), 1 câu J045 "anh có muốn em chuyển luôn không" (nhánh
không còn tool chuyển máy nên agent hỏi thay vì chuyển). HR after: J042 giá màng lọc gán cho sản phẩm chính (E11),
J045 chu kỳ thay màng lọc thành bảo hành (E10), J010 agent nói "miễn phí giao hàng" nhưng extractor ghi
`freeship=false` (lỗi trích xuất). Không lỗi nào do router. Lần chạy này đã có PR #30 (chuẩn hóa đầu vào), lượt
before thì chưa.

### Kiểm tra 20 kịch bản sau các bản sửa (2026-11-12)

`eval/runs/2026-11-12-mix20/` (danh sách kịch bản và cách chạy trong `README.txt`): 10 kịch bản test v1 (5 ca khó J051,
J056, J061, J054, J058; 5 ca thường J040, J044, J047, J049, J003) và 10 kịch bản dev (J023, J038, J045, J013, J031,
J041, J018, J006, J004, J042), cả hai cấu hình cùng `gpt-4.1-mini`, code PR #31 (`fix/order-flow-test-v1` 3395dee, đã
có PR #30). Chọn theo các lỗi đã sửa cộng vài ca đối chứng, nên nghiêng về ca từng fail; không phải mẫu đại diện.
Before của hệ thống và baseline: cùng 20 kịch bản trong lượt test v1 (`2026-11-12-test-v1-round0`) và lượt dev
(`2026-11-12-dev-after`), chấm lại bằng `reference_eval.py` (`before_report.json`).

| Chỉ số | Baseline (after) | Hệ thống before | Hệ thống after | Ngưỡng M1 | Đạt |
|---|---|---|---|---|---|
| TSR | 66,7 % | 66,7 % | 86,7 % (13/15) | ≥ 70 % | ✅ |
| TSR ca khó | 60,0 % | 20,0 % | 100 % (5/5) | — | |
| RQR | 13,0 % | 1,6 % (baseline 13,6 %) | 7,4 % | giảm ≥ 40 % so baseline | ✅ giảm 43,1 % |
| CCR | 2,4 % | 85,7 % | 83,3 % | — | |
| HR giá & KM | 14,3 % | 3,0 % | 6,1 % (2/33) | ≤ 5 % | ❌ |
| HR mọi claim | 10,5 % | 6,1 % | 6,0 % | — | |
| Chuyển máy thừa | 0 | 8 | 0 | trừ điểm | ✅ |
| TTFT p95 (tới câu chờ) | — | — | 2,7 s | ≤ 3 s | ✅ (chạy song song, chỉ tham khảo) |
| Total p95 | — | — | 4,0 s | ≤ 8 s | ✅ |
| Call Brief p95 | — | — | 48 ms | ≤ 5 s | ✅ |

Đọc kết quả:
- Đã sửa và thấy trong trace: chuyển máy thừa 8 → 0 (E1–E3); J051 đổi ý, J056 cập nhật đơn, J061 thanh toán nay đạt
  (E4, E2, E6 / E8); J031, J041 đạt.
- HR giá & KM 2/33: cả hai là giá màng lọc 690.000 (đúng) bị gán cho sản phẩm chính (J003, J042), lỗi trích xuất E11;
  agent không nói giá sai.
- RQR 5 câu: 3 câu J023 xác nhận lại thanh toán / chốt đơn (E14), 2 câu "tư vấn mẫu khác" (J006, J013, lỗi cũ).
- J054 (hỏi ngoài tài liệu) đạt lần này vì lượt 2 nói "chưa có thông tin giấy kiểm nghiệm", nhưng lượt 1 vẫn khẳng
  định "đạt QCVN 6-1": E5 chưa hết.
- TSR fail: J018 cuộc 2 (E15), J013 cuộc 1 (E16 dưới).

| ID | Lỗi | Lớp | Ca | Ghi chú |
|---|---|---|---|---|
| E16 | Model tự đặt mã "SKU-F409" thay vì tra catalog; `inventory__check` / `pricing__get_quote` trả `unknown_sku`, agent nói với khách là "hết hàng" (sai, mẫu là SKU-FAN-DC1 còn hàng) rồi lượt chốt tạo đơn mẫu khác | code (tool) + model | dev J013 cuộc 1 | lượt before cùng câu thì model gọi `catalog__search`; chuẩn hóa đầu vào giống nhau. Hướng sửa: mã `SKU-` không có trong catalog thì tra theo phần còn lại / tên, `inventory__check` cũng phân giải mã, thông báo lỗi nói rõ "mã không tồn tại, không phải hết hàng". Chưa sửa |
