# C.5 Cơ chế cải tiến theo thời gian — kế hoạch M1 và M2

> Tiêu chí 5 chiếm **13%**: feedback hoạt động thật, cải tiến đo được và có người kiểm soát. Hoàn thành M1 trước, sau đó mở rộng lên M2. **Không train lại hoặc fine-tune model**; cải tiến bằng dữ liệu, bộ nhớ, tài liệu, prompt/kịch bản và điều phối.
>
> Phân biệt: checklist ghi yêu cầu của BTC; lựa chọn Knowledge Gap Loop và Reflection bên dưới là hướng team dự kiến thực hiện, không phải hai cơ chế duy nhất BTC cho phép.

## Hiện trạng

> **Hoãn vòng 0 / vòng 1 (2026-11-14).** 62 kịch bản hiện có (test v1 + dev) ít hơn và dễ hơn bộ ẩn của BTC, nên chênh lệch đo trên chúng không chứng minh được cải tiến. C.5 chạy trên **test v2** sau khi bộ này được sinh, duyệt và đóng băng. Goal và thứ tự làm: `test-v2-muc-tieu.md`.

- [x] Có nguồn outcome cuộc gọi: `core/memory/consolidate.py` ưu tiên kết quả tool, nếu không có thì dùng kết quả trích xuất; episode được đóng với outcome khi có summary.
- [x] Có event `question_open` được trích xuất và ghi vào episode. Đây là **câu hỏi còn mở**, không tự chứng minh agent thiếu kiến thức; cần phân loại và xác nhận trước khi coi là knowledge gap.
- [x] Có cơ chế truy hồi tài liệu `Retriever` / `QdrantRetriever` trong `core/loop/knowledge.py`; có retrieval không có nghĩa đã có vòng feedback hay tự cập nhật tri thức.
- [x] Có importer thủ công nối outcome và metadata evaluator qua mapping tường minh: `core/feedback/collect.py`, `python -m core.feedback`; xem hướng dẫn và giới hạn trong README. Đây chưa phải vòng cải tiến có duyệt hay kết quả đo trước/sau.
- [ ] Runner, trace, bộ test riêng và so sánh baseline còn phụ thuộc C.4; xem `c4-danh-gia.md`. Chưa coi điểm hay cải thiện nào là đã đạt khi chưa chạy được và lưu kết quả.

## Checklist M1 — bắt buộc

### Feedback

- [x] Thu hai nguồn feedback đã chọn: importer lấy outcome cuộc gọi và metadata kết quả đánh giá, nối theo scenario/call/session qua mapping tường minh. Chạy thủ công sau cuộc gọi và evaluator; thiếu outcome được ghi `missing`, ví dụ trong report có thể bị cắt ngắn. Chưa tích hợp tự động với harness/C.4.
- [ ] Có thể import bằng chứng khách nhắc lại do nguồn ngoài cung cấp qua `--customer-repeat-evidence`; importer kiểm tra mapping, slot và thứ tự lượt, không tự xác minh nội dung. Chưa nối nguồn gán nhãn đáng tin cậy vào evaluator; `repeat_question` vẫn chỉ là agent hỏi lại. 👍/👎 nhân viên chưa triển khai.
- [x] Importer không xuất text tự do, chỉ xuất metadata whitelist và ID giả danh HMAC; kiểm tra khóa, xác nhận dữ liệu giả lập/được phép xử lý và không ghi đè output. `tests/test_feedback.py`, `core/memory/tests/test_feedback.py`.
- [ ] Kiểm tra và bảo vệ PII cho toàn bộ feedback, log, ví dụ và dữ liệu gửi model ngoài khi các luồng đó được tích hợp. Report, mapping và khóa vẫn nhạy cảm; output giả danh không bảo đảm ẩn danh; cờ xác nhận không tự chứng minh có đồng ý.

### Cơ chế 1: Knowledge Gap Loop

- [ ] Tạo candidate thủ công từ feedback artifact và câu hỏi đã che PII bằng `python -m core.knowledge_gap propose`; chưa tự phát hiện từ `question_open` hay evaluator.
- [x] Người phụ trách phân loại candidate thành thiếu kiến thức, retrieval, tool, chưa rõ hoặc chuyển người bằng lệnh `review`; lưu lý do và người duyệt. Đây là xác nhận của người vận hành, không tự xác minh nguồn.
- [ ] Gap được duyệt cần câu trả lời và nguồn trước `publish`; người vận hành phải kiểm tra thẩm quyền nguồn và PII. Chưa có kiểm chứng độc lập nội dung/nguồn.
- [ ] `publish` tạo Markdown trong `knowledge/approved`; ingest đọc thêm thư mục này. Người vận hành vẫn phải chạy ingest/index và kiểm tra agent sử dụng nội dung; chưa xác minh end-to-end với Qdrant/model.
- [ ] `publish` tạo case regression ngoài golden set; `check` kiểm tra chunk kỳ vọng có được truy hồi. Chưa kiểm tra chất lượng câu trả lời của agent hoặc chạy regression trên Qdrant thực.

