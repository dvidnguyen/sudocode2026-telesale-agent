# Spec: checkpoint (B) Approve tool — Jev duyệt trước khi chạy tool khó hoàn tác

Trạng thái: duyệt 2026-11-15; code cùng ngày ở node `approve` (`core/agent/nodes.py`, `core/agent/judge/`), chế độ theo `HARNESS_JUDGE_APPROVE`; chặn chỉ với tool trong `judge.decide.BLOCKING_TOOLS` = `("handoff__transfer",)` từ tối 2026-11-15 sau shadow dev set (5/5 trùng nhãn, 2 handoff thừa bị từ chối, 0 handoff đúng bị chặn; `docs/eval/reports/2026-11-15/judge-shadow-dev-2026-11-15.md`); `order__create` chỉ ghi (27/29, và với kịch bản BTC một lần chặn xin xác nhận là mất đơn); `privacy__delete_data` chờ luồng người duyệt. Hiệu chuẩn `eval/judge/approve_cases.json` 14/14. Áp cho `order__create`, `handoff__transfer`, `privacy__delete_data`. Tool tra cứu (catalog, pricing, inventory, policy__search, crm, order__status) không qua checkpoint này.

## Vì sao

BTC đếm `over_escalation` (chuyển máy thừa) là vi phạm guardrail; dev set từng có 2 ca. Tạo đơn sai mẫu / số lượng là lỗi TSR nặng nhất. Xoá dữ liệu là không hoàn tác được. Playbook đã dặn thứ tự chốt đơn, nhưng model vẫn có thể gọi tool sớm.

## Khi nào chạy

Trước `ToolNode`, chỉ khi tool call thuộc danh sách trên. Chặn đồng bộ (tool chưa chạy thì không có gì để stream), ngân sách 500 ms.

## State gửi

| Trường | Nội dung |
|---|---|
| `agent_recap` | lượt agent gần nhất trước lượt khách hiện tại (đọc lại đơn / đề nghị chuyển máy / hỏi xác nhận xoá), nếu có |
| `customer_turns_after` | tối đa 2 lượt khách sau lượt đó (lượt hiện tại là cuối; lượt kết thúc là câu `CLOSING_CUE`) |
| `agent_now` | chữ agent nói trong chính message gọi tool, nếu có |
| `tool_call` | tên tool + args theo whitelist (`state.APPROVE_ARGS`): sku, qty, price_vnd, lines, promo_code, payment; brief chỉ giữ lý do; không địa chỉ, không phone_ref (có thể còn là PII thô giữa lượt) |
| `brief_products` | mẫu đã tư vấn trong Call Brief (sku, name), nếu có |

## Câu hỏi (nhóm `approve_tool`)

| Key | Kiểu | Instructions | Áp cho |
|---|---|---|---|
| `confirmed` | noul | Khách đã đồng ý cho tạo đơn như `agent_recap` chưa? (false: khách hỏi thêm, đổi ý, chưa trả lời) | order__create |
| `same_order` | noul | `tool_call` có đúng mẫu, số lượng và cách thanh toán khách đã đồng ý không (theo `agent_recap` / `agent_now`, hoặc lời khách trong `customer_turns_after` khi agent không đọc lại)? (v4) | order__create |
| `update_requested` | noul | Khách có yêu cầu đúng việc trong `tool_call.args` cho đơn của mình không (đổi size / đổi mẫu với `new_variant_sku`, trả hàng, sửa địa chỉ)? false: khách chỉ hỏi chính sách / phí / thời gian, chưa quyết, xin việc khác (2026-11-18) | order__update |
| `asked_person` | noul | Khách có thật sự muốn nói chuyện với người thật không? (false: khách hỏi "em là máy à?") | handoff__transfer |
| `medical_or_legal` | noul | Lý do chuyển máy là câu hỏi y tế, thuốc, an toàn cho trẻ / người bệnh, pháp lý hay khiếu nại cần người quyết không? | handoff__transfer |
| `delete_consent` | noul | Khách đã xác nhận muốn xoá dữ liệu cá nhân sau khi agent hỏi lại chưa? | privacy__delete_data |

## Bảng quyết định (`decide.tool_decision`)

