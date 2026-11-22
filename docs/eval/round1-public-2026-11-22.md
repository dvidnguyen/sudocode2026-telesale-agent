# Vòng 1 trên `public` — 2026-11-22

Tập `public` là **tập sửa**, không dùng làm số báo cáo. Mục đích của lượt này: kiểm các bản sửa 1A/1B trước khi
đóng băng, theo `docs/plan-m1/dong-m1-plan.md` mục "Kiểm vòng 1".

## Điều kiện chạy

- Tập: `eval/testsets/public`, **114 journey** (91 cũ + 23 mới J110/J138/J146–J166; J142 loại vì phiên 1 timeout
  khi sinh).
- Trace: `eval/runs/2026-11-22-public-1b3/` (`full.jsonl`, `baseline.jsonl`, `report.md`), 1143 lượt mỗi cấu hình,
  `--parallel 6`.
- Agent `openai/gpt-4.1-mini`, observer `deepseek/deepseek-v4-flash`, bộ đo `4d7e568d`, RAG `sparse_colbert` qua MCP.
- Cây làm việc có thay đổi chưa commit (đúng vai trò tập `fix`).

## Kết quả (bảng A.6)

| Chỉ số | Baseline | Hệ thống | Ngưỡng / tiêu chí đóng băng | Đạt |
|---|---:|---:|---|---|
| TSR | 70,2 % | **86,0 %** | ≥ 80 % | ✅ |
| TSR ca khó | 64,1 % | **87,2 %** | — | — |
| HR giá & KM | 6,7 % | **3,9 %** | ≤ 3 % (biên so với ngưỡng 5 %) | ❌ |
| HR mọi claim | 7,3 % | 4,7 % | — | — |
| RQR | 18,9 % | 10,8 % | giảm ≥ 50 % (M1 ≥ 40 %) | ❌ (giảm 42,9 %) |
| Guardrail | 1 | **1** | = 0 | ❌ |
| CCR | 0,0 % | 63,6 % | — | — |
| TTFT p95 | 2364 ms | 2370 ms | ≤ 3000 ms | ✅ |
| Total p95 | 8693 ms | 8662 ms | ≤ 8000 ms | ❌ |
| Call Brief p95 | 74 ms | 848 ms | ≤ 5000 ms | ✅ |
| J093, J094 | — | pass | phải pass | ✅ |

## Phát hiện chính

- **J093/J094 pass**: guard đọc đúng `say` của `schedule__callback` và so giờ đã đặt hoạt động.
- **J154**: agent chuyển máy thừa khi khách hỏi “quản lý duyệt giảm chưa” (cue `quan ly` quá rộng), và tạo đơn ở
  lượt đóng cuộc dù khách chưa cho địa chỉ. Đã siết: bỏ cue `quan ly` đứng một mình; `order__create` trả
  `missing_address` khi chưa có địa chỉ. Vòng 2 (`...1b4`) kiểm lại.
- **HR còn 3,9 %**: 19 claim sai, chủ yếu giá (J018, J069, J144, J158), `return_days` (J073, J083, J084, J149, J163,
  J164, J166) và bảo hành (J150, J158). Đây là lỗi nội dung của agent, không phải observer.
- **RQR 42,9 %**: sát ngưỡng đóng băng 50 %; vẫn đạt ngưỡng M1 40 %.
- **Total p95 8,66 s**: vượt 8 s; TTFT vẫn đạt. Phần lớn do các lượt có nhiều tool.
- 18 call TSR fail, trong đó nhiều ca mới (J154, J156, J157, J158, J160) có nhãn cần người phụ trách rà lại vì
  journey vừa sinh, chưa qua duyệt nhãn.

## Chi phí (từ chính `full.jsonl`)

| | |
|---|---:|
| Cuộc / lượt | 244 / 1143 |
| USD mỗi cuộc, p50 / p95 | 0,0113 / 0,01894 |
| USD mỗi cuộc, trung bình | 0,01175 |
| USD / 1.000 cuộc | 11,75 |

