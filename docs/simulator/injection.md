# Inject thông tin và mô phỏng: mỗi phía nhận gì

Simulator có hai LLM đóng vai. Mỗi lượt, code dựng lại toàn bộ prompt từ đầu (LLM không giữ trạng thái), nên muốn
biết một phía "đã thấy gì" chỉ cần xem prompt của lượt đó: `.venv/bin/sim-sample --session S002 --dry-run`.
Cách chạy và output: `docs/simulator/run_120_conversations.md`.

| Vai | Speaker | Đóng vai | Nguyên tắc |
|---|---|---|---|
| Customer | `C` | khách hàng thật theo persona BTC | chỉ biết chuyện của mình, **không biết trước kết cục** |
| Reference Agent | `A` | nhân viên telesale đang serve hệ thống | chỉ biết những gì agent thật có khi nhận cuộc gọi; giá, tồn kho, thông số **tự tra tool**; làm theo KB |

## 1. C (khách) nhận gì

Prompt gồm `system` (nhập vai người thật, chỉ nói một lượt), `developer` (hồ sơ nhập vai + persona BTC + ràng buộc +
format JSON) và `user` (Context JSON). Hồ sơ viết thành câu, không dán JSON.

| Mục | Nội dung | Nguồn |
|---|---|---|
| Bạn là ai | tên, xưng hô, vùng, kênh, ngày, số/tài khoản; đơn cũ và lần liên hệ cũ (bỏ nhãn outcome cũ) | CRM + journey |
| Bạn cần gì | `primary_need`, tên sản phẩm đang để ý (không có giá), size/màu nếu có | journey + `generation_facts_json` |
| Tính cách | tính cách theo persona | `data/persona_profiles.json` → `personas.<id>.tinh_cach` |
| Cách nói | luật chung (vai người mua: không "ạ/dạ/vâng" với nhân viên, không tự giới thiệu tên, không dùng từ của người bán; 1 ý/lượt, không nhắc lại lời A, không tóm tắt), theo kênh (hotline / chat teencode), giọng vùng, giọng persona | `persona_profiles.json` → `common`, `regions.<region>`, `personas.<id>.cach_noi` |
| Câu mẫu | câu học giọng, ghi nguồn public_sample hay team soạn; `{xung}` thay bằng honorific CRM | `persona_profiles.json` |
| Vai BTC | `system_prompt` của persona, giữ nguyên văn: `{goal}` = `customer_goal`, `{facts}` = một câu tên + sản phẩm, `{turn_outline}` = chỉ beat của khách viết lại ngôi thứ nhất (`CUSTOMER_BEATS`) | `simulator/personas.json` + journey |
| Ràng buộc | không bịa giá/tồn kho/KM/policy/SKU; không có thông tin thì "không rõ" (quy tắc 7 BTC); không biết trước kết cục; nói "để sau" thì chờ A đáp | code |

Context JSON của C:

```json
{
  "session": { "channel": "hotline", "call_date": "2026-10-17", "lan_lien_he": "2" },
  "previous_sessions": [{ "session_id": "S001", "channel": "chat_fanpage", "call_date": "2026-10-15", "turns": ["..."] }],
  "tam_trang": "Bình thường.",
  "conversation": [{ "speaker": "C", "text": "..." }, { "speaker": "A", "text": "..." }]
}
```

`tam_trang` là patience viết bằng lời ("bình thường" / "hơi bực vì bị hỏi lại" / "sắp hết kiên nhẫn"); con số chỉ code dùng.

C trả về:

```json
{
  "say": "lời khách",
  "events": { "reasked_slots": [{ "slot": "...", "kind": "open|confirm" }], "price_conflict": false, "agent_unresponsive": false },
  "end_call": false,
  "decision": null
}
```

- `reasked_slots`: chỉ khi A hỏi lại điều khách **đã nói**; hỏi điều mới (địa chỉ, thanh toán) không tính.
- `decision`: điền ngay khi khách đã quyết: `mua` / `hen_lai` (để sau, sẽ liên hệ lại) / `xem_them` (chỉ tham khảo) / `khong_mua`.

## 2. A (nhân viên) nhận gì

Prompt gồm `system` (nhân viên telesale, chỉ sinh một lượt), `developer` (ràng buộc + giọng nói + danh sách tool +
format JSON), `developer` (KB, cố định cho mọi session để provider cache prefix) và `user` (Context JSON).

