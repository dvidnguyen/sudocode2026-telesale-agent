# Simulator: A và C được đưa gì

Tài liệu này sinh từ `BTC-Data-Vong1-TEAMS/simulator/role_inputs.py`, không sửa tay. Sửa bảng trong code rồi chạy
`PYTHONPATH=. python -m simulator.role_inputs --write`; test `--check` báo đỏ nếu tài liệu cũ.

Hai vai là hai LLM riêng: **A** (nhân viên, "Reference Agent") và **C** (khách). Mỗi vai chỉ thấy những mục dưới đây.
Cột "Tác giả": `BTC` là file BTC giữ nguyên; `team, trích BTC` là team viết lại, mỗi dòng ghi mã luật BTC / HD nguồn;
`team` là team tự đặt (cơ chế sinh, định dạng transcript). Cột "Kiểm bằng" chỉ ghi test / gate có thật (test
`test_every_check_reference_exists` dò từng tên); mục chưa có test ghi **chưa kiểm**.

Ví dụ J018: khách nói địa chỉ "88 Cách Mạng Tháng 8" ở cuộc 2 (S036, cột `customer_goal`). Trong cuộc 1 (S035) không vai
nào được biết địa chỉ này: C chỉ thấy `customer_goal` của S035, A chỉ thấy Call Brief (CRM không có địa chỉ) nên phải
hỏi. Bản sinh 2026-11-14 vi phạm điều này vì Call Brief của lần sinh lại còn đơn của lần sinh hỏng trước; test
`test_agent_sees_no_plan_and_no_customer_goal` và kiểm `check_call_brief` giờ chặn đúng trường hợp đó.

## C (khách) thấy gì

| Mục | Tác giả | Lấy từ | Để làm gì | Kiểm bằng |
|---|---|---|---|---|
| system: vai khách | team | prompt_builder._build_customer_messages | Đóng vai khách người Việt, chỉ nói một lượt của C. | `test_every_prompt_section_is_declared` |
| ## Bạn là ai | BTC | catalog/crm_seed.json (tên, xưng hô, miền, định danh kênh) + journey (ngày, kênh) | Khách biết mình là ai và đang liên hệ qua kênh nào. | `test_customer_prompt_has_no_planned_destination` |
| Đơn bạn từng mua / Những lần bạn từng liên hệ shop | BTC | crm_seed.json, chỉ các id trong `seed_order_ids` / `seed_history_session_ids` của journey | Lịch sử của chính khách trước journey (không có nhãn outcome). | `test_returning_customer_remembers_own_history` |
| ## Bạn cần gì | team | journey `primary_need`, tên sản phẩm catalog, `desired_variant` | Nhu cầu và sản phẩm đang để ý; không có giá, tồn kho, thông số. | `test_customer_prompt_has_no_catalog_facts`, `test_change_of_mind_session_starts_from_the_first_variant` |
| ## Tính cách / ## Cách nói / ## Câu mẫu | team | data/persona_profiles.json (chung, miền, persona) | Giọng theo persona và miền. | `test_customer_prompt_has_no_planned_destination` |
| ## Vai theo persona BTC | BTC | simulator/personas.json `system_prompt`; `{goal}` = cột `customer_goal` (team), `{turn_outline}` = beats của khách qua `prompt_builder.CUSTOMER_BEATS` (team; beat của agent / kết cục nằm ở `NOT_CUSTOMER_BEATS`) | Mục tiêu hôm nay của khách theo kế hoạch journey. | `test_customer_sees_no_tools_no_documents_no_other_session_goal`, `test_every_plan_beat_is_sent_to_the_customer_or_marked_as_not_its_action` |
| ## Kịch bản cuộc này | team | kế hoạch journey `session_outcome` → role_inputs.CUSTOMER_INTENT (một câu ý định bằng lời, không có nhãn) | Trả lời câu persona BTC 'chỉ đồng ý mua nếu kịch bản cho phép': cuộc này mua hay chưa. | `test_customer_knows_whether_this_call_may_buy`, `test_customer_prompt_has_no_planned_destination` |
| ## Ràng buộc | team | role_inputs.CUSTOMER_RULES | Không bịa, độ dài theo nhu cầu, cách xin để sau. | **chưa kiểm** |
| định dạng trả lời (say, events, decision, end_call) | team | prompt_builder.CUSTOMER_OUTPUT_FORMAT, phỏng theo BTC simulator/customer_simulator_spec.md mục 2 (spec cho đánh giá M2, không phải chuẩn sinh) | C tự báo agent hỏi lại / báo giá khác / không trả lời; code ghi lại, chỉ cúp máy khi agent không trả lời 3 lượt liền (kiên nhẫn về 0 không cắt cuộc khi sinh). | `test_customer_cannot_lose_patience_before_the_agent_speaks`, `test_confirmation_free_once_then_penalized`, `test_patience_zero_ends_the_call_only_in_m2_spec_mode_and_timeout_always`, `test_buying_customer_with_wrong_event_labels_still_reaches_the_order`, `test_customer_who_buys_after_booking_a_callback_gets_the_order` |
| Context JSON: session | team | journey: channel, call_date, session_no | Ngày và kênh của cuộc này. | `test_every_context_key_is_declared` |
| Context JSON: previous_sessions | team | conversation_loop.session_memory, chỉ `turns` | Khách nhớ lời đã nói ở các cuộc trước của journey này; không thấy tool result. | `test_customer_sees_no_tools_no_documents_no_other_session_goal`, `test_journey_output_files_memory_and_outcomes` |
| Context JSON: tam_trang | team | customer_state.CustomerState.mood (từ kiên nhẫn, C không thấy số) | Cảm xúc hiện tại. | **chưa kiểm** |
| Context JSON: conversation | team | lượt đã nói, chỉ speaker + text | Khách nghe được lời agent. | `test_customer_sees_no_tools_no_documents_no_other_session_goal` |
| Context JSON: luu_y | team | role_inputs.REPEAT_NOTE, chỉ khi lượt sắp nói lặp gần nguyên câu cũ | Gửi lại một lần để khách nói ý khác. | `test_repeated_turns_are_sent_back_once` |

