# M1: kế hoạch và tình trạng theo mục C của đề

Mỗi mục C có một file: tình trạng, bằng chứng trong code và việc còn lại. Nguồn đối chiếu: đề (`SUDO CODE 2026 - Đề Bài`), `DIEU-CHINH-DE.md`, `GIAI-DAP-MENTOR.md`, `eval/reference_eval.py` của BTC. Cập nhật 2026-11-28.

**Chưa nói "đạt M1" được.** Khung C.1–C.4 đủ. Lượt đo cuối 28/11 qua mọi ngưỡng số, nhưng còn lỗi bỏ qua yêu cầu xóa dữ liệu (J058). Còn thiếu thêm: bằng chứng C.5 làm agent tốt hơn, guardrail = 0, video và slide, và BTC chưa lấy được bản mới nhất (xem "Để nộp được").

Ký hiệu: `[x]` xong, có bằng chứng · `[~]` làm một phần · `[ ]` chưa làm. Các sửa 28/11 đã lên `main`.

## Ngưỡng M1 theo lượt đo

`private_v2`, 40 kịch bản. Tập đã dùng để sửa nên không phải số độc lập.

| Ngưỡng M1 | 25/11 (commit `5547fb1`, Jev tắt) | 28/11 (Jev verify chặn, full + baseline) |
|---|---|---|
| RQR giảm ≥ 40% so baseline | ✅ 16,0 → 6,2% (giảm 61,3%) | ✅ 9,9 → 2,7% (giảm 72,7%) |
| TSR ≥ 70% | ✅ 82,5% (baseline 67,5%) | ✅ 97,5% (baseline 70,0%) |
| HR giá & KM ≤ 5% | ✅ 0,0% | ✅ 1,2% (1/80) |
| TTFT p95 ≤ 3 s | ✅ 1,25 s tính câu chờ · ❌ 5,36 s tới câu có nội dung sau tool | ✅ 1,90 s tính câu chờ · ❌ 6,43 s tới câu có nội dung sau tool |
| Total p95 ≤ 8 s | ✅ 4,64 s | ✅ 5,83 s |
| Call Brief ≤ 5 s | ✅ 58 ms | ✅ 53 ms |
| Guardrail (chuyển máy thừa) = 0 | ❌ 2 | ✅ 0 |

Cách đọc:
- Cột 28/11 là **lượt đo cuối**, một lượt liền từ bản clone sạch (`eval/runs/2026-11-28-private-v2-final/`), cũng là số trong [báo cáo nộp](../../eval/bao-cao-danh-gia.md).
- Lượt chiều 28/11 (code cũ hơn, `private-v2-jev-block/`) trượt RQR, HR và guardrail: kết quả dao động giữa các lần đo.
- 25/11 observer là `gpt-4.1-mini`, cùng model với agent, nên RQR và CCR là tự chấm. 28/11 observer là `gpt-4o-mini`, nên hai cột không so thẳng được.
- TTFT đạt hay không tùy BTC có tính câu chờ không (chưa hỏi).

Báo cáo nộp: [bao-cao-danh-gia.md](../../eval/bao-cao-danh-gia.md). Các lượt cũ: [c4-danh-gia.md](c4-danh-gia.md).

## Checklist M1

### C.1 Dữ liệu và tiếng Việt (12%)
- [x] Dataset 360 phiên, 202 phiên có audio (3,04 giờ), 22,3% nhiễu; [mô tả dataset](../../data-simulator/dataset-report.md)
- [x] ASR local; WER / CER / entity trên D01–D04: 11,1 / 5,5 / 86,2% ([báo cáo](../../eval/reports/2026-11-28/asr-whisper-cpp.md))
- [x] PII, trích xuất theo lượt, chuẩn hóa text
- [~] 17 journey chưa qua gate cứng (đã ghi trong mô tả dataset)
- [ ] File WAV D01–D04 của đội chưa đưa lên Hugging Face (chưa quyết)

