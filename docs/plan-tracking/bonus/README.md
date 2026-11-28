# Điểm cộng: kế hoạch và tình trạng

Nguồn: mục "Điểm thưởng (tối đa +5%)" của đề, trang 10. **Đề chỉ tính khi phần M1 đã hoàn chỉnh**, nên lượt đo `private_v2`, video và slide ([checklist M2](../m2/README.md) nhóm 2) phải xong trước. Cập nhật 2026-11-28, đối chiếu `origin/main` (`fd2ca23`) và nhánh `feat/bonus-assist` (`ec3153c`). Nhánh này **chỉ có trên máy đội, chưa push**.

## Checklist để chọn (2026-11-28)

- [x] Cảnh báo cam kết sai trong cuộc gọi (6): trên `main`, có đo
- [x] Google Calendar và Google Sheets (9): trên `main`
- [~] Voice real-time và ngắt lời (1): chạy được, chưa đo p95, chưa thử mic thật
- [~] Hai người chung SĐT (2b): bằng lời nói, chưa dùng giọng
- [ ] Playbook (5), dự báo chốt đơn và gọi lại (7), drift (8): code ở nhánh, chưa vào `main`
- [ ] Ablation (4b), tối ưu prompt tự động (4a), voiceprint (2a): chưa làm
- [ ] LLM chạy local (3): 27/11 chốt khả năng cao bỏ vì chất lượng tệ

## Bảng quản lý

Bấm số thứ tự để mở file của mục: đề nói gì, đã có gì, việc cần làm, khi nào coi là xong.

Trạng thái: **Xong** = có trên `main`; **Ở nhánh** = có code trên `feat/bonus-assist`, chưa vào `main`; **Một phần**; **Chưa làm**.

| # | Đề yêu cầu | Trạng thái | Hiện có | Việc còn lại | Ưu tiên | Người làm |
|---|---|---|---|---|---|---|
| [1](01-voice-realtime.md) | Voicebot real-time mượt, xử lý khách ngắt lời | Một phần | `/call`: ASR và TTS local; code ngắt lời thử với ASR / TTS giả (25/11); runner `run_voice.py`; TTFA p95 3,63 s với 2 cuộc cùng lúc (28/11, chưa đạt 2,5 s) | Thử mic thật; giảm độ trễ. Chi tiết: [voicestream](../../architecture/voice/voicestream/README.md) | Thấp, tốn công | |
| [2a](02-voiceprint-chung-sdt.md) | Nhận diện khách qua giọng nói (voiceprint) | Chưa làm | Không có code | Nối vào `core/identity` như một nguồn bằng chứng (B.10) | Thấp | |
| [2b](02-voiceprint-chung-sdt.md) | Hai người dùng chung một SĐT | Một phần | Phân biệt bằng lời khách nói (`core/identity`), có ca J035. Chưa dùng giọng | Sửa lượt J035 chưa xác định được khách; đề gộp ý này với giọng nói nên chưa chắc cách bằng chữ được tính | Trung bình | |
| [3](03-chay-local.md) | Toàn bộ hệ thống, kể cả LLM, chạy local trên máy phổ thông | Một phần | ASR, TTS, embedding local; có provider `vllm` chạy GPU từ xa | LLM local: 27/11 chốt khả năng cao bỏ | Bỏ | |
| [4a](04-toi-uu-prompt-ablation.md) | Tối ưu prompt / kịch bản tự động | Chưa làm | Không có DSPy, TextGrad, GEPA hay vòng lặp tự viết. Vòng 1A / 1B là sửa tay | Vòng lặp nhỏ: sinh biến thể, chấm trên `public`, giữ bản tốt hơn, người duyệt. Không tối ưu trên `private_v2` | Trung bình | |
| [4b](04-toi-uu-prompt-ablation.md) | Ablation: cơ chế cải tiến nào tạo khác biệt | Chưa làm | Chỉ có số rời: Jev tắt / bật trên 10 journey (18/11, có kèm sửa khác), 4 cách RAG | Bật / tắt từng thành phần (memory, RAG, Jev, Playbook) trên cùng bộ test, cùng model. Baseline không bộ nhớ là bắt buộc của M1, chỉ là một dòng trong bảng | **Cao** | |
| [5](05-playbook.md) | Bộ nhớ Playbook: đúc kết cách xử lý phản đối theo persona | Ở nhánh | Gom ca, đúc kết, người duyệt, công tắc mặc định tắt | Chuyển sang `main`; đo bật / tắt; `config/playbook.md` trên `main` là luật viết tay, không phải phần này | **Cao** | |
| [6](06-canh-bao-cam-ket.md) | Phát hiện realtime nhân viên cam kết sai chính sách, cảnh báo trong cuộc gọi | Xong | Trong copilot: kiểm khi gõ và lúc gửi, trích mã mục chính sách; bộ mù bắt 59/107 câu sai, báo nhầm 6/75 ([25/11](../../eval/reports/2026-11-25/copilot-alerts.md)) | Đếm số lần "Vẫn gửi" theo nhân viên | Thấp | |
| [7a](07-du-bao-goi-lai.md) | Dự đoán xác suất chốt đơn | Ở nhánh | Logistic regression, AUC 0,932 trên hội thoại mô phỏng | Chuyển sang `main`; fit lại, ghi rõ AUC đo trên dữ liệu mô phỏng | Trung bình | |
| [7b](07-du-bao-goi-lai.md) | Đề xuất thời điểm gọi lại | Ở nhánh | Theo giờ khách hẹn, loại phản đối, hạn KM, giờ làm việc | Chuyển sang `main`; chưa có số chứng minh "tối ưu" nên gọi là "đề xuất" | Trung bình | |
| [8](08-drift.md) | Phát hiện drift phân phối câu hỏi | Ở nhánh | PSI trên loại câu hỏi, trang Giám sát drift | Chuyển sang `main`; mốc lấy từ dữ liệu mô phỏng; chưa có cảnh báo chủ động | Trung bình | |
| [9a](09-mcp-ngoai.md) | MCP ngoài: Google Calendar cho lịch gọi lại | Xong | `core/integrations/`, thử trên lịch thật 18/11 ([mục 4c](../../architecture/mcp/README.md)) | Kiểm lại trước demo: cần service account trên máy demo, bật `GOOGLE_CALENDAR_SYNC=on` | Thấp | |
| [9b](09-mcp-ngoai.md) | MCP ngoài: Google Sheets / Notion cho bảng giá | Xong phần Sheets | Đối chiếu bảng giá với catalog | Đề ghi "Sheets/Notion", không cần cả hai. Notion chỉ có ở nhánh và chưa thử tài khoản thật: đề xuất bỏ | Thấp | |

