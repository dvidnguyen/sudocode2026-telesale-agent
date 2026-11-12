# C.5 Cơ chế cải tiến theo thời gian — kế hoạch M1 và M2

> Tiêu chí 5 chiếm **13%**: feedback hoạt động thật, cải tiến đo được và có người kiểm soát. Hoàn thành M1 trước, sau đó mở rộng lên M2. **Không train lại hoặc fine-tune model**; cải tiến bằng dữ liệu, bộ nhớ, tài liệu, prompt/kịch bản và điều phối.
>
> Phân biệt: checklist ghi yêu cầu của BTC; lựa chọn Knowledge Gap Loop và Reflection bên dưới là hướng team dự kiến thực hiện, không phải hai cơ chế duy nhất BTC cho phép.

## Vấn đề

BTC nêu trong case study: call center có nhiều cuộc gọi nhưng QA chỉ nghe được một phần nhỏ. Nếu không thu feedback và cải tiến, những lỗi và kinh nghiệm hữu ích tiếp tục bị bỏ qua. Các case dưới đây dùng dữ liệu giả lập; kết quả thực tế của từng lần chạy có thể khác nhau.

### 1. Câu hỏi chưa trả lời được không được tổng hợp

**Case đã ghi nhận — `J061 call_2`:** khách quay lại mua máy lọc Samsung AX40 giá 6.490.000đ và muốn chuyển khoản trước.

- **Khách hỏi:** “Đọc lại đơn coi đúng hông rồi gửi số tài khoản shop cho chị nha.”
- **Agent trả lời:** “Còn số tài khoản của shop thì em chưa có thông tin để đọc cho chị, em sẽ nhờ bộ phận xử lý đơn gửi chị ngay ạ.”
- Khách tiếp tục yêu cầu gửi số tài khoản; ở lượt sau agent gọi `handoff.transfer`. Báo cáo C.4 ghi đây là chuyển máy thừa theo cách chấm của kịch bản.
- **Vấn đề cần rút ra:** câu hỏi chưa được giải quyết cần được ghi nhận và phân loại. Chưa có thông tin không có nghĩa agent được tự bịa số tài khoản; người phụ trách phải kiểm tra nguồn và quyết định có thể bổ sung gì hoặc hướng khách tới kênh xác minh phù hợp.

Nguồn: trace [`full.jsonl`](../../eval/runs/2026-11-09-test-v1/full.jsonl) của lần chạy 2026-11-09, `J061/call_2` lượt 8–9; phân tích trong [`c4-danh-gia.md`](c4-danh-gia.md), mục “Ca hệ thống làm sai”. Không khẳng định lỗi còn ở phiên bản hiện tại.

### 2. Kịch bản tư vấn không được cập nhật từ lỗi

**Case đã ghi nhận — `J040 call_1`:** khách hỏi AirPure Y và thắc mắc vì nghe nói shop từng bán 4.900.000đ, trong khi giá agent báo là 5.200.000đ.

- **Khách hỏi:** “Ủa em không giải thích được vụ chênh giá đó hả? Hỏi lại giùm chị đi.”
- **Agent xử lý:** xin lỗi và gọi `handoff.transfer` để chuyển quản lý giải thích; sau đó nói phần chênh lệch nằm ngoài thông tin tra được nên không dám khẳng định.
- **Khách tiếp tục phản ứng:** “Hỏi hoài mà em cứ vòng vo, vậy chị biết tin ai giờ?” Cuối cuộc khách nói sẽ tìm nơi khác.
- **Vấn đề cần rút ra:** báo cáo C.4 tính đây là chuyển máy thừa theo kịch bản. Feedback cần giúp team rà lại quy tắc chuyển máy và cách giải thích giá có nguồn, thay vì tự khẳng định lý do chênh lệch mà hệ thống không biết.