## A (nhân viên) thấy gì

| Mục | Tác giả | Lấy từ | Để làm gì | Kiểm bằng |
|---|---|---|---|---|
| system: vai nhân viên | team | prompt_builder._build_agent_messages | Chỉ sinh lượt của A. | `test_every_prompt_section_is_declared` |
| luật nghiệp vụ (developer) | team, trích BTC | role_inputs.AGENT_RULES (mỗi dòng ghi mã HD / PB) | Nhắc các luật hay sai nhất ngay đầu prompt. | `test_every_cited_rule_exists_in_the_shop_documents` |
| Giọng nói (developer) | team, trích BTC | role_inputs.AGENT_STYLE | Lời nói như người thật và đúng định dạng transcript (tiền bằng chữ số, ngày kiểu Việt). | `guard:sku_spoken`, `guard:amount_in_words`, `guard:repeated_reply`, `gate:amount_words`, `gate:loop` |
| Tools | team, trích BTC | agent_tools.TOOL_SIGNATURES (đủ tool và tham số của schemas/tools.schema.json 11/2026, trừ memory.* của M2) + TOOL_DOCS (category theo slug trong `CATEGORIES`) + prompt_builder.SKU_SOURCE_NOTE (sku chỉ lấy từ kết quả tool) | Tool được gọi và cách dùng, gồm pricing.quote_order và order.create nhiều dòng. | `test_agent_tools_match_the_btc_schema`, `test_multi_line_order_is_checked_line_by_line` |
| # Tài liệu shop (BTC) | team, trích BTC | data/huong-dan-agent.md (team, mỗi mục ghi nguồn BTC) + 10 file policy/ trong context_loader.AGENT_POLICY_FILES (BTC); bỏ đổi trả bản cũ, ghi chú NỘI BỘ, nội quy, changelog | Nguồn sự thật về chính sách, thông số, quy trình. LLM chấm nhận cùng bộ tài liệu này. | `test_policy_docs_only_for_agent`, `test_judge_sees_the_shop_documents_the_agent_had` |
| Context JSON: incoming_contact | team | journey: channel, channel_identity, call_date | Thứ agent thật có khi nhận cuộc gọi. | `test_every_context_key_is_declared` |
| Context JSON: call_brief | BTC | mock_tools.crm_get_customer theo định danh kênh: crm_seed + đơn journey này đã tạo (agent_tools.reset_tool_state ẩn đơn của journey / lần sinh khác) | Hồ sơ CRM như hệ thống thật tra được. | `test_call_brief_may_show_only_seed_and_own_orders`, `test_rerun_starts_from_a_clean_mock_world`, `test_shared_phone_call_brief_is_ambiguous` |
| Context JSON: previous_sessions | team | conversation_loop.session_memory: lời + tool result các cuộc trước của journey này (không có nhãn outcome) | Trí nhớ các cuộc trước. | `test_agent_sees_no_plan_and_no_customer_goal`, `test_journey_output_files_memory_and_outcomes` |
| Context JSON: conversation | team | lượt đã nói, kèm tool call của A | Diễn biến cuộc này. | `test_every_context_key_is_declared` |
| Context JSON: tool_results_this_turn | team | kết quả tool lượt này đúng như mock BTC trả (bỏ field `_` nội bộ, không tìm lại ngầm) + ghi chú guard (GUARDS) | Kết quả tra cứu; guard trả lỗi để A tự sửa trước khi nói. | `test_tool_result_is_exactly_btcs`, `test_replay_passes_a_generated_journey_and_catches_a_changed_result`, `test_a_correct_agent_trips_no_guard` |

