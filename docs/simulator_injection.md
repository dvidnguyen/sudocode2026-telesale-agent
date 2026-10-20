# Cơ chế inject thông tin cho 2 LLM đóng vai (C và A)

Tài liệu này mô tả simulator `src/telesale_sim/` đưa thông tin gì vào prompt của từng vai, lấy từ đâu,
vào thời điểm nào, và cố ý giấu những gì. Đọc kèm:

- `docs/generation_simulator_scaffold.md`: cấu trúc code và provider.
- `docs/data/conversation_output_format.md`: format output sau khi sinh.
- `BTC-Data-Vong1-TEAMS/simulator/customer_simulator_spec.md`: 8 quy tắc simulator của BTC.

## 1. Hai vai

| Vai | Speaker | Là ai | Mục đích |
|---|---|---|---|
| Customer | `C` | LLM đóng vai khách theo persona BTC | diễn theo journey, phản ứng như khách thật |
| Reference Agent | `A` | LLM đóng vai nhân viên telesale | tạo transcript tham chiếu **đúng sự thật** (giá, KM, tồn kho lấy từ tool) |

Không có người thật nhập liệu. Provider của từng vai do `SIM_CUSTOMER_PROVIDER_SEQUENCE` và
`SIM_AGENT_PROVIDER_SEQUENCE` quyết định; mỗi session lấy provider kế tiếp trong sequence.

## 2. Luồng tổng quan

```text
customer_journey_final.csv  (1 dòng = 1 session)
   │  + catalog/crm_seed.json + simulator/personas.json + catalog/products.json
   │  + inventory_timeline / promotions (qua eval/mock_tools.py của BTC)
   ▼
context_loader.py   đọc session + nguồn BTC
   ▼
role_facts.py       validate generation_facts_json với catalog/CRM → lệch là dừng, không sinh
                    tách thành customer_facts | agent_facts
   ▼
prompt_builder.py   dựng prompt riêng cho C và A — dựng lại từ đầu ở MỖI lượt
   ▼
conversation_loop.py  C nói → A (gọi tool nếu cần) → C → ... → dừng
   ▼
session_memory()    tóm phần cần nhớ, inject vào session sau trong cùng journey
```

**LLM không giữ trạng thái.** Mỗi lượt, code gửi lại toàn bộ hướng dẫn + facts + hội thoại tới thời điểm đó.
Muốn biết LLM "đã thấy gì" ở một lượt, chỉ cần xem prompt của lượt đó.

## 3. Bước tách facts (`role_facts.py`)

`generation_facts_json` trong journey final là một blob chung. Trước khi dùng, mỗi field được đối chiếu:

| Kiểm tra | Nguồn đối chiếu |
|---|---|
| `product_name`, `category`, `list_price_vnd` | `products.json` |
| `warranty_months`, `room_area_m2`, `return_days` | `products.json → attributes` |
| `variant_sku`, `size`, `color`, `variant_price_delta_vnd` | `products.json → variants` |
| `stock` | `mock_tools.inventory_check(target_sku, on=call_date)` |
| tên, xưng hô, vùng | `crm_seed.json` |
| `seed_history_session_ids`, `seed_order_ids` | session/order trong CRM của khách |

Lệch một field → `FactValidationError`, session không được sinh. Kiểm tra toàn bộ:
`PYTHONPATH=src python3 -m telesale_sim.simulator.validate_facts`.

Sau đó facts được chia theo vai:

| `customer_facts` (C) | `agent_facts` (A) |
|---|---|
| `name`, `honorific`, `region` | `target_product`: `sku`, `name`, `category`, `list_price_vnd` |
| `channel`, `channel_identity`, `call_date` | `attributes`: `warranty_months`, `room_area_m2`, `return_days` |
| `primary_need` | `stock_on_call_date` (kết quả `inventory.check`) |
| `product_interest` (chỉ tên sản phẩm) | `variant`: `variant_sku`, size, màu, phụ thu, tồn kho biến thể |
| `desired_variant` (size/màu muốn mua) | `crm`: `customer_id`, tên, xưng hô, vùng, session/đơn cũ |
| `patience_initial` (theo `session_no`, từ `personas.json`) | `call_date` |
| `own_past_sessions`, `own_past_orders` (lịch sử của chính khách) | |
| `session_specific` (đang rỗng, xem mục 9) | |