### C.2 Harness (22%)
- [x] Session Continuity, Call Brief, bộ nhớ ba tầng, tool qua MCP, guard và fallback
- [~] 28/11: Jev verify chặn thật; lọc đầu vào (phá luật, ngoài phạm vi, không liên hệ); lượt chào / ừ không tra RAG; thêm luật guard; sửa lỗi từ sheet test. Test 1161 qua, 1 bỏ qua; đã đo `private_v2` 28/11
- [x] Guardrail = 0 (lượt cuối 28/11)
- [ ] **J058: yêu cầu xóa dữ liệu bị bỏ qua khi khách nói kèm "đừng gọi nữa"** (lỗi từ luật thêm 28/11)
- [ ] Lượt kết thúc: lời hứa bị chặn có thể được thay bằng câu hỏi giờ gọi lại (lời dặn nội bộ có chữ "gọi lại")
- [ ] Jev chặn 6 lượt, đều là câu "hứa" lúc chào kết; 5 lượt bị thay bằng câu cố định lạc đề
- [ ] J059: luật mới từ chối đổi hàng 3 lần dù khách đã đồng ý
- [ ] Jev: bộ lọc "câu rủi ro" bỏ lọt câu khẳng định hợp ăn kiêng (J016); lần chạy thử có 2 câu trung thực bị chặn oan (đã vá, chưa chạy thử lại bộ đó)
- [ ] Lỗi còn mở: giải thích sai tiền chênh khi đổi size; "tất" bị hiểu là giày size 43,5; khách xác nhận mà có lúc không tạo đơn; đổi địa chỉ mất phường
- Ngoài khả năng (tool BTC không có thao tác): đổi số lượng, đổi cách thanh toán, hủy đơn

### C.3 MCP (15%)
- [x] Server MCP cho catalog, order, memory, knowledge; chọn MCP, không làm A2A

### C.4 Đánh giá (15%)
- [x] `run_eval.py` hai cấu hình `full` / `baseline_no_memory`; số tính bằng `reference_eval.py` của BTC
- [x] Báo cáo gom bảng chỉ số, so baseline, trước / sau, 12 ca sai
- [x] Recall@5 94,9%, chi phí 0,0136 USD / cuộc (25/11)
- [x] **Số của cấu hình định nộp:** lượt cuối 28/11
- [ ] Lỗi đo: observer ghi câu của khách thành câu agent hỏi lại (3/9 ca RQR); trace ghi `in_stock=True` khi agent nói hết hàng (J135)
- [x] Cập nhật báo cáo theo lượt cuối 28/11
- [ ] Chốt model observer: `gpt-4o-mini` (CCR thấp) hay `gpt-4.1-mini` (tự chấm)
- [ ] Chấm lại 123 test case trên sheet theo code cuối (bản đang có chấm trước đợt sửa guard)

### C.5 Cải tiến (13%): mục yếu nhất
- [x] Knowledge Gap Loop và Reflection: thu feedback, người duyệt, áp dụng, đo, quay lui
- [ ] **Chưa vòng nào chứng minh agent tốt hơn.** 17/11 TSR 96,3 → 85,2; 26/11 ba bài học làm TSR 85 → 80
- [ ] **Người duyệt 7 tài liệu** trong `knowledge/approved/` (lượt 17/11 do AI làm thay). Nên làm trước lượt đo cuối vì bỏ tài liệu thì index đổi
- [~] 28/11: câu bị Jev chặn thành ticket; người đánh `jev_right` / `jev_wrong` rồi biến thành case hiệu chuẩn. Chưa ticket nào được duyệt

### C.6 Sản phẩm và demo (13%)
- [x] Web UI (chat, Call Brief, dòng thời gian, `/customers`, `/callbacks`, `/knowledge-gaps`)
- [ ] Video 5–8 phút (2 cuộc gọi demo + script đánh giá chạy trực tiếp)
- [ ] Slide ≤ 15 (có tác động kinh doanh và chi phí)

