# Spec: checkpoint (A) Route — Jev chọn intent và cue chuyển máy

Trạng thái: duyệt 2026-11-15, làm **sau cùng** (sau C và B). Regex hiện tại (`core/agent/router.py`, `handoff_cues` trong `config/playbook.md`) đã 0 vi phạm guardrail trên dev set; chỉ thay khi shadow cho thấy Jev tốt hơn trên các ca regex yếu (ví dụ "hẹn" bị bỏ dấu thành "hen").

## State gửi

| Trường | Nội dung |
|---|---|
| `recent_turns` | 3 lượt gần nhất có vai (khách / agent), đã che PII |
| `customer_turn` | câu khách hiện tại |
| `brief` | mẫu đang tư vấn, rào cản mở (rút gọn từ Call Brief) |

## Câu hỏi (nhóm `route`)

| Key | Kiểu | Instructions | Criteria |
|---|---|---|---|
| `intent` | choice | Khách đang muốn gì trong lượt này? | `policy` chính sách đổi trả / giao / bảo hành / KM · `product` hỏi mẫu, giá, thông số · `order` chốt đơn · `after_sales` đổi sửa đơn, vận đơn · `health` y tế, thuốc, an toàn · `complaint` khiếu nại · `off_topic` ngoài phạm vi · `closing` chào kết thúc |
| `wants_human` | noul | Khách có yêu cầu được nói chuyện với người thật không? | false: hỏi "em là máy à?" |
| `medical` | noul | Câu hỏi có cần kiến thức y tế, thuốc, an toàn cho trẻ hay người bệnh không? | |
| `frustrated` | score 0–2 | Mức bực của khách | 0 bình thường · 1 phàn nàn nhẹ · 2 giận, đòi gặp quản lý |

## Bảng quyết định (`decide.route_decision`)

- `wants_human ≥ 0.7` hoặc `medical ≥ 0.7` → route `chuyen_may` (bộ tool có `handoff__transfer`).
- `intent` top có xác suất ≥ 0.6 → route theo bảng intent → bộ tool; dưới 0.6 → giữ route regex hiện tại.
- `frustrated = 2` → gợi ý lượt "xin lỗi ngắn, đi thẳng vào việc" (PB-10) và cờ cho QA.
- API lỗi → route regex như hiện nay.

Trong shadow, regex và Jev chạy song song, trace ghi cả hai; so trên dev set theo `expected_outcome` và `over_escalation`.

## Đầu ra, test, tiêu chí bật

State `judge.route`, trace `_judge.route`. Test bảng với xác suất giả. Bật khi: trên dev set, Jev không thêm `over_escalation` nào và bắt được các ca handoff mà regex trượt; độ trễ p95 ≤ 300 ms vì nằm trước model (chạm TTFT).
