# Knowledge-gaps: bản tích hợp chờ duyệt vào main

Nguồn: `HuyinCP/c5-dev-20261201` tại `64aa522`. Base: `origin/main` tại `96d2677`.
Worktree: `c5-main-review`; nhánh `integration/knowledge-gaps-main`.
Chưa cập nhật local main hoặc remote main. Người dùng yêu cầu hỏi trước nếu thay đổi ảnh hưởng harness.

## Phạm vi

- Giao diện Cần xử lý, lịch sử, kết quả đo, quy tắc và bài học sau cuộc gọi.
- Bốn nhóm chủ đề; dấu nhận biết các hội thoại đã gửi vào C.5.
- Quy tắc versioned, model kiểm tra tài liệu/catalog/khuyến mãi và gộp câu hỏi.
- Duyệt nội dung có nguồn, xuất tài liệu, ingest/reindex, kiểm tra trạng thái index và replay câu gốc.
- Kho bài học PostgreSQL, phản biện đề xuất, thử trước/sau, duyệt kết quả, áp dụng/ngừng phiên bản.
- Bộ 20 ca kiểm thử workflow C.5 và công cụ reset có sao lưu; chỉ chạy khi được chủ động gọi.

Không lấy thay đổi GGML/voice, startup Uvicorn Windows, sơ đồ kiến trúc, QA diagnostic, bộ 5 ca Agent,
tài liệu đã nạp thử, chunks tạo ra, báo cáo eval cũ hoặc các thao tác reset dữ liệu của worktree nguồn.
Ba test wiring dành riêng cho QA diagnostic được loại cùng tính năng QA; test pure-rule C.5 được giữ.
Không khôi phục/xóa dữ liệu trong worktree nguồn.

## Các điểm ảnh hưởng harness phải được người dùng duyệt

| Điểm nối | Hành vi và điều kiện |
|---|---|
| `core/agent/lessons.py` | Khi `HARNESS_LESSON_LIBRARY=true`, đọc snapshot bài học đã được người duyệt áp dụng và chọn tối đa hai bài theo câu khách để thêm vào prompt. Mặc định flag là false; chế độ file `HARNESS_LESSONS` cũ vẫn giữ. |
| `core/agent/nodes.py` | Ghi ID/phiên bản bài học xuất hiện trong prompt vào response metadata để phép thử và giao diện truy vết. Không đổi router hoặc tham số tool. |
| `gateway/call_routes.py` | Khi C.5 được cho phép và `C5_GAP_JUDGE=true`, thêm một lượt model rà dữ liệu sau cuộc UI kết thúc. Chạy nền; lỗi không được biến thành lỗi câu trả lời khách. Có chi phí model bổ sung. |
| Duyệt tài liệu | Thao tác duyệt/sửa/gỡ của người dùng thay đổi kho `knowledge/approved` và index RAG. Vì vậy các lượt truy vấn tiếp theo có thể trả lời khác. Không tự duyệt hoặc ingest lúc merge. |
| Startup/migration | Tạo bảng `sales_lessons`, `sales_lesson_meta`, `c5_knowledge_tests`, `c5_gap_verdicts` và thêm các cột metadata. Bài học legacy không tự được áp dụng; cần thử và duyệt. |

`app.py`, router, guard, tool đơn hàng, nhận diện, bộ nhớ, MCP, ASR/TTS, nhà cung cấp/model và dữ liệu BTC giữ nguyên so với base.
Không thể suy ra "không đổi mọi câu trả lời" khi bật bài học hoặc duyệt nội dung RAG; đó chính là hai điểm thay đổi hành vi có chủ đích.

## Sửa trong lúc rà soát

1. Replay bài học dùng ngày cuộc gọi gốc khi có, thay vì ngày hiện tại. Bổ sung kiểm tra cho 30/09 và 01/10.
2. Chặn áp dụng bài học khi Agent chưa bật đọc kho. UI nêu rõ vẫn được xem và chạy thử, nhưng không báo áp dụng thành công giả.
3. Khôi phục ranh giới phạm vi: không mang QA diagnostic và các test wiring của QA vào bản C.5.

## Xác minh

- Regression rộng: `pytest tests core/agent/tests core/identity/tests core/memory/tests` trên database dùng một lần:
  871 passed, 1 skipped, 3 startup errors vì thiếu `DEEPSEEK_API_KEY` trong môi trường test.
- Chạy lại ba test auth cùng reflection/lesson/context với key giả chỉ để dựng model: 33 passed.
- Sau chặn activation khi flag tắt: lesson/reflection/context 31 passed. Test giữ ngày nguồn đã có trong cả lượt rộng và lượt này.
- Hợp các test đã chạy: 875 test pass, 1 skipped. Skip là fixture audio không được cài, không thuộc thay đổi C.5.
- Next route type generation, TypeScript, ESLint các file thay đổi và production build đều pass; build đã được chạy lại sau sửa UI cuối.
- Không chạy thêm eval trả lời bằng model thật trong lượt chuẩn bị merge này. Báo cáo BTC cũ không được dùng làm bằng chứng bản merge đã đạt TSR.

Log tại `tmp/pytest-review.log`, `tmp/pytest-followup.log`, `tmp/pytest-final-lessons.log`, `tmp/next-final-build.log` trong worktree tích hợp.
Database test được tạo riêng và xóa sau khi kiểm tra; không dùng database ứng dụng để chạy fixture.

## Giới hạn đã biết

Chọn bài học theo regex còn hạn chế: lượt audit trước có 3/5 đề xuất không được chọn cho đúng câu gốc.
Phép thử kiểm tra điều này qua `observable_ok`; backend không cho áp dụng khi chưa đạt và chưa được người đánh giá xác nhận.
Không tự kích hoạt các đề xuất đó để làm phép thử xanh.

`order.update` và hành vi mock đổi đơn không thay đổi trong gói này. Các lỗi hoàn thành đơn thấy ở eval trước
không được coi là đã sửa bởi knowledge-gaps.

## Bước merge sau khi được duyệt

Fetch lại origin/main và kiểm tra base không thay đổi; nếu có thay đổi mới thì rà lại các điểm nối và chạy regression liên quan.
Merge đúng commit ứng viên, không merge toàn bộ nhánh dev C.5. Không đưa thư mục dữ liệu thử hoặc các thay đổi chưa commit ở nguồn vào main.