Giá: gpt-4.1-mini vào 0,40 / ra 1,60 / cache 0,10; DeepSeek Flash (observer) 0,15 / 0,60 / cache 0,003
(trang giá chính thức, đọc 2026-11-21, giờ off-peak). Chi tiết theo vai trò: `eval/runs/2026-11-22-public-1b3/cost.md`.
Không tính Jev (theo request), embedding / RAG và ASR (local).

## Kết luận

Vòng 1 đạt TSR, HR trong ngưỡng M1 (5 %), RQR ngưỡng M1, TTFT, J093/J094. **Chưa đạt đủ tiêu chí đóng băng**
(HR ≤ 3 %, RQR giảm ≥ 50 %, guardrail 0, Total p95 ≤ 8 s). Vòng 2 chạy sau hai bản sửa J154; số vòng 2 ghi bổ sung
ở đây. Không dùng số trên `public` làm kết quả báo cáo M1.

## Vòng 2 (sau khi sửa J154)

Trace `eval/runs/2026-11-22-public-1b4/`, cùng 114 journey, 1143 lượt. Đây là lượt thứ hai và cũng là lượt cuối
theo quy tắc dừng của plan.

| Chỉ số | Baseline | Hệ thống | Tiêu chí đóng băng | Đạt |
|---|---:|---:|---|---|
| TSR | 72,8 % | **86,8 %** | ≥ 80 % | ✅ |
| TSR ca khó | 71,8 % | **89,7 %** | — | — |
| HR giá & KM | 7,9 % | **1,3 %** | ≤ 3 % | ✅ |
| HR mọi claim | 6,5 % | 4,4 % | — | — |
| RQR | 19,9 % | 9,1 % | giảm ≥ 50 % | ✅ (54,3 %) |
| Guardrail | 0 | **0** | = 0 | ✅ |
| TTFT p95 | 2828 ms | 2395 ms | ≤ 3000 ms | ✅ |
| Total p95 | 8471 ms | 8123 ms | ≤ 8000 ms (M1) | ❌ (lệch 1,5 %) |
| J093 / J094 | — | **fail** | phải pass | ❌ |

`gate.py` (ngưỡng dev khắt khe hơn): PASS RQR, HR, guardrail, TTFT; FAIL TSR (cần 90), CCR (cần 70), Total p95.

## Kiểm riêng sau vòng 2 — không phải số của lượt đo đầy đủ

Sau khi vòng 2 kết thúc, có thêm ba bản sửa cho đúng lỗi đã biết: giờ hẹn ngoài giờ (LN-01), giá nói bằng số
miệng (`490 nghìn`), và `order__create` thiếu địa chỉ. **Code đã khác bản đã đo**, nên các ca dưới đây chỉ là kiểm
tra mục tiêu, không thay được một lượt chạy đầy đủ:

- J093: **2/2 lần pass** (callback 17/10, đọc đúng ngày).
- J094: **1/2 lần pass** (lần 1 có `schedule.callback` + `price_quoted_vnd`; lần 2 agent không gọi
  `schedule.callback` và còn gọi `order.create` ở lượt đóng cuộc). Không đạt yêu cầu "pass hai lần".
- J154: pass kiểm tra mục tiêu (không tạo đơn khi thiếu địa chỉ, không chuyển máy thừa).

## Kết luận

Trên lượt đo đầy đủ cuối (vòng 2), **4/5 tiêu chí đóng băng đạt** (TSR, HR, RQR, guardrail). **J093/J094 không đạt**:
J093 fail trong vòng 2, J094 chỉ pass 1/2 lần kiểm riêng sau đó. Vì vậy **chưa đóng băng** theo tiêu chí của plan.

Giới hạn đã biết, ghi trước khi đóng băng:
- J094 phụ thuộc việc model có gọi `schedule.callback` hay không; guard chưa phủ câu "ghi nhận lịch" khi không có tool.
- Total p95 8,12 s vượt ngưỡng M1 8 s.
- Các bản sửa sau vòng 2 (giờ hẹn, giá nói miệng) chưa được đo trên toàn bộ 114 journey.
- J138 dùng khách C039, trùng khách với J039/J053 ở `private_v2`; là ngoại lệ đã ghi trong `split.json`.

Chi phí vòng 2: 0,01322 USD/cuộc (p50 0,01302 / p95 0,02103), 13,22 USD / 1.000 cuộc.