Nguồn: trace [`full.jsonl`](../../eval/runs/2026-11-09-test-v1/full.jsonl) của lần chạy 2026-11-09, `J040/call_1` lượt 7–11; phân tích trong [`c4-danh-gia.md`](c4-danh-gia.md). Trace ghi `handoff.transfer` ở lượt 7; báo cáo C.4 nhắc phản ứng của khách ở lượt 9. Đây là kết quả lịch sử, không khẳng định lỗi còn ở phiên bản hiện tại.

### 3. Chưa rút được kinh nghiệm từ cách xử lý phản đối

**Case có thật trong dữ liệu — `J061 call_2`:** khách so giá Samsung AX40: “Chỗ khác báo 5tr9 mà bên em 6tr490, chênh 600 ngàn vậy sao chị chốt được. Có giảm hông em?”

- **Agent trong trace** nói giá hiện tại là 6.490.000đ, không tự giảm ngoài chương trình và giới thiệu hàng chính hãng, bảo hành, giao lắp; sau đó hỏi địa chỉ để kiểm tra ưu đãi theo khu vực.
- **Điều cần học:** lưu được phản đối, cách xử lý, kết quả cuộc gọi và các căn cứ chính sách/tool để người phụ trách xem xét tình huống tương tự.
- **Ví dụ giả định để dễ hình dung:** một cách tư vấn khác có thể hỏi khách ưu tiên giá hay bảo hành trước khi giải thích quyền lợi. Chưa có số liệu đối chứng trong tài liệu để kết luận cách nào chốt tốt hơn; không được suy ra cách nào hiệu quả chỉ từ một cuộc gọi.

Nguồn cho hội thoại đã ghi nhận: trace [`full.jsonl`](../../eval/runs/2026-11-09-test-v1/full.jsonl), `J061/call_2` lượt 1–2. Phương án tư vấn thứ hai là ví dụ giả định, không phải kết quả đã đo của team.

### 4. Thông tin chính sách hoặc khuyến mãi có thể lỗi thời

**Case từ kịch bản — `SAMPLE-05`:** ngày 25/09 khách hỏi AirPure X đang giảm 500.000đ; kịch bản ghi giá ưu đãi 4.390.000đ và chương trình hết hạn ngày 30/09.

- **Khách gọi lại:** “Chị gọi lại lấy cái AirPure X giảm 500k hôm trước nhé.”
- **Agent trong lần thử 2026-11-07 trả lời đúng:** chương trình giảm 500.000đ tháng 9 đã hết; giá hiện tại 4.890.000đ, còn miễn phí vận chuyển và quà tặng màng lọc.
- **Rủi ro cần phòng:** nếu agent chỉ học thuộc giá phiên trước rồi tiếp tục hứa giá 4.390.000đ sau khi ưu đãi hết hạn, thông tin sẽ sai. Cần kiểm tra giá/khuyến mãi theo nguồn hiện hành; không tự bịa ưu đãi để chốt đơn.

Nguồn: kịch bản [`SAMPLE-05.json`](../../BTC-Data-Vong1-TEAMS/test_set/public_sample/SAMPLE-05.json) và trace [`full.jsonl`](../../eval/runs/2026-11-07-public-sample/full.jsonl), `call_2` lượt 1–2; đối chiếu [`c2-harness.md`](c2-harness.md), mục “Đang handle được”. Đây là ví dụ rủi ro, **không phải lỗi đã xảy ra trong lần thử được trích**.

**Mục tiêu C.5:** thu feedback → xác định vấn đề → cải tiến có kiểm soát → đo lại để biết thay đổi có thực sự hiệu quả. Việc “tự cải tiến” không đồng nghĩa tự thay đổi trọng số model.

Các case `test_v1` ở trên chỉ minh họa kết quả đã báo cáo. Khi thiết kế hoặc điều chỉnh agent, dùng bộ dev theo quy trình C.4; không điều chỉnh theo nhãn của bộ test đóng băng.

## Hiện trạng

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