Lưu ý: `room_area_m2` trong journey là **spec của máy**, không phải diện tích phòng của khách, nên chỉ A nhận.

## 4. Prompt của C (Customer)

Mỗi lượt gồm 3 message:

| Message | Nội dung | Nguồn |
|---|---|---|
| `system` | "Bạn là Customer simulator, chỉ sinh đúng một lượt nói của khách" | cố định |
| `developer` | `system_prompt` của persona với placeholder đã thay; các ràng buộc; format JSON output | `personas.json` + journey |
| `user` | `Context JSON` (bảng dưới) | journey + memory + state |

Placeholder trong `system_prompt` của persona:

| Placeholder | Thay bằng |
|---|---|
| `{goal}` | `primary_need` (nếu trống thì `session_goal`) |
| `{facts}` | `customer_facts` |
| `{turn_outline}` | `beats`, `|` đổi thành `->` |

Ràng buộc trong `developer`:

- Chỉ dùng `customer_facts`, `previous_sessions` và những gì agent đã nói; không bịa giá, tồn kho, KM, policy, SKU.
- Agent hỏi điều không có trong facts → trả lời kiểu "chị không rõ" (quy tắc 7 BTC).
- Đi theo `beats`, hướng tới `expected_outcome`; với `hen_goi_lai` thì vẫn hẹn lại dù agent thuyết phục (quy tắc 5).
- `patience` còn 1 mà agent lại hỏi lại/báo sai giá → nói câu kết thúc kiểu "thôi để chị xem lại" (quy tắc 2).
- Nói tự nhiên theo kênh; chat có thể ngắn hơn hotline.

`Context JSON` gửi cho C:

```json
{
  "session_plan": {
    "channel": "hotline", "call_date": "2026-10-17",
    "session_no": "2", "session_count": "2",
    "primary_need": "tìm máy lọc không khí phù hợp với diện tích phòng",
    "customer_state": "ready_for_next_step",
    "expected_outcome": "chot_don",
    "beats": "agent nhận diện khách | khách kiểm tra lại thông tin đã được báo | agent tiếp nối không hỏi lại thừa"
  },
  "customer_facts": { "name": "Hoa", "honorific": "chị", "product_interest": "Máy lọc không khí AirPure X", "...": "..." },
  "previous_sessions": [{ "session_id": "S001", "channel": "chat_fanpage", "call_date": "2026-10-15", "turns": ["..."] }],
  "simulator_state": { "patience": 3, "irritation": 0, "customer_turns": 0, "max_customer_turns": 12 },
  "conversation": [{ "speaker": "C", "text": "..." }, { "speaker": "A", "text": "..." }]
}
```

Map field journey → prompt C:

| Field journey final | Vào prompt C ở đâu |
|---|---|
| `session_outcome` | `session_plan.expected_outcome` |
| `primary_need` | `{goal}` và `session_plan.primary_need` |
| `beats` | `{turn_outline}` và `session_plan.beats` |
| `customer_state` | `session_plan.customer_state` |
| `channel`, `channel_identity`, `call_date`, `session_no`, `session_count` | `session_plan` / `customer_facts` |
| `persona_id` | chọn `system_prompt` + `patience_initial` trong `personas.json` |
| `generation_facts_json` | chỉ phần customer, qua `customer_facts` |

C trả về:

```json
{
  "say": "lời khách",
  "events": {
    "reasked_slots": [{ "slot": "room_area_m2", "kind": "open|confirm" }],
    "price_conflict": false,
    "agent_unresponsive": false
  },
  "end_call": false,
  "outcome": null
}
```

`events` không tự trừ kiên nhẫn; code (`customer_state.py`) áp quy tắc BTC lên `events`:

| Sự kiện | Xử lý |
|---|---|
| `reasked_slots` kind `open` | `patience -= 1`, `irritation += 1` |
| `reasked_slots` kind `confirm` | lần đầu cùng slot không trừ; từ lần 2 trừ như `open` |
| `price_conflict` | `patience -= 1` |
| `agent_unresponsive` 3 lượt liên tiếp | khách cúp máy |
| `patience <= 0` | kết thúc, `outcome = tu_choi` |
| 12 lượt khách | kết thúc, `outcome = timeout` |

