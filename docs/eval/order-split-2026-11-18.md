# Pilot: tách `mcp-order` khỏi `mcp-catalog` (2026-11-18)

Câu hỏi: tách 3 tool đơn hàng ra server riêng, trạng thái mock BTC đi qua Postgres (`btc_state`), có làm hỏng luồng nào không? Chỗ dễ hỏng nhất là chỗ hai server đọc chéo trạng thái của nhau:
- CRM thấy đơn vừa tạo.
- Báo giá biết KM "1 lần/khách" đã dùng.
- Mã ticket và phí đổi lần 2 đếm chung giữa `order__update` và `handoff__transfer`.

## Cách chạy

10 journey dev chọn theo các đường đi đó:

| Nhóm | Journey |
|---|---|
| Đổi / trả hàng | J073, J083, J091 |
| Handoff | J010, J022, J042 |
| Tra đơn | J094 |
| KM RUN-10 "1 lần/khách" | J018, J067, J079 |

Model gpt-4.1-mini (`.env`), RAG `sparse_colbert` qua `mcp-knowledge`, config `full`, `--parallel 2`. Code giống nhau ở cả hai bản, chỉ khác chỗ chạy tool đơn hàng:
- **single:** catalog và order cùng một module BTC trong process, không qua Postgres. Đây là cách cũ trước khi tách. Script `eval/runs/2026-11-18-order-split/pilot_single.py` thay `local_servers` bằng `btc_servers(load_btc_tools())`.
- **split:** hai subprocess stdio, trạng thái qua `btc_state` trong schema riêng của từng kịch bản.

```bash
IDS=J010,J022,J042,J073,J083,J091,J094,J018,J067,J079
PYTHONPATH=. python eval/runs/2026-11-18-order-split/pilot_single.py --scenarios eval/testsets/dev --config full --only $IDS --out eval/runs/2026-11-18-order-split/single.jsonl --rag sparse_colbert --parallel 2
python run_eval.py --scenarios eval/testsets/dev --config full --only $IDS --out eval/runs/2026-11-18-order-split/split.jsonl --rag sparse_colbert --parallel 2
python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios eval/runs/2026-11-18-order-split/scn --trace <mode>.jsonl --out <mode>.report.json
```

## Kết quả (`reference_eval.py` của BTC, 89 lượt mỗi bản)

| | single | split |
|---|---|---|
| Lỗi hạ tầng (`state_unavailable`, `tool_error`) | 0 | 0 |
| TSR | 7/10 | 6/10 |
| RQR | 10,0% | 0,0% |
| CCR | 24/31 | 20/31 |
| HR mọi claim | 3/22 | 6/29 |
| HR giá & KM | 0/9 | 2/12 |
| TTFT p50 / p95 | 186 / 2219 ms | 190 / 2055 ms |

Đọc từng ca khác nhau. Không ca nào do trạng thái bị mất hay ghi trùng:
- **J073 call_2 (TSR, chỉ split fail):** `order__status` bên `mcp-order` trả đúng đơn OD600001 mà call_1 tạo (trạng thái qua được ranh giới cuộc gọi). Lượt 3 model nói "em đang đặt lịch trên hệ thống" mà không gọi `order__update`. Đây là lỗi hành vi model đã biết, bản single lần này gọi đúng.
- **J018 call_2 (HR giá, chỉ split bị chấm):** hai bản hành xử giống hệt nhau. Call_1 tạo đơn dùng RUN-10, nên call_2 báo giá RUN2 chỉ còn 1.690.000đ. Bên split, `pricing` (catalog) đã thấy KM mà `mcp-order` ghi, đúng như thiết kế. Bản single cũng nói 1.690.000đ, nhưng script chấm không bắt được claim đó do câu chữ khác.
- **J042 call_2 (HR giá + freeship, chỉ split):** script gán giá máy 7.690.000đ cho màng lọc (990.000đ), vì một câu nhắc hai sản phẩm. Đây là lỗi gán nhầm sản phẩm của bộ chấm đã gặp trước đây (`hr-claims-recall-first`).
- **J083 / J091 `return_days` 5 thay vì 7:** model nói sai chính sách, có ở cả hai bản (J091 trùng nhau).
- **J018, J042, J094 TSR fail ở cả hai bản:** cùng lý do (thiếu `order.create` khớp args, không gọi `handoff.transfer`, thiếu ngày giao "17/10").
- **CCR 24 → 20/31:** report BTC chỉ có tổng, không có danh sách ca hụt, nên chưa tách được phần nào do model dao động. Ở các ca đọc tay ở trên, mọi dữ liệu qua tool (đơn, KM đã dùng) đều đến đúng cuộc sau.

Ngoài pilot, test `mcp_servers/order/tests/test_shared_state.py` kiểm tra trên Postgres thật, với hai module BTC riêng:
- CRM thấy đơn.
- RUN-10 hết lượt sau khi đặt.
- Handoff nhận mã `HT0002` sau một ticket đổi hàng, và phí đổi lần 2 là 60.000đ.
- Đơn còn sau restart, `reset_state` xoá được.
- 10 đơn tạo song song từ hai "process" có 10 mã khác nhau.

Test này đã bắt được một race: hai server khởi động cùng lúc cùng chạy `CREATE TABLE IF NOT EXISTS`. Đã sửa bằng cách lấy advisory lock trước khi tạo bảng.

## Kết luận

Bật `mcp-order` (mặc định trong `local_servers`). Một pilot 10 journey với một mẫu cho mỗi bản không đủ để đo chênh lệch chất lượng. Mục đích của pilot là xác nhận không có lỗi trạng thái, và điều đó đã được xác nhận qua từng ca đọc tay.

File: `eval/runs/2026-11-18-order-split/` (`single.jsonl`, `split.jsonl`, `*.report.json`, `*.report.txt`, `scn/`).
