# C.6 Sản phẩm & demo — tình trạng

> Tiêu chí 6 (13%): giao diện dùng được cho telesale thật · hội thoại tiếng Việt tự nhiên · demo thuyết phục · ước lượng tác động kinh doanh · sáng tạo. Tiêu chí 7 (5%): mở rộng, chi phí / cuộc gọi. Tiêu chí 8 (5%): trình bày.
> Cập nhật: 2026-11-07. **Team làm. Giai đoạn này chỉ test và chạy thử trên CLI**, chưa làm UI.

## Checklist M1 (yêu cầu đề ↔ đã làm)

Giao diện (mentor Team 5 câu 9: agent tự trả lời khách; copilot là M2)
- [ ] Web đơn giản: khung hội thoại
- [ ] Call Brief hiện khi khách gọi / nhắn lại
- [ ] Dòng thời gian bộ nhớ của khách (đã tương tác gì, khi nào) — dữ liệu đã có trong `episodes` + `episode_events`, chưa có view
- [x] CLI `harness-chat` chạy được từng ca (khách quen, có lịch sử, chung SĐT, Zalo / FB, khách mới) — README
- [ ] `harness-api` trỏ `AgentHarness.apps.api.main` không tồn tại — xóa entry hoặc viết lại khi làm UI

Kịch bản demo (bắt buộc trong video 5–8 phút)
- [ ] Cuộc 1: liên hệ lần đầu, tư vấn, báo giá + KM, hẹn "để hỏi người nhà" — chạy được trên CLI, chưa quay
- [ ] Cuộc 2: nhận diện, Call Brief, mở đầu tiếp nối, không hỏi lại, chốt đơn — chạy được trên CLI (`SAMPLE-01` còn chọn sai mẫu, xem C.2)
- [ ] Cuộc 3: gọi lại sau khi đặt để đổi size / hỏi vận đơn, hệ thống biết đơn nào và cập nhật bộ nhớ — `SAMPLE-03` đã chạy đúng *(checklist)*
- [ ] Chạy script đánh giá trực tiếp cho thấy số so với baseline — chờ C.4

Ràng buộc D
- [x] Tiếng Việt tự nhiên, xưng hô theo ngữ cảnh — prompt; câu trả lời còn dài (tới 9 câu, *checklist* J06)
- [x] Agent không giả làm người khi bị hỏi — guard PB-07
- [ ] Mã nguồn chạy được theo README — README mới (chưa commit) đúng; `scripts/install.sh`, `requirements.txt` lỗi; `docs/REPO_GUIDE.md` tả cấu trúc không còn tồn tại

Sản phẩm nộp (F)
- [x] Tài liệu kiến trúc: `docs/architecture/harness-graph.md`, `identity.md`, `rag.md`
- [ ] `docs/architecture/mcp.md` — C.3
- [ ] Mô tả dataset — C.1 mục C bước 5
- [ ] Báo cáo đánh giá (bảng A.6, trước / sau cải tiến, ≥ 10 ca sai) — C.4, C.5
- [ ] Ước tính chi phí / cuộc gọi (tiêu chí 7; mentor câu 10): đếm token DeepSeek mỗi lượt × số lượt TB / kịch bản (`reference_eval` in sẵn số lượt TB)
- [ ] Video demo, slide ≤ 15

## Ghi chú cho người làm UI (khi tới lúc)

- Backend chỉ cần bọc `CallAgent` (`start_call` / `respond` / `end_call`) + một endpoint đọc timeline từ `LongTermMemory.episodes.recent` + `events`. Không có logic AI trong UI.
- Call Brief trả về từ `start_call` đã đúng `call_brief.schema.json`, hiển thị thẳng.
- Nếu C.3 xong trước, UI đọc timeline qua `mcp-memory` thay vì Postgres trực tiếp.