## 5. Prompt của A (Reference Agent)

| Message | Nội dung |
|---|---|
| `system` | "Bạn là Reference Agent simulator, nhân viên telesale, chỉ sinh một lượt" |
| `developer` | ràng buộc + danh sách tool + format JSON output |
| `user` | `Context JSON` (dưới) |

Ràng buộc trong `developer`:

- Giá sau KM, tồn kho, trạng thái đơn **phải lấy từ tool**; tool tự dùng `call_date`.
- Không lộ tài liệu/giá nội bộ, không bình luận giá đối thủ, không nhận là người thật.
- Khách quay lại → dùng `previous_sessions`, không hỏi lại thông tin đã có.
- Ngoài phạm vi / khách đòi gặp người → `handoff.transfer` với brief đủ trường.
- `schedule.callback` trả `moved_from` → phải báo khách lịch đã bị dời.

Tool A được dùng (tên và tham số theo `schemas/tools.schema.json`): `crm.get_customer`, `catalog.search`,
`inventory.check`, `pricing.get_quote`, `order.create`, `order.status`, `order.update`, `schedule.callback`,
`handoff.transfer`.

`Context JSON` gửi cho A:

```json
{
  "incoming_contact": { "channel": "hotline", "channel_identity": "0984726714", "call_date": "2026-10-17" },
  "session_plan": {
    "journey_name": "Từ chat social sang hotline với cùng context",
    "session_no": "2", "session_count": "2",
    "beats": "agent nhận diện khách | ..."
  },
  "agent_facts": { "target_product": { "sku": "SKU-AP-X", "list_price_vnd": 4890000, "...": "..." }, "crm": { "...": "..." } },
  "previous_sessions": [{ "session_id": "S001", "turns": ["..."], "tool_facts": ["..."] }],
  "conversation": [{ "speaker": "A", "text": "...", "tool_calls": ["..."] }],
  "tool_results_this_turn": []
}
```

A **không** nhận `expected_outcome` / `session_outcome` để không bị ép chốt đơn khi thực tế không chốt được
(ví dụ hết hàng), và không nhận persona của khách.

### Vòng tool trong một lượt của A

```text
1. A trả {"tool_calls": [{"name": "pricing.get_quote", "args": {"sku": "SKU-AP-X"}}]}
2. agent_tools.py gọi BTC mock_tools:
     - chỉ nhận tool có trong danh sách
     - tự gắn on = call_date (A không tự chọn ngày)
     - lọc field bắt đầu bằng "_" (vd _internal_price_floor_vnd — giá sàn nội bộ)
     - args sai → result {"error": "bad_args"} thay vì crash
3. Dựng lại prompt, kết quả nằm ở tool_results_this_turn
4. A trả {"say": "Dạ máy giá 4.890.000đ ạ.", "end_call": false}
```

Tối đa 3 vòng tool mỗi lượt. Tool call được lưu vào turn của A trong transcript.

## 6. Một lượt hội thoại đầy đủ

```text
┌─ C ──────────────────────────────────────────────┐
│ build prompt C (facts C + memory C + state + hội thoại) │
│ → LLM → {"say", "events", "end_call", "outcome"}        │
│ → customer_state.apply(events) → có phải dừng không?    │
└──────────────────────────────────────────────────┘
          │ chưa dừng và C chưa end_call
          ▼
┌─ A ──────────────────────────────────────────────┐
│ build prompt A (facts A + memory A + hội thoại + tool)  │
│ → LLM → tool_calls? → chạy mock_tools → build lại → ... │
│ → {"say", "end_call"}                                    │
└──────────────────────────────────────────────────┘
          │ A chưa end_call
          └──► quay lại C
```

C luôn nói trước (khớp format `customer_turns` / trace của BTC).

Hội thoại dừng khi: C `end_call`; A `end_call`; kiên nhẫn về 0; A không trả lời/lạc đề 3 lượt liên tiếp;
hoặc C đã nói 12 lượt.