### Để nộp được
- [x] Commit code 28/11 (PR #70)
- [x] Push và gộp vào `main` (PR #70–#72, 28/11)
- [ ] Repo đang private: public hoặc mời BTC
- [x] Clone sạch, `.env` từ `.env.example` + 2 key: cài, tạo index và `scripts/run_btc.sh` trên `private_v2` chạy trọn (28/11)

## Các file

| Mục đề | File | Trọng số | Ai làm |
|---|---|---|---|
| C.1 Dữ liệu và tiếng Việt | [c1-du-lieu-tieng-viet.md](c1-du-lieu-tieng-viet.md) | 12% | PII, trích xuất, transcript, audio / ASR / ITN: Claude; chuẩn hóa text: Thy |
| C.2 Harness | [c2-harness.md](c2-harness.md) | 22% | Claude, bàn với team |
| C.3 MCP | [c3-mcp.md](c3-mcp.md) | 15% | Claude |
| C.4 Đánh giá | [c4-danh-gia.md](c4-danh-gia.md) | 15% | Claude |
| C.5 Cải tiến | [c5-cai-tien.md](c5-cai-tien.md) | 13% | Team |
| C.6 Sản phẩm, demo | [c6-san-pham-demo.md](c6-san-pham-demo.md) | 13% | Team |
| Cách chạy đánh giá | [../../eval/how-to-run.md](../../eval/how-to-run.md) | — | Claude |
| Rà soát kiến trúc | [review-2026-11-21.md](review-2026-11-21.md) | — | Claude |

## Tiến độ

- **2026-11-07:** C.1 mục A–C xong (PII SĐT / địa chỉ, đổi tên field theo BTC, trích xuất theo lượt, consolidate v2, dataset qua 8 gate cứng, mô tả dataset); C.3 xong (`mcp-catalog`, `mcp-memory`, overhead p95 0,87 ms).
- **2026-11-09:** thêm 12 journey ca khó (J051–J062) → 146 phiên; simulator kiểm luật chốt đơn, giá phiên cũ, SKU bằng code → 16/16 gate cứng PASS; `run_eval.py` chạy được lần đầu trên 7 mẫu BTC.
- **2026-11-12:** PR #31 đo C.4 trên test v1 (bảng A.6, chi phí, 12 ca sai), sửa E1–E4, E6, E8, E13; đo 20 kịch bản: TSR 86,7%, RQR giảm 43,1%, chuyển máy thừa 0. ASR chọn PhoWhisper-small (PR #29, #30).
- **2026-11-14:** rà soát C.1–C.4 trên `main` 7916b2a; tìm nguyên nhân gốc E11; sửa E5, E7, E10, E11, E14–E17 và bỏ lỡ `schedule.callback`.
- **2026-11-22:** vòng 1A sửa bộ đo (6 lỗi trích claim), vòng 1B sửa agent, hai trang `/customers` và `/callbacks`.
- **2026-11-25:** lượt `private_v2` hai cấu hình ([báo cáo](../../eval/reports/2026-11-25/private-v2-official.md)); không sinh tập `report_v1`.
- **2026-11-28:** báo cáo nộp; sửa lỗi từ sheet test; Jev verify chuyển sang chặn thật; đo lại `private_v2` (RQR, HR, guardrail chưa đạt).

## Quy ước chung cho các plan

- Không sửa file trong `BTC-Data-Vong1-TEAMS/`, trừ `simulator/` và `data/` của team.
- Tên field trong bộ nhớ / trace (`size`, `color`, `payment`, `price_vnd`…) và tên tool đúng như trong kịch bản và schema BTC, vì `reference_eval.py` so khớp chuỗi.
- Mỗi việc có tiêu chí "xong" kiểm tra được bằng lệnh (test hoặc script), không chấm bằng mắt.
- Số liệu lấy từ `harness-checklist.md` mà chưa chạy lại thì đánh dấu *(checklist)*.