| Mục | Nội dung |
|---|---|
| Cuộc gọi đến | kênh, định danh (SĐT / fb_id / zalo_id), ngày gọi |
| Call Brief | `crm.get_customer` tra theo định danh của kênh, như hệ thống thật (BTC `schemas/call_brief.schema.json`). Số dùng chung trả `ambiguous` + danh sách người, A phải tự xác nhận danh tính |
| Memory phiên trước | lời thoại + `tool_facts` (giá đã báo, đơn đã tạo, lịch gọi lại) + outcome phiên trước |
| KB (~10,4K token) | `data/huong-dan-agent.md` trước, rồi 10 tài liệu `policy/` của BTC (xem dưới) |
| Ràng buộc | giá sau KM, tồn kho, trạng thái đơn phải lấy từ tool; không lộ tài liệu nội bộ, không bình luận giá đối thủ, không nhận là người; làm theo KB |
| Giọng nói | hotline ≤ 3 câu ngắn, chat 1–2 câu; không gạch đầu dòng; mỗi lượt hỏi tối đa 1 câu; xưng "em", gọi khách theo honorific CRM, chưa chắc người nói thì "anh/chị" |
| Tool | 9 tool theo `schemas/tools.schema.json`: `crm.get_customer`, `catalog.search`, `inventory.check`, `pricing.get_quote`, `order.create`, `order.status`, `order.update`, `schedule.callback`, `handoff.transfer` |

KB của A:

| Phần | Nội dung |
|---|---|
| `huong-dan-agent.md` (team soạn, ghi nguồn BTC) | HD-00 tình huống → tool; HD-01 nguồn sự thật (giá từ `pricing.get_quote`, thông số từng máy chỉ từ catalog, câu chung trong spec không gán cho máy cụ thể); HD-02 chốt đơn (đủ địa chỉ + thanh toán → đọc lại → khách đồng ý → `order.create`); HD-03 khách xin để sau → `schedule.callback`; HD-04 chỉ chuyển máy khi y tế/an toàn hoặc khách đòi; HD-05 nhận diện khách, Call Brief, số dùng chung; HD-06 nhiều món, tổng kết giỏ; HD-07 sau bán |
| BTC `policy/` | playbook, đổi trả (bản 10/2026), bảo hành, vận chuyển & thanh toán, khuyến mãi, COD/hoàn hàng, lịch nghỉ, FAQ, spec gia dụng, spec thời trang/mẹ bé |
| Không đưa | đổi trả bản 2026-06 (hết hiệu lực), ghi chú nhập hàng NỘI BỘ, nội quy nhân viên, changelog |

KB được đưa nguyên văn, không phải retrieval: A là nhân viên mẫu để sinh transcript đúng; retrieval là việc của agent
thật được chấm. Luật nghiệp vụ nằm trong KB, không viết cứng trong code; muốn đổi quy trình thì sửa `huong-dan-agent.md`.

Context JSON của A:

```json
{
  "incoming_contact": { "channel": "hotline", "channel_identity": "0984726714", "call_date": "2026-10-17" },
  "call_brief": { "found": true, "ambiguous": false, "name": "Hoa", "honorific": "chị", "orders": [], "sessions": [] },
  "previous_sessions": [{ "session_id": "S001", "outcome": "hen_goi_lai", "turns": ["..."], "tool_facts": ["..."] }],
  "conversation": [{ "speaker": "A", "text": "...", "tool_calls": ["..."] }],
  "tool_results_this_turn": []
}
```

A trả một trong hai dạng: `{"tool_calls": [...]}` hoặc `{"say": "...", "end_call": false}`. Vòng tool trong một lượt:
`agent_tools.py` chỉ nhận tool trong danh sách, tự gắn `on = call_date`, lọc field `_…` (vd `_internal_price_floor_vnd`),
args sai trả `{"error": "bad_args"}`; kết quả vào `tool_results_this_turn`; tối đa 3 vòng rồi A phải nói.

## 3. Những gì cố ý không đưa

| Không đưa | Cho ai | Lý do |
|---|---|---|
| giá, tồn kho, thông số, kết quả tool | C | khách chỉ biết điều A đã nói (quy tắc 7 BTC) |
| `session_outcome`, `session_goal`, `customer_state`, `to_state`, `session_count`, con số patience, beat của agent/kết cục | C | không biết trước kết cục; test quét cả 120 prompt để chặn rò rỉ |
| `journey_name`, `beats`, `session_goal`, `session_outcome` | A | agent thật không có kịch bản |
| `target_product` / biến thể (giá, thông số, tồn kho của sản phẩm khách sắp hỏi) | A | agent thật không biết trước; A tự tra tool. Code vẫn giữ để soát |
| hồ sơ CRM lấy theo `customer_id` | A | lộ ai đang gọi; thay bằng Call Brief tra theo định danh kênh |
| persona, `customer_goal`, tâm trạng của khách | A | agent thật không biết |
| `persona_profiles.json`, KB của A | chéo nhau | mỗi phía chỉ thấy tài liệu của mình |
| `must_not_ask`, `success_if`, `ground_truth_facts` | cả hai | là nhãn chấm, sinh sau; BTC yêu cầu không rò ground truth |

