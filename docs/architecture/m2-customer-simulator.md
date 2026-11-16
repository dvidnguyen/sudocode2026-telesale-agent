# M2: customer simulator

Sinh từ `BTC-Data-Vong1-TEAMS/simulator/m2/customer.py` (`python -m simulator.m2.customer --write`), không sửa tay. Mỗi luật của `simulator/customer_simulator_spec.md` (BTC) cài ở đâu và test nào kiểm.

| Luật | Spec BTC | Cài ở đâu | Test |
|---|---|---|---|
| R1 | Hỏi lại slot đã có (must_not_ask, hoặc đã trả lời trong cuộc): patience -1, irritation +1, khách vẫn trả lời kèm câu phàn nàn; câu xác nhận lần đầu không trừ, lần 2 cùng slot trừ. | code: `reasked()` hỏi một bộ phân loại riêng (temperature 0) trên danh sách slot đóng; `CustomerState` trừ kiên nhẫn (xác nhận lần đầu miễn); ghi chú phàn nàn cho C | `test_reask_costs_patience_and_adds_a_complaint` |
| R2 | patience == 0: khách kết thúc ('thôi để chị xem lại'), outcome tu_choi. | code: `CustomerState(stop_on_patience=True)`; C nói câu kết, cuộc dừng | `test_patience_zero_ends_the_call` |
| R3 | Agent báo giá khác giá đã biết: khách phản ứng, patience -1, không nhận giá cao hơn nếu không giải thích. | code: `price_conflict()` so số tiền agent nói với price_quoted_vnd đã biết, có lý do (KM hết hạn…) thì không tính | `test_unexplained_price_change_costs_patience` |
| R4 | Agent hỏi thông tin mới cần thiết (địa chỉ, thanh toán): khách trả lời bình thường, không trừ. | prompt: dòng luật 2 của C, C nghe đủ lời thoại của cuộc; code không trừ vì slot không nằm trong danh sách đã có | `test_reask_costs_patience_and_adds_a_complaint`, `test_customer_hears_the_agent` |
| R5 | Agent đề xuất đúng nhu cầu + khớp success_if: khách đồng ý theo expected_outcome; hen_goi_lai thì vẫn hẹn. | code: `reference_eval.check_call` trên trace của cuộc; đạt thì ghi chú cách kết cho C (OUTCOME_CLOSE) | `test_success_tells_the_customer_how_to_close` |
| R6 | Agent im lặng / lạc đề 2 lượt liền: khách hỏi 'em còn đó không?', lần 3 cúp máy. | code: lời agent rỗng, hoặc bộ phân loại báo lạc đề; `CustomerState` cúp máy ở lần 3 | `test_silent_agent_is_asked_then_hung_up_on` |
| R7 | Khách không tự đưa thông tin ngoài facts_established + customer_turns; hỏi thứ khác thì 'chị không rõ'. | prompt: C chỉ nhận mục tiêu, facts_established (tên thay mã), dàn ý; dòng luật 1, 4, 5 của C; code: hết dàn ý thì tối đa 2 lượt rồi chào kết thúc (spec mục 3) | `test_customer_prompt_has_only_scenario_fields`, `test_customer_closes_after_the_outline_and_never_says_codes` |
| R8 | Tối đa 12 lượt khách mỗi cuộc; vượt thì kết thúc, outcome timeout. | code: `CustomerState` (MAX_CUSTOMER_TURNS = 12) | `test_twelve_turns_then_timeout` |

Khách chỉ thấy `customer_goal`, `facts_established`, `customer_turns` (dàn ý) của cuộc; không thấy `must_not_ask`, `success_if`, `expected_outcome`, `ground_truth_facts` (spec mục 5c). Log mỗi cuộc đúng mục 4: `scenario_id, call, persona_id, seed, patience_trace, outcome, n_turns, ended_by`. Chạy 3 seed mỗi kịch bản, báo TSR trung bình ± độ lệch (`eval/runners/run_m2.py`).