### Đo hiệu quả và an toàn

- [ ] Chốt golden set trước khi chạy; chạy **vòng 0 → thu feedback → duyệt và áp dụng cải tiến → vòng 1** trên cùng golden set, giữ điều kiện chạy có thể so sánh và lưu cấu hình, phiên bản cùng kết quả.
- [ ] In bảng chỉ số và chênh lệch trước/sau bằng code. Theo dõi các tín hiệu liên quan như RQR, CCR, TSR, hallucination và vi phạm guardrail; giải thích chỉ số nào thay đổi và vì sao. Không mặc định mọi chỉ số đều cải thiện.
- [ ] Quy định và ghi nhận người duyệt trước khi áp dụng thay đổi vào tài liệu/chính sách, giá hoặc khuyến mãi, kịch bản/prompt, ví dụ và bài học có thể ảnh hưởng hành vi agent.
- [ ] Có bằng chứng một candidate gap được xác nhận, được duyệt, áp dụng, thêm regression test và đo lại. Không tính việc chỉ ghi danh sách câu hỏi là đã hoàn thành vòng cải tiến.

### Checklist thực hành M1: ví dụ khách hỏi đổi size

Ví dụ giả định: khách hỏi cách đổi size sau khi nhận giày, nhưng agent chưa tìm thấy thông tin đáng tin cậy. Đây là cách kiểm tra một vòng cải tiến, không phải kết luận rằng chính sách BTC đang thiếu.

- [ ] Cho agent xử lý câu hỏi; khi chưa đủ thông tin, agent nói chưa thể xác nhận hoặc chuyển người, **không tự hứa** thời hạn đổi hay phí vận chuyển.
- [ ] Lưu câu hỏi làm candidate gap, kèm câu trả lời của agent, tài liệu đã truy hồi nếu có và mã cuộc gọi/kịch bản; che PII.
- [ ] Gắn hai nguồn feedback với ca tương ứng: outcome cuộc gọi và kết quả đánh giá tự động. Chuyển máy không tự động là lỗi nếu agent không có thông tin đáng tin cậy.
- [ ] Người phụ trách kiểm tra nguyên nhân: tài liệu thực sự thiếu, RAG tìm sai, tool lỗi, câu hỏi chưa rõ hay trường hợp cần chuyển người. Chỉ xác nhận knowledge gap khi có căn cứ.
- [ ] Nếu đúng là thiếu kiến thức được phép bổ sung, lấy nội dung từ nguồn có thẩm quyền và để người phụ trách duyệt. Nếu tài liệu đã có mà RAG tìm sai, sửa truy hồi thay vì tạo chính sách mới.
- [ ] Áp dụng nội dung đã duyệt vào tài liệu team và cập nhật RAG; kiểm tra agent sử dụng đúng nội dung, không tự thêm cam kết.
- [ ] Thêm regression test riêng cho câu hỏi đổi size: kiểm tra agent dùng đúng nguồn được duyệt và không bịa chính sách.
- [ ] Chạy vòng 0 trước cải tiến và vòng 1 sau cải tiến trên **cùng golden set đã chốt**; chạy regression test mới riêng, lưu cấu hình và kết quả hai vòng.
- [ ] Xuất bằng code bảng chỉ số và chênh lệch; kiểm tra cả lỗi mới hoặc chỉ số xấu đi. Không coi các con số ví dụ là kết quả thực tế.

**Hoàn thành M1 khi:** có thể trình diễn và chạy lại toàn bộ chuỗi thu feedback → xác nhận và duyệt → áp dụng → kiểm tra → đo trước/sau, với bằng chứng cho từng bước.

## Checklist M2 — sau khi M1 ổn định

### Cơ chế 2: Reflection