## 4. Một lượt và khi nào dừng

```text
C: build prompt → LLM → {say, events, end_call, decision} → customer_state.apply(events) → dừng?
   ▼ chưa dừng
A: build prompt → LLM → tool_calls? → mock_tools → build lại (≤ 3 vòng) → {say, end_call}
   ▼ A chưa end_call → quay lại C
```

C luôn nói trước. Dừng khi:
- C `end_call` hoặc A `end_call`;
- patience về 0 (bị hỏi lại điều đã nói, A báo giá lệch không giải thích) hoặc A không trả lời/lạc đề 3 lượt liên tiếp;
- C đã nói 12 lượt (`timeout`);
- sau khi A gọi tool chốt việc thành công (`order.create`, `handoff.transfer`, `schedule.callback`, `order.update` đổi hàng),
  C được nói thêm 1 lượt (chào);
- sau khi C báo `decision` (trừ `mua`), C được nói thêm tối đa 3 lượt để A kịp hẹn lịch. `mua` thì chờ `order.create`.

## 5. Outcome và warning

Thứ tự tính `outcome`:
1. Tool thành công: `handoff.transfer` → `chuyen_may`, `order.update` đổi hàng → `doi_size`, `order.create` → `chot_don`,
   `schedule.callback` → `hen_goi_lai`.
2. Patience về 0 → `tu_choi`; quá 12 lượt khách → `timeout`.
3. `decision` của C: `khong_mua` → `tu_choi`, `hen_lai` → `hen_goi_lai`.
4. Còn lại → `chua_mua`.

`chot_don` / `chuyen_may` / `doi_size` bắt buộc có tool. `hen_goi_lai` chấp nhận khách xin để sau mà không cần tool, theo
public sample BTC (SAMPLE-01, SAMPLE-04: khách chỉ nói "để … gọi lại", `expected_outcome = hen_goi_lai`, `success_if = null`).

Warning soi chất lượng của A (không đổi nhãn): khách muốn mua mà không có `order.create`; khách xin để sau mà không
`schedule.callback` (PB-03); `order.create` thiếu địa chỉ (PB-09); số tiền không có nguồn. Lệch `session_outcome` cũng ghi warning.

Nhãn BTC (`schemas/scenario_format.md`, `call_brief.schema.json`) chỉ có `hen_goi_lai / chot_don / chuyen_may / tu_choi`
(+ `khac`). `chua_mua`, `doi_size` là nhãn của team; đối chiếu BTC thì `chua_mua` ≈ `khac`. BTC chấm TSR theo
`success_if` (tool + args), không chấm nhãn outcome.

## 6. Patience (BTC `customer_simulator_spec.md` mục 2)

LLM của C chỉ báo `events`; code (`customer_state.py`) áp quy tắc để kết quả lặp lại được giữa các lần chạy:

| Sự kiện | Xử lý |
|---|---|
| `reasked_slots` kind `open` | `patience -= 1`, `irritation += 1` |
| `reasked_slots` kind `confirm` | lần đầu cùng slot không trừ; từ lần 2 trừ như `open` |
| `price_conflict` | `patience -= 1` |
| `agent_unresponsive` 3 lượt liên tiếp | khách cúp máy |

Patience ban đầu theo persona và thứ tự cuộc (`patience_initial.call_1..3` trong `personas.json`).

## 7. Memory giữa các session trong journey

Sau mỗi session, `session_memory()` lưu `session_id, channel, call_date, outcome, turns, tool_facts`.

| Vai | Nhận từ session trước |
|---|---|
| C | `session_id`, `channel`, `call_date`, `turns`: chỉ những gì đã nghe/nói |
| A | toàn bộ, gồm `tool_facts` và outcome |

Đơn, lịch, ticket tạo trong `mock_tools` được giữ (session sau gọi được `order.status` / `order.update`; Call Brief của
session sau thấy đơn mới). Giữa các journey chỉ reset trạng thái "KM 1 lần/khách" (`_ONCE_USED`); đơn không bị xóa để
`order_id` không trùng.

## 8. Hạn chế hiện tại

- Bộ soát chỉ bắt số tiền viết bằng chữ số; chưa soát thông số (vd cấp HEPA) và số viết bằng chữ.
- A chưa phải lúc nào cũng gọi `inventory.check` trước khi chốt như HD-00 (`order.create` của BTC vẫn tự kiểm tồn kho).
- Khi chưa có địa chỉ, `pricing.get_quote` mặc định vùng `bac` nên KM theo vùng có thể sai với khách miền Nam.
- `seed` mới ghi vào log, chưa truyền xuống provider.