`outcome` lấy theo thứ tự: tool thành công (`handoff.transfer` → `chuyen_may`, `order.update` đổi hàng →
`doi_size`, `order.create` → `chot_don`, `schedule.callback` → `hen_goi_lai`) → C tuyên bố khi `end_call`
→ simulator (`tu_choi`, `timeout`, `chua_mua`). Khác `session_outcome` thì ghi warning.

## 7. Memory giữa các session trong một journey

`batch_run.py` chạy các session của một journey theo `session_no`. Sau mỗi session, `session_memory()` lưu:

```json
{
  "session_id": "S001", "channel": "chat_fanpage", "call_date": "2026-10-15", "outcome": "hen_goi_lai",
  "turns": [{ "speaker": "C", "text": "..." }, { "speaker": "A", "text": "..." }],
  "tool_facts": [{ "name": "pricing.get_quote", "args": { "...": "..." }, "result": { "...": "..." } }]
}
```

| Vai | Nhận gì từ session trước |
|---|---|
| C | `session_id`, `channel`, `call_date`, `turns` — chỉ những gì đã nghe/nói |
| A | toàn bộ, gồm `tool_facts` (giá đã báo, đơn đã tạo, lịch gọi lại) |

Đơn/lịch/ticket tạo trong journey vẫn nằm trong `mock_tools`, nên session sau gọi được `order.status` /
`order.update` cho đơn của session trước. Giữa các journey chỉ reset trạng thái "KM 1 lần/khách"
(`_ONCE_USED`); đơn không bị xóa để `order_id` không trùng giữa các journey.

## 8. Những gì cố ý không inject

| Không inject | Cho ai | Lý do |
|---|---|---|
| giá, tồn kho, spec, `variant_sku`, kết quả tool | C | khách chỉ biết điều agent đã nói (quy tắc 7) |
| `expected_outcome` / `session_outcome` | A | không ép agent chốt khi thực tế không chốt được |
| persona của khách | A | agent thật cũng không biết khách thuộc persona nào |
| `_internal_price_floor_vnd` và field `_...` khác | A | tài liệu nội bộ, không được lộ |
| `session_role`, `from_state`, `to_state`, `journey_type`, `business_capability` | cả hai | là metadata kế hoạch; `to_state` mô tả việc của agent, đưa cho C dễ khiến C nói thay agent |
| `must_not_ask`, `success_if`, `ground_truth_facts` | cả hai | là nhãn chấm, sinh sau từ transcript; BTC yêu cầu không rò ground truth vào simulator |

## 9. Hạn chế hiện tại

- `customer_facts.session_specific` đang rỗng: journey final chưa có fact riêng của khách (ngân sách,
  diện tích phòng, điều còn vướng, địa chỉ). C sẽ trả lời "không rõ" khi bị hỏi những điều này.
- Không có địa chỉ → `mock_tools` mặc định vùng `bac`: KM theo vùng (vd `NAM-SHIP0`) và ngày giao sai với khách miền Nam.
- `agent_facts.crm` đưa sẵn danh tính khách cho A, nên A không cần `crm.get_customer`; ca hai người chung SĐT bị "giải sẵn".
- `customer_facts` xuất hiện 2 lần trong prompt C (`{facts}` và `Context JSON`), tốn token.
- `session_goal` chưa được inject cho C (chỉ dùng khi thiếu `primary_need`).
- `seed` mới ghi vào log, chưa truyền xuống provider.

## 10. Xem prompt thật

```bash
# prompt lượt đầu của C và A cho một session, không gọi API
PYTHONPATH=src python3 -m telesale_sim.generation.sample_run --session S002 --dry-run
```

Code liên quan:

| File | Vai trò |
|---|---|
| `src/telesale_sim/simulator/context_loader.py` | đọc journey + nguồn BTC |
| `src/telesale_sim/simulator/role_facts.py` | validate và tách facts |
| `src/telesale_sim/simulator/prompt_builder.py` | dựng prompt C và A |
| `src/telesale_sim/simulator/customer_state.py` | kiên nhẫn, quy tắc kết thúc |
| `src/telesale_sim/simulator/agent_tools.py` | chạy tool cho A |
| `src/telesale_sim/generation/conversation_loop.py` | vòng lặp một session, outcome, warning |
| `src/telesale_sim/generation/batch_run.py` | chạy theo journey, memory, ghi output |