- [ ] Sau mỗi cuộc gọi, tạo **bài học có cấu trúc** từ nội dung và kết quả cuộc gọi, có dẫn chứng để người kiểm tra truy vết được; che PII trước khi lưu hoặc gửi ra ngoài.
- [ ] Kiểm tra bài học với chính sách hiện hành, dữ liệu tool và guardrail; người duyệt trước khi bài học được lưu vào kho dùng cho cải tiến hoặc đưa vào prompt. Nội dung bị từ chối không được áp dụng.
- [ ] Không coi chốt đơn là bằng chứng duy nhất của chiến lược tốt: loại bài học khuyến khích hứa sai chính sách, bịa giá/KM hoặc tiết lộ thông tin để chốt đơn.
- [ ] Kiểm chứng bài học được duyệt có thể được sử dụng trong tình huống phù hợp và không làm sai chính sách; lưu nguồn và phiên bản đã áp dụng.

### Đánh giá, tác hại và quay lui

- [ ] Có ít nhất **2 cơ chế hoạt động thật**: Knowledge Gap Loop và Reflection theo lựa chọn của team. BTC cũng nêu Exemplar Bank và A/B test kịch bản là các cơ chế khác; không bắt buộc phải làm tất cả.
- [ ] Chạy ít nhất **3 vòng** trên cùng golden set cố định, lưu kết quả và so sánh giữa các vòng; regression suite mới chạy bổ sung, không thay đổi golden set so sánh.
- [ ] Phân tích ít nhất các trường hợp cải tiến làm hệ thống kém đi: thay đổi nào, bằng chứng trong trace, tác động và hướng xử lý. Không che kết quả xấu chỉ vì chỉ số tổng tăng.
- [ ] Lưu phiên bản tài liệu, cấu hình/kịch bản và bài học đã áp dụng để xác định chính xác thay đổi của từng vòng và khôi phục phiên bản trước.
- [ ] Trước khi đo, team xác định và công bố ngưỡng tụt chỉ số hoặc vi phạm an toàn cần quay lui; theo dõi kết quả và thực hiện/kiểm chứng rollback khi vượt ngưỡng. Đề không quy định một ngưỡng số cụ thể.

## Danh sách việc theo thứ tự

1. **Thống nhất với C.4:** xác định cách nhận outcome, kết quả evaluator, định danh cuộc gọi/kịch bản, trace và golden set; thống nhất chỉ số, điều kiện chạy và cách lưu kết quả. **Xong khi:** có thể nối một cuộc gọi với kết quả đánh giá và xác định chính xác bộ test dùng so sánh. Việc thống nhất có thể làm trước khi runner hoàn thiện.
2. **Thu feedback:** kết nối outcome và kết quả đánh giá; che PII, ghi đủ thông tin truy vết và kiểm tra trường hợp thiếu dữ liệu. **Xong khi:** xem được hai nguồn cho một ca đã chạy; `question_open` vẫn được đánh dấu là tín hiệu chưa xác nhận.
3. **Xử lý candidate gap:** phát hiện, ghi nhận, phân loại và đưa vào hàng chờ người duyệt; phân biệt thiếu tài liệu với lỗi truy hồi/tool. **Xong khi:** một candidate có thể được xác nhận hoặc từ chối kèm lý do, chưa làm thay đổi tri thức đang dùng.
4. **Áp dụng gap được duyệt:** bổ sung nội dung có nguồn vào tài liệu team, cập nhật RAG và tạo regression test riêng. **Xong khi:** câu hỏi được xử lý dựa trên nội dung đã duyệt, regression chạy được và nội dung chưa duyệt không được dùng.
5. **Reflection và an toàn:** tạo bài học có dẫn chứng, kiểm tra chính sách/guardrail, duyệt trước khi dùng và loại bài học sai dù cuộc gọi chốt đơn. **Xong khi:** có một bài học hợp lệ được dùng và một bài học hứa sai bị chặn.
6. **Phiên bản và rollback:** lưu phiên bản từng thay đổi, chốt ngưỡng trước khi đo và cách khôi phục. **Xong khi:** xác định được phiên bản đã chạy và khôi phục, kiểm tra được phiên bản trước trong một tình huống chỉ số tụt hoặc vi phạm ngưỡng.
7. **Đo và báo cáo:** sau khi C.4 có runner, trace và golden set, chạy vòng 0, 1, 2 trên cùng bộ test; chạy thêm regression suite, in bảng chênh lệch và phân tích ca gây hại. **Xong khi:** người khác chạy lại được quy trình và đối chiếu kết quả với phiên bản/config đã lưu.

Các bước thu feedback, hàng chờ duyệt, kiến thức và reflection có thể phát triển trước khi C.4 hoàn tất bằng dữ liệu đầu vào phù hợp; **đo chính thức và chứng minh cải tiến phụ thuộc C.4**. Bảng so sánh có/không bộ nhớ của C.4 là phép đo riêng, không thay thế so sánh vòng 0/1/2 của C.5.