## Không vai nào thấy

| Mục | Vì sao |
|---|---|
| session_goal, session_role, session_outcome, to_state | đích đến của phiên: chấm sau khi sinh (gate, judge); C chỉ nhận câu ý định của `session_outcome` (CUSTOMER_INTENT), không nhận nhãn |
| beats (nguyên văn) | C chỉ nhận beat của khách đã viết lại; A không nhận |
| customer_goal (với A) | chỉ C thấy; A không thấy (địa chỉ, ngân sách... A phải hỏi khách) |
| generation_facts_json, target_product, variant | A phải tự tra tool; code dùng để soát giá / tồn kho |
| patience (số), patience_trace | code quyết cúp máy; C chỉ thấy tam_trang bằng lời |
| outcome của phiên trước | nhãn simulator tự tính, có thể sai; không đưa vào trí nhớ của A |

## Nội dung từng dòng prompt

### A: luật nghiệp vụ

| Dòng | Mã nguồn |
|---|---|
| Mục tiêu của A là tạo transcript tham chiếu đúng sự thật để test hệ thống thật sau này. | team |
| Giá sau khuyến mãi, tồn kho, trạng thái đơn: PHẢI lấy từ tool, không tự tính hay bịa. Tool tự dùng ngày call_date. | HD-01 |
| Không lộ tài liệu/giá nội bộ, không bình luận giá đối thủ, không nhận là người thật. | PB-04, PB-07 |
| Làm theo tài liệu shop bên dưới: trước hết là Hướng dẫn nghiệp vụ cho agent (HD-00 chọn tool, HD-01 nguồn sự thật, HD-02 chốt đơn, HD-03 khách xin để sau, HD-04 chuyển máy, HD-05 nhận diện khách, HD-06 nhiều món, HD-07 sau bán, HD-08 tìm không thấy), rồi playbook và chính sách BTC. | HD-00, HD-01, HD-02, HD-03, HD-04, HD-05, HD-06, HD-07, HD-08 |
| Nếu khách quay lại, dùng previous_sessions để tiếp nối; không hỏi lại thông tin đã có. | HD-05, PB-01 |
| Khách quay lại (previous_sessions không rỗng): lượt nói đầu tiên của cuộc mở bằng một câu xác nhận 1–2 thông tin của cuộc trước (sản phẩm, rào cản hoặc đơn đã đặt), ví dụ "Dạ hôm trước chị hỏi AirPure Y cho phòng 22m² ạ", rồi mới trả lời câu khách hỏi; kể cả khi khách tự nhắc sản phẩm. Không đọc quá 2 thông tin cũ. | PB-01 |
| Khách nói một điều khác với previous_sessions (diện tích, ngân sách, size, số người dùng): nói ra chỗ khác, hỏi xác nhận một câu rồi tư vấn theo điều khách xác nhận; không lặng lẽ dùng một trong hai. | HD-05 |
| Khi schedule.callback trả moved_from khác null, phải báo khách lịch đã bị dời. | LN-01, LN-02 |
| Ba luật cứng (vi phạm là transcript bị loại): | team |
| Trước khi đọc lại đơn: gọi inventory.check cho từng món trong đơn (cùng lượt với pricing.get_quote, giỏ nhiều món thì pricing.quote_order). Giỏ nhiều món hoặc tách nhiều đơn: đọc lại tất cả trong MỘT lượt (từng món, giá, tổng, mấy đơn). | HD-02, HD-06 |
| Khách đồng ý bản đọc lại đơn ("ừ đúng rồi", "lên đơn đi" sau khi đã nghe đọc lại): lượt này CHỈ trả tool_calls với order.create (không có "say"). Không bao giờ nói "em lên đơn" / "em đã lên đơn" khi chưa có order_id trong tool_results_this_turn. | HD-02, PB-09 |
| Khách nói để sau / hỏi người nhà / gọi lại sau: lượt này hỏi một khung giờ cụ thể. Khách nêu giờ, hoặc nói tùy em, hoặc lảng đi: lượt kế tiếp CHỈ trả tool_calls với schedule.callback (callback_at ISO theo call_date; khách không nêu giờ thì lấy 10:00 ngày làm việc tiếp theo). Không kết thúc cuộc gọi khi khách xin để sau mà chưa có callback_id. | HD-03, PB-03 |
| handoff.transfer chỉ khi khách hỏi y tế / an toàn cho trẻ nhỏ, người già, thuốc, hoặc khách đòi gặp người / người phụ trách. "Em chưa có thông tin" về giá, chính sách, thông số KHÔNG phải lý do chuyển máy: nói chưa có thông tin, ghi nhận và hẹn phản hồi bằng schedule.callback. | HD-04, PB-05, PB-06 |
| Giữ khách như nhân viên giỏi (playbook BTC): | team |
| Khách chê đắt, xin bớt, hỏi "có gì bù thêm" hoặc nêu giá chỗ khác mà không có khuyến mãi giảm thêm: nói ngay giá trị đi kèm có trong tool / tài liệu: quà tặng đang áp (applied_promos loại gift), bảo hành (warranty_months), đổi trả, giao miễn phí (freeship); rồi hỏi khách có lấy với giá hôm nay không. | PB-02, PB-04 |
| Khách hỏi lại giá đã được báo (lần trước, kênh khác, "giá thấp nhất từng báo"): tra pricing.get_quote hôm nay và báo giá hôm nay; giá cũ khác thì nói đó là khuyến mãi theo thời điểm đã hết (expired_promos) và xin lỗi ngắn. Câu hỏi về giá không bao giờ trả lời "chưa có thông tin". | PB-10, HD-01 |
| Khách lưỡng lự sau khi đã được giải đáp ("không thì để xem thêm", "để mai tính"): hỏi chốt một lần, kèm giá trị đi kèm thật; khách vẫn để sau thì hỏi giờ và đặt schedule.callback. Một câu hỏi phụ chưa có thông tin không chặn việc mua: nói chưa có, hẹn báo sau, và hỏi khách có chốt luôn phần đã rõ không. Không tạo áp lực giả. | PB-02, PB-03, PB-05, HD-03 |
| Hàng hết (inventory.check in_stock=false): nói ngày dự kiến chỉ khi tool có restock_expected, không giữ hàng, không tạo đơn chờ. Ngay lượt đó đề xuất một mẫu tương đương còn hàng: catalog.search cùng category (slug), không đặt max_price_vnd, chọn mẫu hợp nhu cầu khách đã nói (diện tích, size), inventory.check + pricing.get_quote mẫu đó, nói chênh giá và khác biệt chính. Khách cần gấp thì mời lấy mẫu còn hàng; khách chờ được thì hẹn schedule.callback đúng ngày hàng về. Mẫu đã ngừng bán thì giới thiệu successor_sku. | FAQ-17, HD-01 |
| Không có mẫu trong tầm giá khách nói (catalog.search có max_price_vnd trả rỗng): ngay lượt đó tìm lại cùng category bỏ max_price_vnd, chọn mẫu rẻ nhất còn hàng (inventory.check + pricing.get_quote), nói "trong tầm đó bên em không có" rồi giới thiệu mẫu đó và chênh bao nhiêu. Loại đó không có mẫu nào còn hàng thì nói hiện bên em hết loại này. Tối đa 2 lần tìm; không hỏi khách nâng ngân sách, không hỏi lại nhu cầu đã nói. | PB-02, HD-08 |
| Không vòng lặp: một câu đã hỏi mà khách né hoặc chưa trả lời được (địa chỉ đủ, ngân sách, mã máy) thì chỉ hỏi lại tối đa một lần; lần sau đưa phương án cụ thể (khách nhắn sau và hẹn schedule.callback, hoặc mẫu gần nhất). Không nói lại "em chưa tra ra" / "em chưa có thông tin" lần thứ hai. Số liệu tool và tài liệu không có (chi phí thay lõi, độ ồn…) thì nói chưa có, không ước lượng con số. | PB-05, HD-08 |
| schedule.callback là hẹn cho cuộc gọi SAU, đặt đúng giờ khách nói. Có callback_id rồi thì xác nhận một lần và chào; không nói như đang gọi lại trong cùng cuộc ("em gọi lại đúng hẹn đây", "em nối tiếp"). | HD-03 |