## Chuyển `feat/bonus-assist` sang `main`

Các mục 5, 6, 7, 8 (phần tô vàng trong ảnh, trừ MCP) chỉ có ở nhánh này. Tài liệu từng phần: `feat/bonus-assist:docs/assist/01…05`.

Nên **chuyển từng phần, không gộp cả nhánh**:

- Nhánh tách từ 16/11, `origin/main` đã đi thêm 84 commit. Gộp thử báo 22 xung đột, gồm `app.py`, `gateway/api.py`, `core/agent/nodes.py`, và các file UI dùng chung.
- Nhánh dùng đường dẫn cũ (`core/loop`, `core/llm_registry`), nay là `core/agent`, `core/llm`.
- `main` đã có phiên bản khác của Google Calendar / Sheets và trang `/callbacks`. **Giữ bản của `main`**, không lấy `core/integrations/`, `gateway/integration_routes.py` và trang callbacks từ nhánh.

Phần lõi là thư mục mới, dễ chuyển nhất: `core/assist/`, `core/playbook/` (chỉ phải đổi import `core.loop` → `core.agent`, `core.btc_tools` → `core.btc.mock_tools`, rồi chạy lại test). Phần cần nối lại bằng tay: `app.py`, `gateway/*_routes.py`, UI.

## Thứ tự đề xuất

- [ ] 0. Đóng M1 (điều kiện của đề).
- [x] 1. Copilot của M2 ([c6-copilot.md](../m2/c6-copilot.md)) và cảnh báo cam kết sai (mục 6) cắm vào bước kiểm trước khi gửi của copilot. Phục vụ luôn C.6 M2.
- [ ] 2. Playbook (mục 5): chuyển, rồi đo bật / tắt. Có thể dùng làm cơ chế thứ hai của C.5 M2 nếu có bước đo.
- [ ] 3. Ablation (4b): một bảng bật / tắt, dùng runner sẵn có; gồm cả kết quả bước 2.
- [ ] 4. Dự báo chốt đơn, đề xuất gọi lại, drift (mục 7, 8): chuyển cùng lúc vì dùng chung bảng `turn_stats` và `core/assist/signals.py`.
- [ ] 5. Tối ưu prompt tự động (4a), nếu còn thời gian.
- [ ] 6. Voice real-time, voiceprint, LLM local (mục 1, 2a, 3): tốn công nhất, để cuối.

## Tiêu chí "xong" của mỗi mục

- Có trên `main`, test chạy bằng lệnh, có trong demo.
- Công tắc mặc định tắt nếu phần đó đổi câu trả lời của agent; `run_eval` mặc định không đổi kết quả.
- Con số nào nêu ra cũng có lệnh chạy lại và báo cáo trong `docs/eval/`; dữ liệu mô phỏng ghi rõ là mô phỏng.

## Điểm trừ nặng của đề (kiểm trước khi nộp)

| Điểm trừ | Hiện trạng |
|---|---|
| Không có Session Continuity | Đã có |
| Không có baseline | Đã có (`baseline_no_memory`), lượt 25/11 và 28/11 |
| Số liệu không chạy lại được | Code 28/11 chưa commit; phải commit đúng bản đã đo trước khi đưa số vào slide |
| Dùng dữ liệu khách thật trái phép | Toàn bộ là giả lập / TTS; còn chữ "thực tế" trong `reports/asr/ASR_BENCHMARK_REPORT.md` ([checklist M2](../m2/README.md) nhóm 8) |
