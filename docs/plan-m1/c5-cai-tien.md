# C.5 Cơ chế cải tiến theo thời gian — tình trạng

> Tiêu chí 5 (13%): vòng lặp feedback hoạt động thật · chứng minh cải thiện bằng số qua 2 vòng trên cùng bộ test · có kiểm soát của con người trước khi áp dụng thay đổi. Ràng buộc: không fine-tune.
> Cập nhật: 2026-11-07. **Chưa phân công, team bàn sau.** Chỉ ghi tình trạng và gợi ý rẻ nhất.

## Checklist M1 (yêu cầu đề ↔ đã làm)

- [ ] Thu ≥ 2 nguồn feedback trong: kết quả cuộc gọi (chốt / hẹn / từ chối) · điểm tự động từ bộ đánh giá · 👍/👎 của nhân viên · khách phải nhắc lại thông tin
- [ ] ≥ 1 cơ chế: Knowledge Gap Loop (đề gợi ý chọn đầu tiên) hoặc Exemplar Bank
- [ ] Chạy vòng 0 → thu feedback → áp dụng → chạy vòng 1 **trên cùng bộ test giữ nguyên**, trình bày chênh lệch
- [ ] Thay đổi nào cần người duyệt trước khi áp dụng (an toàn)
- [x] Có sẵn dữ liệu nguồn: `episodes.outcome` (kết quả cuộc gọi), `question_open` (câu agent không trả lời được) trong `episode_events`, `guard` log mỗi lần chặn

## Phụ thuộc

Cần C.4 trước (không có runner thì không có "vòng 0 / vòng 1" đo được). Dữ liệu feedback thì harness đã ghi sẵn ở `end_call`.

## Gợi ý rẻ nhất (chưa chốt)

**Knowledge Gap Loop**: mỗi khi agent trả lời "chưa có thông tin" (guard / prompt) hoặc extractor ghi `question_open`, ghi vào `eval/knowledge_gaps.jsonl` {câu hỏi, kịch bản, lượt, docs đã lấy}. Người duyệt (file markdown đánh dấu `approved`) → thêm đoạn vào `policy/` của team (không sửa file BTC) + re-index RAG + sinh một kịch bản test mới từ câu hỏi đó. Vòng 1 chạy lại cùng bộ test + kịch bản mới. Hai nguồn feedback: "điểm tự động" (failures trong `report.json`) và "kết quả cuộc gọi" (`episodes.outcome`). Cổng người duyệt = file `approved` phải có trước khi script áp dụng.