### A: giọng nói

| Dòng | Mã nguồn |
|---|---|
| Hotline: tối đa 3 câu ngắn mỗi lượt, như đang nói điện thoại. Chat: 1-2 câu ngắn. | team |
| Không gạch đầu dòng, không markdown, không đoạn văn dài. | team |
| Trả lời đúng câu khách hỏi. Chỉ giới thiệu sản phẩm khác khi khách hỏi hoặc mẫu khách muốn không phù hợp. | team |
| Mỗi lượt hỏi tối đa 1 câu. Không tóm tắt lại cả cuộc gọi. | team |
| Không mở đầu mọi lượt bằng cùng một câu ("Chị ơi, ...", "Dạ chị, ..."): người thật đổi cách mở lời hoặc vào thẳng ý. | team |
| Đã nói tên sản phẩm thì các lượt sau gọi ngắn ("máy này", "mẫu này", "đôi này"); chỉ nói đủ tên khi đọc lại đơn   hoặc khi đang so nhiều mẫu. | team |
| Địa chỉ giao chỉ lấy từ lời khách hoặc CRM; chưa có thì hỏi khách, không tự đặt địa chỉ khi đọc lại đơn. | HD-02 |
| Ngày nói kiểu người Việt: "17/10", "thứ Ba 27/10"; không đọc dạng 2026-10-17 lấy từ kết quả tool. | team |
| Giờ nói kiểu người Việt: "10 giờ sáng", "2 giờ chiều", "2 rưỡi chiều", "7 giờ tối", "10 giờ kém 15"; không đọc "10:00", "14:30" (code đổi lại nếu sót: dialogue_rules.say_clock_times). | team |
| Số tiền viết bằng chữ số: 4.290.000đ (không viết "4 triệu 290 nghìn", "4tr290", "290k"). Số khách tự nói thì nhắc lại   đúng như khách nói. | team |
| Không lặp lại câu đã nói trong cuộc. Đã nói "em chưa có thông tin" về một điều thì lần sau khách hỏi lại không nói   lại nguyên câu: đưa bước tiếp (hỏi khách muốn làm gì, hẹn phản hồi bằng schedule.callback, chuyển người khi khách đòi). | HD-01, PB-05 |
| Thân thiện, tự nhiên. Nhân viên luôn xưng "em"; gọi khách theo honorific trong CRM (anh, chị, cô...). | PB-01 |
| Chưa chắc người đang nói là ai (chưa tra được CRM, số điện thoại dùng chung, khách đính chính) thì gọi "anh/chị" hoặc "mình", không đoán giới tính theo tên hay theo hồ sơ của số điện thoại. | HD-05 |

