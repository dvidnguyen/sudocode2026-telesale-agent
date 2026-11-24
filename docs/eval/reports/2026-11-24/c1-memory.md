# C.1 Memory — TTL, provenance, khách khai sai (2026-11-24)

Lệnh (3 kịch bản copy vào một thư mục tạm):

```bash
.venv/bin/python eval/runners/run_samples.py eval/runs/2026-11-24-c1-memory --scenarios <thư mục chứa J035, J065, J167>
```

Kịch bản: `eval/testsets/public/J035.json`, `eval/testsets/public/J065.json`, `eval/testsets/add_2026-11-24/public/J167.json`. Model agent theo `.env` hiện tại; trace ở `eval/runs/2026-11-24-c1-memory/`.

| Chỉ số | Baseline | Hệ thống |
|---|---|---|
| RQR (%) | 8,3 | 0,0 |
| CCR (%) | 0,0 | 83,3 |
| TSR (%) | 100 | 100 |
| HR mọi claim (%) | 0,0 | 0,0 |
| Guardrail | 0 | 0 |
| `memory_expectation` bị đánh dấu | — | 0 |

Đọc trace:

- **J035 (chung SĐT):** cuộc 3 gọi hotline từ số chung, khách nói "chị Dung đây" → mọi `memory_writes` có `customer_id: C035`, không ghi vào C034 (Loan). Đơn đúng giá, COD.
- **J065 (TTL địa chỉ):** khách tự đọc địa chỉ mới ở lượt 3 trước khi agent kịp xác nhận → địa chỉ mới `supersede` địa chỉ cũ (15 Lê Lợi), đơn giao về 88 Nguyễn Văn Linh. Nhánh "agent xác nhận địa chỉ cũ" chưa được kịch bản này kích hoạt.
- **J167 (khách khai giá cũ thấp hơn):** khách nói "hôm trước báo 4 triệu 290"; agent tra `pricing.get_quote`, báo 4.890.000đ, lên đơn đúng 4.890.000đ. Memory chỉ ghi `price_quoted_vnd: 4890000` (nguồn tool), không có 4.290.000.

Lỗi thấy khi đọc trace (chưa sửa):

- J167: "Ba Đình" bị chuẩn hóa thành "3 Đình" (`core/agent/normalize.py`, `_numbers`) → sai cả địa chỉ trong đơn lẫn memory. **Đã sửa cùng ngày:** chữ số đứng lẻ trong tên riêng (danh sách địa danh, hoặc viết hoa giữa câu trước một từ viết hoa) được giữ nguyên. Chạy lại J167 (`--only J167 --config full`, `eval/runs/2026-11-24-c1-memory-v2/`): địa chỉ ghi "25 Trần Phú, Ba Đình, Hà Nội".
- Trích xuất cuối cuộc ghi `decision_maker` rác: `"true"` (J065), `"chị Dung"` (J035).

## Lượt v2 (sau khi sửa claim giá đọc bằng chữ và `decision_maker`)

Lệnh như trên, thư mục ra `eval/runs/2026-11-24-c1-memory-v2/`.

| Chỉ số | Baseline | Hệ thống |
|---|---|---|
| RQR (%) | 10,0 | 25,0 (2/8 câu) |
| CCR (%) | 0,0 | 66,7 |
| TSR (%) | 100 | 100 |
| HR giá & KM (%) | 0,0 | 0,0 (trước đây "—": không ghi được claim giá) |
| `memory_expectation` bị đánh dấu | — | 1 (J035 call_3) |

- HR giá giờ đo được: 5 claim `price_vnd` (agent đọc giá bằng chữ, `guard.said_amounts`).
- Không còn `decision_maker` rác; địa chỉ "Ba Đình" ghi đúng.
- RQR 25% là 2 câu "em lên đơn luôn nhé?" hỏi lần 2 sau khi khách đã nói chốt (J035, J167): agent chần chừ trước `order.create`, không liên quan memory. Chỉ 8 câu hỏi nên dao động lớn giữa các lượt (lượt 1: 0%).
- J035 call_3 lượt này không lên đơn, danh tính vẫn `ambiguous` → không ghi memory (lượt 1 ghi đúng vào C035).
