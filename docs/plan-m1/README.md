# Kế hoạch đạt M1 — theo từng mục C của đề

> Cập nhật: 2026-11-14 (rà soát docs khớp `main` 7916b2a, mục Tình trạng M1 và Kết luận chung); 2026-11-12 (số đo); phần Thứ tự làm từ 2026-11-07 · Nguồn: rà toàn bộ repo trên `main` (`28e721f`) đối chiếu với đề (`SUDO CODE 2026 - Đề Bài`), `DIEU-CHINH-DE.md`, `GIAI-DAP-MENTOR.md` và `eval/reference_eval.py` của BTC.
> Mỗi mục C có một file: **tình trạng hiện tại** (đã có gì, thiếu gì, bằng chứng trong code) và **next action** để đạt M1. Phần nào đã giao cho người khác thì chỉ ghi tình trạng và yêu cầu, không lên plan chi tiết.

## Tình trạng M1 (cập nhật 2026-11-12)

Số đo mới nhất. Test v1 (30 kịch bản, đã duyệt và đóng băng): `docs/eval/round0-test-v1.md`, code trước các bản sửa.
Dev (32 kịch bản): `eval/runs/2026-11-12-dev-after/`, sau các bản sửa E4, E6, E8, E13. Cả hai đo baseline và hệ
thống cùng model `gpt-4.1-mini`, temperature 0. Lỗi đã biết E1–E15 và before / after: `c2-harness.md`.

| Ngưỡng M1 của đề | Test v1 (trước sửa) | Dev (sau sửa) |
|---|---|---|
| RQR giảm ≥ 40 % so baseline | ✅ 11,5 → 1,3 % | ❌ 7,3 → 6,0 % (baseline dev ít hỏi thừa) |
| TSR ≥ 70 % | ✅ 81,5 % | ✅ 96,0 % |
| HR giá ≤ 5 % | ❌ 7,4 % (gán claim sai sản phẩm) | ✅ 0,0 % |
| TTFT p95 ≤ 3 s | 2,6 s tới câu chờ / 4,3 s tới nội dung | 2,2 s tới câu chờ / 4,0 s tới nội dung |
| Total p95 ≤ 8 s, Call Brief ≤ 5 s | ✅ | ✅ |
| Chuyển máy thừa (trừ điểm tiêu chí 2, 8) | 5 | 3; sau bản sửa E1–E3: 0 trên 8 kịch bản liên quan |

Kiểm tra 20 kịch bản sau các bản sửa (10 test v1 gồm 5 ca khó, 10 dev, có baseline; `c2-harness.md` mục Kiểm tra 20
kịch bản): TSR 86,7 % (baseline 66,7 %), TSR ca khó 100 %, RQR giảm 43,1 % so baseline, chuyển máy thừa 0, HR giá & KM
6,1 % (hai claim gán nhầm sản phẩm, E11), TTFT p95 2,7 s, Call Brief p95 48 ms.

| Mục | Tình trạng | Còn thiếu cho M1 |
|---|---|---|
| C.1 Dữ liệu | Dataset vượt mọi ngưỡng; PII, trích xuất, bộ nhớ, chuẩn hóa đủ; ASR local + WER / CER trên 43 phiên của team (`docs/architecture/asr-benchmark.md`) | D01–D04: BTC trả lời team tự sinh audio theo ground truth BTC đã có; D03 cần giọng miền Trung (đang thêm vào ZeroTTS). Chưa có lời khách dạng ASR thật (`customer_turns_asr`) |
| C.2 Harness | Session Continuity, tool, guardrail, fallback đủ; lỗi E1–E4, E6, E8, E13 đã sửa | E11 (ngưỡng HR giá đang trượt), E14 xác nhận lặp, E17 ghi bộ nhớ cuối cuộc lỗi; sau đó E5, E16, E15, E9, E7, E10, E12. Chi tiết `c2-harness.md` mục "Rà soát 2026-11-14" |
| C.3 MCP | `mcp-memory`, `mcp-catalog` | Chạy tay 7 kịch bản mẫu qua MCP (chưa làm, không chặn M1) |
| C.4 Đánh giá | `run_eval.py`, test v1 đóng băng, baseline cùng model, A.6 từ script, phân tích ≥ 10 ca, chi phí mỗi cuộc | **Bộ test quá ít và quá dễ so với BTC**: nhãn lỏng (thiếu `schedule.callback`, `payment` COD); chấm lại với nhãn kiểu BTC thì TSR test v1 81,5 → 66,7 %. Cần test v2 (`test-v2-muc-tieu.md`); hỏi BTC TTFT có tính câu chờ không |
| C.5 Cải tiến | Importer feedback, Knowledge Gap Loop (CLI) | **Hoãn vòng 0 / vòng 1** tới khi có test v2 đóng băng; quy định người duyệt |
| C.6 Demo | CLI | Web UI (chat, Call Brief, timeline), video, slide; làm sau guardrail |