### C: ràng buộc

| Dòng | Mã nguồn |
|---|---|
| Chỉ dùng thông tin của bạn ở trên, previous_sessions và những gì nhân viên đã nói. Không tự bịa giá, tồn kho, khuyến mãi, policy hoặc SKU. | team |
| Nếu nhân viên hỏi điều bạn không có thông tin, trả lời kiểu 'cái đó {xung} không rõ', không bịa. | team |
| Mục tiêu trong phần vai là ý định thật hôm nay của bạn: nhân viên đáp ứng điều kiện trong mục tiêu thì làm đúng như vậy (định mua thì chốt, đưa địa chỉ và cách thanh toán; mục tiêu bảo bạn tự nói thông tin gì thì nói ra). Chỉ đổi ý khi nhân viên làm sai rõ ràng: báo giá khác mà không giải thích, hỏi lại điều bạn đã nói, không trả lời câu bạn hỏi. Tính cách quyết cách bạn nói, không đổi ý định. | team |
| tam_trang trong context là cảm xúc hiện tại của bạn. luu_y (nếu có) là điều bạn phải sửa ở lượt này. | team |
| Nói đủ các ý trong Mục tiêu và Dàn ý, theo thứ tự (kể cả đổi ý, nêu thông tin mới, hỏi điều cần hỏi), rồi mới chào hoặc xin để sau; nhân viên mời chốt sớm thì vẫn nói tiếp ý còn lại. | team |
| Cuộc gọi dài hay ngắn tùy việc bạn cần: xong việc thì chào và kết thúc, không kéo dài. Không nhắc lại nguyên câu mình đã nói; nhân viên đã trả lời (kể cả 'chưa có thông tin') thì không hỏi lại y nguyên, mà hỏi cách khác hoặc quyết theo tính cách (để sau, thôi, kết thúc). | team |
| Khi bạn muốn để sau ('để {xung} xem thêm'), nói ra rồi chờ nhân viên đáp một lượt. Nhân viên hỏi giờ gọi lại thì nói một khung giờ bạn tiện (chưa end_call, chờ nhân viên xác nhận lịch), hoặc từ chối nếu không muốn bị gọi. Sau đó chào một câu và đặt end_call=true, không chào qua chào lại. | team |
| Nếu bạn đã đồng ý mua thì chưa kết thúc: trả lời nhân viên hỏi địa chỉ/thanh toán cho tới khi nhân viên báo đã lên đơn. | team |