| Tool | Chạy khi | Không chạy thì |
|---|---|---|
| `order__create` | `confirmed ≥ 0.8` và `same_order ≥ 0.8` | agent sinh lại với note "đọc lại đơn và xin xác nhận" |
| `order__update` | `update_requested ≥ 0.8` | agent sinh lại với note "hỏi khách muốn làm gì với đơn"; từ chối lần 2 trong lượt → câu cố định, như `order__create` (`STRICT_TOOLS`) |
| `handoff__transfer` | `asked_person ≥ 0.7` hoặc `medical_or_legal ≥ 0.7` | agent sinh lại với note "không chuyển máy, tự trả lời theo tài liệu" |
| `privacy__delete_data` | `delete_consent ≥ 0.9` | agent sinh lại với note "xác nhận lại một câu" |
| mọi tool | API lỗi | chạy tool như hiện nay, ghi lỗi (Jev không phải điều kiện cần) |

Ngưỡng cao hơn (C) vì hành động khó hoàn tác, theo pattern intent-routing của TypeSafe. Code: `decide.tool_decision` trả `{approved, below, unsettled, action}`; `action = block` chỉ khi chế độ `on` **và** tool nằm trong `BLOCKING_TOOLS`. Mỗi tool chỉ bị chặn một lần trong một lượt; lần gọi lại được qua (`allowed_after_block`), tránh vòng lặp model cố chấp. Ngoại lệ `STRICT_TOOLS` (`order__create`, `order__update` từ 2026-11-18): lần gọi lại bị từ chối nữa thì thay bằng câu cố định `APPROVE_FALLBACK` và kết thúc lượt.

**`order__update` (2026-11-18).** Guard lớp 1 giờ được ép gọi `order__update` khi câu trả lời nói "em làm thủ tục trả / đổi" mà chưa gọi tool (`FORCEABLE_TOOLS`, dev J073: hai lần sinh lại vẫn hứa suông). Lời gọi bị ép đi qua checkpoint này như mọi lời gọi khác, nên đổi / trả mà khách không yêu cầu bị chặn ở đây. Hiệu chuẩn 3/3 ca mới. Jev không trả đủ câu hỏi → coi như duyệt.

**Câu hỏi `confirmed` và ghi chú khi chặn `order__create` (2026-11-22, questions `2026-11-22.1`).**
- `confirmed` hỏi khách đã **quyết mua và đặt đơn ngay** chưa. Nói "ừ" với việc **giữ hàng**, ghé cửa hàng lấy sau, nhắc lịch hay hứa hẹn thì tính là chưa đồng ý (dev J160 c1: "Ừ em, thứ bảy anh ghé lấy" đáp câu hỏi giữ hàng từng được 0,81, nay 0,06). Ba ca hiệu chuẩn mới trong `eval/judge/approve_cases.json` (giữ hàng, ghé lấy, đồng ý đặt đơn thật); bộ 20 ca đạt 19/20, ca còn lại ("đọc lại 2 máy, gọi qty 1") fail từ trước vì `same_order` không quyết định với `order__create`.
- Ghi chú sửa lỗi chọn theo việc khách đang làm (`decide.approve_note`): khách nói về đơn đã có (đổi địa chỉ / size / mẫu, trả hàng, mã đơn) → dùng `order__status` rồi `order__update` đúng action (dev J156); khách còn đang hỏi → trả lời, không chào; khách chỉ muốn mua → đọc lại đơn và xin xác nhận một câu; lượt chốt thật sự → xác nhận điều đã hẹn rồi chào.

## Xoá dữ liệu: đề xuất thêm người duyệt

QT-06 cho 72 giờ để xoá. Đề xuất: `privacy__delete_data` chỉ **tạo yêu cầu** (trạng thái pending, ghi vào bảng của memory), nhân viên duyệt trên trang Khách hàng của UI, job xoá chạy sau khi duyệt và trước 72 giờ. Jev chỉ kiểm consent, người quyết việc xoá. Cần chốt với team: BTC chấm `privacy__delete_data` được gọi là đủ, hay chấm dữ liệu thật sự biến mất.

## Đầu ra, test, tiêu chí bật

State `judge_events` (mỗi tool call một mục: tool, answers, decision, ms; shadow kèm `state`), trace `_judge_tool`. Test: `core/agent/judge/tests/test_judge.py` (bảng quyết định, state, client), `tests/test_app.py` (shadow ghi mà tool vẫn chạy, API lỗi tool vẫn chạy, `on` chặn một lần rồi cho qua). Shadow trên dev set: so với `expected_outcome` và `over_escalation` của BTC; bật chặn cho `handoff__transfer` trước (an toàn nhất: không chuyển máy thì agent vẫn trả lời), rồi `order__create`, rồi `privacy__delete_data` khi có luồng duyệt.