## Kết luận chung

*(Viết lại 2026-11-14. Bản 2026-11-07 ghi "chưa tính được chỉ số nào vì chưa có `run_eval.py`"; điều đó đã hết đúng từ 2026-11-09.)*

**Đang ở đâu.** C.1–C.4 đều có đủ phần khung mà đề M1 yêu cầu.
- `run_eval.py` chạy hai cấu hình (có và không bộ nhớ) trên bộ test v1 đã duyệt và đóng băng; mọi con số do `reference_eval.py` của BTC tính.
- 5/6 ngưỡng M1 đạt trên ít nhất một lượt đo.
- Ngưỡng đang trượt: **HR giá & KM** (6,1 % trên 20 kịch bản sau sửa, ngưỡng ≤ 5 %, lỗi E11).
- Ngưỡng chưa chắc: **TTFT**. Tới câu chờ thì 2,2–2,7 s (đạt); tới câu có nội dung thì 4,0–4,3 s (không đạt). Kết quả tùy BTC có tính câu chờ hay không.

**Vì sao chưa nói "đạt M1" được.**
1. Chưa có lượt đo sạch sau các bản sửa của PR #31. Lượt test v1 và lượt dev đủ 32 kịch bản chạy trên code cũ. Lượt 20 kịch bản có code mới nhưng được chọn theo ca từng fail và chạy song song.
2. RQR chỉ hơn ngưỡng 3 điểm (giảm 43,1 %, cần ≥ 40 %), và E14 đang kéo nó xuống.

3. Bộ test hiện tại (62 kịch bản) ít hơn và dễ hơn bộ ẩn. Nhãn lỏng hơn cách BTC gán: chấm lại trace cũ với nhãn kiểu BTC thì TSR test v1 còn khoảng 66,7 %, dưới ngưỡng. Lý do chính là agent bỏ lỡ `schedule.callback` khi khách nêu giờ. *Đây là số ước lượng bằng script tạm, chưa tái lập được từ repo; xem `test-v2-muc-tieu.md` mục 1.*

**Việc tiếp theo, theo thứ tự** (`test-v2-muc-tieu.md` mục 4):
1. Sửa và kiểm chứng trên dev: bỏ lỡ `schedule.callback`, E11, E14, E17.
2. Sửa luật gán nhãn.
3. Thêm giọng miền Trung.
4. Sinh test v2 + dev v2 theo danh mục loại ca, ưu tiên recall.
5. C.5 vòng 0 → vòng 1 trên test v2.

## Các file

| Mục đề | File | Trọng số (G) | Ai làm | Trạng thái plan |
|---|---|---|---|---|
| C.1 Dữ liệu & xử lý tiếng Việt | [c1-du-lieu-tieng-viet.md](c1-du-lieu-tieng-viet.md) | 12% | PII, trích xuất, chất lượng transcript: Claude (plan chi tiết, làm theo thứ tự đó). Audio, ASR, WER/CER, chuẩn hóa teencode: team khác | Plan chi tiết |
| C.2 Harness Agent | [c2-harness.md](c2-harness.md) | 22% | Để sau, bàn với team | Tình trạng + danh sách việc |
| C.3 MCP / A2A | [c3-mcp.md](c3-mcp.md) | 15% | Claude (MCP, không A2A) | Plan chi tiết |
| C.4 Đánh giá | [c4-danh-gia.md](c4-danh-gia.md) | 15% | Claude | Giao thức đo + vòng 1A/1B xong; vòng 1 public có kết quả; chờ quyết định sinh `report_v1` cho lượt báo cáo |
| C.5 Cơ chế cải tiến | [c5-cai-tien.md](c5-cai-tien.md) | 13% | Team | Checklist M1 (Knowledge Gap Loop) xong trên giả lập; xem [báo cáo C.5 M1](../eval/c5-m1-eval-2026-11-16.md) |
| C.6 Sản phẩm & demo | [c6-san-pham-demo.md](c6-san-pham-demo.md) | 13% | Team. UI: giai đoạn này chỉ test trên CLI | Tình trạng |
| C.4 / C.5 — bộ test v2 | [test-v2-muc-tieu.md](test-v2-muc-tieu.md) | — | Claude lập goal + danh mục; sinh dữ liệu sau khi duyệt | Goal + độ phủ hiện tại, chờ duyệt |

## Tiến độ