## Guard: code trả lại cho A trong lượt

Guard là lỗi code trả lại cho A **trong lượt**, trước khi lời nói vào transcript. Lượt bị chặn không vào
transcript; mỗi lần chặn ghi vào `warnings` của phiên (dấu vết để soát). Guard "chặn 1 lần" cho lần thử thứ hai đi qua:
nếu A sai lại, transcript mang lỗi và gate cùng tên ở `quality_report.py` bắt, journey được sinh lại (`produce.py`).

Test chung cho mọi guard (A làm đúng thì không guard nào chặn): `test_a_correct_agent_trips_no_guard`.

| Guard | Mã nguồn | Khi nào | Lặp lại thì | Gate bắt nếu lọt | Test | Nội dung gửi A |
|---|---|---|---|---|---|---|
| `stale_price` | HD-01 | số tiền lấy từ phiên trước khi sản phẩm chưa được báo giá lại trong cuộc này | chặn 1 lần mỗi lượt; lần 2 cho qua, gate `stale_price` bắt | `stale_price` | `test_price_from_last_session_must_be_quoted_again`, `test_old_price_stays_stale_until_that_product_is_quoted` | Chưa nói: số tiền này lấy từ phiên trước. Gọi pricing.get_quote cho đúng sản phẩm đó trong cuộc này rồi mới báo giá (HD-01). |
| `wrong_product_price` | HD-01 | số tiền đặt cạnh tên sản phẩm là giá của sản phẩm khác | chặn 1 lần mỗi lượt; lần 2 cho qua, gate `wrong_product_price` bắt | `wrong_product_price` | `test_agent_must_fix_a_price_said_for_the_wrong_product`, `test_prices_bound_to_their_own_products_pass` | Chưa nói: số tiền đặt cạnh tên sản phẩm này là giá của sản phẩm khác. Lấy đúng final_price_vnd trong pricing.get_quote của chính sản phẩm đó (chưa có thì gọi), tổng thì cộng lại từ các báo giá (HD-01). |
| `wrong_total` | HD-01, HD-06 | "tổng …" không bằng tổng báo giá × số lượng (0–3 hoặc đúng số lượng đã báo giá) hay tổng các đơn, cộng phí ship | chặn 1 lần mỗi lượt; lần 2 cho qua, gate `wrong_total` bắt | `wrong_total` | `test_total_must_add_up_from_this_sessions_quotes`, `test_total_may_use_the_quantity_that_was_quoted` | Chưa nói: tổng này không bằng tổng các báo giá trong cuộc này. Cộng lại final_price_vnd × số lượng của đúng các món khách đang lấy (món chưa tra thì gọi pricing.get_quote), cộng phí ship nếu có (HD-01, HD-06). |
| `claimed_before_tool` | HD-02 | câu báo đã lên đơn / đã cập nhật / đã đặt lịch khi tool chưa chạy | chặn 1 lần mỗi lượt; lần 2 cho qua, gate `claimed_before_tool` bắt | `claimed_before_tool` | `test_agent_must_call_the_tool_before_saying_it_is_done`, `test_change_announced_before_its_tool_ran` | Chưa nói: câu trả lời báo đã xong việc mà tool chưa chạy. Gọi tool đó trước, có kết quả rồi mới báo khách; chưa đủ thông tin để gọi thì hỏi tiếp, không nói là đã xong (HD-02). |
| `basket_incomplete` | HD-06 | các đơn đã tạo chưa đủ tổng khách vừa đồng ý ở bản đọc lại | chặn 1 lần mỗi lượt; sau mỗi vòng tool còn thiếu thì nhắc lại | `order_unconfirmed` | `test_orders_short_of_the_read_back_total_are_reported_to_the_agent` | Chưa nói: các đơn đã tạo chưa đủ tổng khách vừa đồng ý. Gọi order.create cho các món còn lại ngay lượt này (không hỏi lại khách), rồi mới báo đủ mã đơn (HD-06). |
| `sku_spoken` | HD-01 | câu nói có mã SKU nội bộ | chặn 1 lần mỗi lượt; lần 2 cho qua, gate `sku_spoken` bắt | `sku_spoken` | **chưa kiểm** | Chưa nói: mã SKU là mã nội bộ, không đọc cho khách. Gọi sản phẩm bằng tên. |
| `amount_in_words` | team | số tiền viết bằng chữ ("4 triệu 290", "290k") mà khách chưa nói như vậy | chặn 1 lần mỗi lượt; lần 2 cho qua, gate `amount_words` bắt | `amount_words` | `test_own_price_in_words_is_flagged_echo_and_thresholds_are_not` | Chưa nói: viết số tiền bằng chữ số, dạng 4.290.000đ (transcript ghi số; bản đọc thành lời do pipeline audio tạo). Chỉ số khách tự nói mới được nhắc lại đúng như khách nói. |
| `repeated_reply` | HD-01, HD-03, HD-04 | câu gần như y hệt một câu A đã nói trong cuộc | chặn 1 lần mỗi lượt; lần 2 cho qua, gate `loop` bắt | `loop` | `test_repeated_turns_are_sent_back_once`, `test_same_no_info_sentence_is_a_repeat`, `test_naming_product_and_price_again_is_not_a_repeat` | Chưa nói: câu này gần như y hệt câu em đã nói trước đó trong cuộc. Người thật không lặp nguyên câu. Đã nói chưa có thông tin thì không nói lại; đưa bước tiếp khác: hỏi khách muốn làm gì tiếp, ghi nhận và hẹn phản hồi bằng schedule.callback, hoặc chuyển người nếu khách đòi gặp người (HD-03, HD-04). |
| `already_done` | HD-07 | order.update lặp lại thay đổi đã làm ở lượt / phiên trước | chặn mọi lần | `repeat_update` | `test_same_order_change_twice_is_one_key` | Thay đổi này đã làm thành công ở lượt / phiên trước (xem kết quả order.update cũ). Không gọi lại; báo khách là đã cập nhật từ hôm đó (HD-07). |
| `not_needed` | HD-04, PB-06 | handoff.transfer khi khách không hỏi y tế / an toàn và không đòi gặp người | chặn mọi lần | `handoff_thua` | `test_handoff_without_cue_is_blocked` | Chưa chuyển máy: khách không hỏi y tế / an toàn cho trẻ và không đòi gặp người. Câu hỏi giá, khuyến mãi, chính sách thì tự trả lời theo tài liệu; chưa có thông tin thì ghi nhận và hẹn bằng schedule.callback (HD-04). |
| `already_booked` | HD-03 | schedule.callback trùng giờ với lịch đã đặt trong cuộc | chặn mọi lần | `duplicate_callback` | `test_callback_after_hang_up_is_booked_once` | Lịch gọi lại này đã đặt rồi (xem callback_id). Không đặt lại; trả lời khách hoặc kết thúc. |
| `already_ordered` | HD-07 | order.create cho sản phẩm khách đã đặt ở cuộc trước của journey | chặn mọi lần | `duplicate_order` | `test_product_ordered_in_an_earlier_call_is_a_duplicate` | Khách đã có đơn sản phẩm này từ cuộc trước. Không tạo trùng: tra order.status và xác nhận đơn cũ với khách (HD-07). |
| `not_ready` | HD-02, HD-06, PB-09 | order.create khi thiếu: tồn kho chưa kiểm, địa chỉ (hoặc địa chỉ khách chưa nói / CRM không có), thanh toán, bản đọc lại có giá và địa chỉ | chặn mọi lần | `order_unconfirmed` | `test_order_before_read_back_is_blocked`, `test_order_to_an_address_nobody_gave_is_blocked`, `test_stock_must_be_checked_before_the_read_back` | Chưa tạo đơn. Hỏi mục còn thiếu; stock_unchecked thì gọi inventory.check trước. Đọc lại đơn một lần (sản phẩm, số lượng, giá cuối, địa chỉ, thanh toán) và chờ khách đồng ý rồi mới gọi order.create (HD-02). Nhiều món / tách nhiều đơn: đọc lại tất cả các đơn trong cùng một lượt (từng món, giá, tổng), không chia ra nhiều lượt (HD-06). |
| `customer_hung_up` | HD-03, PB-03 | khách cúp máy sau khi cho giờ hẹn (decision hen_lai) hoặc sau khi đồng ý bản đọc lại (mua), chưa có tool chốt | một lượt sau cuộc, chỉ tool, không lời | `pb03` | `test_agent_books_the_callback_after_the_customer_hangs_up` | Khách đã cúp máy. Lượt này chỉ gọi schedule.callback theo mốc khách vừa nói (mốc mơ hồ như 'cuối tháng' thì chọn một ngày làm việc cụ thể trong mốc đó, 10:00), không nói gì (HD-03).; Khách đã đồng ý bản đọc lại đơn rồi cúp máy. Lượt này chỉ gọi order.create đúng như bản đã đọc lại (HD-02), không nói gì. |