- 2026-11-07: C.1 mục 1–7 xong (PII SĐT / địa chỉ, đổi tên field theo BTC, trích xuất theo lượt, consolidate v2, dataset qua 8 gate cứng, mô tả dataset). 159 test harness + 26 test simulator xanh. Nhánh `feat/c1-pii-observe-dataset-quality`, PR #19. Còn lại trong C.1: audio / ASR / chuẩn hóa (Thy).

- 2026-11-07 (chiều): C.3 xong — `mcp-catalog` + `mcp-memory` (SDK `mcp` 1.30), harness và CLI đi qua MCP, 12 test MCP (có 1 ca stdio thật), overhead p95 0,87 ms; còn reconnect giữa cuộc và chạy tay 7 kịch bản mẫu. `docs/architecture/mcp.md`.

- 2026-11-09: C.1 thêm 12 journey ca khó (J051–J062, đã duyệt) → 146 phiên. Simulator kiểm luật chốt đơn / giá phiên cũ / mã SKU bằng code, kiểm tồn kho trước khi lên đơn, chặn đơn trùng; sinh lại 36 journey, 14/14 gate cứng PASS. J051 có lại đoạn đổi ý (cần duyệt lại spec). Đã commit + push `feat/hard-case-journeys` (1fd9ca9). Sau đó thêm kiểm giá theo từng sản phẩm và tổng tiền (gate `wrong_product_price`, `wrong_total`, giá phiên cũ theo sản phẩm): 16/16 gate cứng PASS, không cần sinh lại; chưa commit. Gán nhãn C.4 chưa làm.

- 2026-11-12: PR #31 đo C.4 trên test v1 (bảng A.6, chi phí, 12 ca sai), sửa E1–E4, E6, E8, E13; đo lại trên 20 kịch bản: TSR 86,7 %, RQR giảm 43,1 %, chuyển máy thừa 0, HR giá & KM 6,1 % (E11). ASR chọn PhoWhisper-small (PR #29, #30).

- 2026-11-14: rà soát C.1–C.4 trên `main` 7916b2a. Sửa các chỗ docs cũ còn ghi "chưa có" cho phần đã làm. Tìm ra nguyên nhân gốc của E11 (sản phẩm đang tư vấn không được nhớ khi cuộc 1 không gọi tool giá). Ghi lỗi mới E17: ghi bộ nhớ cuối cuộc thất bại ở J018 cuộc 1 và J031 cuộc 3. `pytest` 409 pass, 43 skip (42 test cần Postgres, máy chưa bật DB).

- 2026-11-22: đóng M1 theo `dong-m1-plan.md`. Vòng 1A sửa bộ đo (6 lỗi trích claim, thêm `claims_report.py` / `claims_replay.py`; claim sai trên trace cũ 13→6 và 18→13, không có claim đúng thành sai; `docs/eval/observer-fix-2026-11-21.md`). Vòng 1B sửa agent: giờ hẹn gọi lại, cue an toàn trẻ nhỏ, ngưỡng Jev trả hàng, "chốt" sau đọc lại đơn, `order__create` với biến thể / giá quote, guard freeship, bộ nhớ khách mới qua Fanpage / Zalo, `order__update` ghi giá mới. Thêm hai trang `/customers` (kèm xóa QT-06 từng thông tin / toàn bộ) và `/callbacks`. Giao thức đo siết cho tập `report`; viết 40 journey nháp `report_v1` (J207–J246, 40 khách mới) chờ duyệt. Chưa chạy lượt báo cáo vì chưa có tập `report_v1` được duyệt.

## Thứ tự làm (chốt 2026-11-07)

1. C.1 — PII (xem `c1` mục A)
2. C.1 — Trích xuất có cấu trúc: consolidate lại + trích theo lượt (`c1` mục B)
3. C.1 — Chất lượng transcript (`c1` mục C)
4. C.3 — MCP: `mcp-memory` + `mcp-catalog`
5. C.2 — các việc còn lại (sau khi bàn với team)
6. C.4 — runner, trace, bộ test riêng, baseline
7. C.5, C.6 — theo phân công của team

## Quy ước chung cho các plan

- Không sửa file trong `BTC-Data-Vong1-TEAMS/` trừ `simulator/` và `data/` của team.
- Tên field trong bộ nhớ / trace (`size`, `color`, `payment`, `price_vnd`…) và tên tool đặt đúng như trong kịch bản và schema BTC (`schemas/`, `test_set/public_sample/`), vì `reference_eval.py` so khớp chuỗi.
- Mỗi việc có tiêu chí "xong" kiểm tra được bằng lệnh (test hoặc script), không chấm bằng mắt.
- Số liệu ghi trong plan nếu lấy từ `docs/harness-checklist.md` mà chưa chạy lại thì đánh dấu *(checklist)*.