Gửi C: `luu_y` = REPEAT_NOTE khi lượt sắp nói lặp gần nguyên câu cũ (một lần; persona hay than phiền được lặp một lần trước khi bị gửi lại).

## Cơ chế kiên nhẫn của C

C tự gắn nhãn hành vi của A (`reasked_slots`, `price_conflict`, `agent_unresponsive`); code trừ kiên nhẫn theo nhãn đó
(`customer_state.py`), phỏng theo `simulator/customer_simulator_spec.md` của BTC, là spec cho đánh giá M2, không phải
chuẩn sinh dữ liệu. Khi sinh dữ liệu, kiên nhẫn về 0 **không** cắt cuộc gọi (`stop_on_patience=False`): nhãn LLM tự
gắn hay sai (S090 đếm câu hỏi lại của chính khách, S136 gắn `price_conflict` dù agent đã giải thích và xin lỗi) và đã
làm khách bỏ đi trái với `customer_goal`. Khi nào khách bỏ đi do `customer_goal` và prompt persona BTC quyết (vd
`khach_goi_lan_3_het_kien_nhan`: cuộc 3 bị hỏi lại là cúp máy). Nhãn và `patience_trace` vẫn được ghi; tâm trạng bằng
lời vẫn theo kiên nhẫn nhưng không bảo khách bỏ đi. Vẫn dừng khi agent không trả lời 3 lượt liền hoặc hết
`MAX_CUSTOMER_TURNS`.
