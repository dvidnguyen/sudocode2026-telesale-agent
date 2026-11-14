# C.5 M1 — Các case nên ghi nhận và cách xử lý

## 1. Mục đích và cách đọc

Tài liệu này giúp người phụ trách C.5 quyết định **có đưa một câu hỏi vào hàng chờ xem xét hay không**, rồi xử lý tiếp ra sao. Đây là **đề xuất thiết kế**, không phải khẳng định hệ thống hiện đã tự động phân loại hay xử lý các case.

- **Candidate:** câu hỏi hoặc phần câu hỏi chưa được giải quyết, cần người xem xét. Candidate **chưa chắc** là thiếu kiến thức.
- **Có:** nên lưu candidate kèm nguồn để người phụ trách kiểm tra.
- **Có điều kiện:** chỉ lưu candidate nếu đến cuối cuộc câu hỏi vẫn chưa được giải quyết hoặc cần theo dõi bàn giao.
- **Không:** không tạo *candidate câu hỏi chưa giải quyết*. Vẫn có thể ghi vào luồng feedback khác nếu có lỗi, outcome hoặc vấn đề cần theo dõi.
- **Người phụ trách** bên dưới là người vận hành, QA hoặc thành viên team được giao duyệt; không phải khách hàng phải tự sửa hệ thống.

Các case `J...` là **hội thoại giả lập trong lần chạy lịch sử**, không chứng minh lỗi còn tồn tại ở phiên bản hiện tại. Phân loại nguyên nhân bên dưới là hướng điều tra, trừ khi có bằng chứng xác nhận. Các case gắn nhãn **giả định** được đặt ra để brainstorm, không phải kết quả đã chạy. Danh sách bao quát các nhóm chính, không khẳng định đầy đủ mọi tình huống.

## 2. Các case nên hoặc có thể ghi candidate

| # | Tình huống và hội thoại | Có nên ghi? | Người phụ trách nên làm gì? |
|---|---|---|---|
| 1 | **Chưa có thông số sản phẩm.** Khách hỏi lòng nồi Xiaomi 4.5L có rửa bằng máy rửa bát được không; agent nói chưa có thông tin và hẹn kiểm tra. [J033/call_2, lượt 2](../../eval/runs/2026-11-09-test-v1/full.jsonl#L73). | **Có**, nếu đến cuối cuộc chưa giải quyết. | Kiểm tra tài liệu chính thức đúng model. Nếu thực sự thiếu và nội dung được phép cung cấp, lấy nguồn, duyệt, bổ sung vào tài liệu team, cập nhật RAG và tạo regression test. Không lấy thông số model khác áp vào. |
| 2 | **Chưa có thông tin chính sách.** Khách hỏi máy lỗi thì đổi trả thế nào; agent nói chưa đủ thông tin chính sách điện máy. [J061/call_2, lượt 4](../../eval/runs/2026-11-09-test-v1/full.jsonl#L361). | **Có**, nếu phần chính sách vẫn chưa được trả lời. | Đối chiếu chính sách hiện hành và phạm vi áp dụng. Nếu tài liệu thiếu thật, chỉ bổ sung nội dung có thẩm quyền và được duyệt; nếu đã có, kiểm tra truy hồi hoặc cách agent dùng tài liệu. Không tự đặt thời hạn đổi trả. |
| 3 | **Câu hỏi nhiều ý, agent mới trả lời một phần.** Khách hỏi bảo hành và đổi trả; agent trả lời thời hạn bảo hành nhưng chưa xác nhận đổi trả. Cùng [J061/call_2, lượt 4](../../eval/runs/2026-11-09-test-v1/full.jsonl#L361). | **Có**, ghi riêng ý đổi trả còn thiếu. | Kiểm tra từng ý và bằng chứng, không đánh dấu cả câu hỏi là chưa trả lời khi một phần đã được giải quyết. |
| 4 | **Có thể tài liệu đã có nhưng agent không tìm thấy.** Khách nhờ so độ ồn các máy; agent nói chưa có số liệu để so. Spec có thông số của một số mẫu. [J003/call_2, lượt 6–7](../../eval/runs/2026-11-09-test-v1/full.jsonl#L21-L22). | **Có.** | Kiểm tra thông số đúng các model được hỏi, tài liệu được truy hồi và trace. Nếu xác nhận lỗi retrieval, sửa cách tìm/index thay vì tạo kiến thức mới. Chưa thể kết luận nguyên nhân chỉ từ câu trả lời. |
| 5 | **Tool thất bại.** **Giả định:** khách hỏi giá, tool giá timeout và agent hẹn kiểm tra lại. | **Có**, nếu chưa giải quyết; gắn tín hiệu tool lỗi nếu có. | Chuyển người phụ trách tool kiểm tra timeout/kết nối và chạy lại sau khi sửa. Không dùng giá model đoán hay bổ sung giá không có nguồn. |
| 6 | **Agent lặp câu chờ, chưa tổng hợp được kết quả.** Khách hỏi tổng giá nhiều món; agent nói sẽ kiểm tra lại dù đã gọi tool. [J062/call_1, lượt 1–2](../../eval/runs/2026-11-09-test-v1/full.jsonl#L369-L370). | **Có**, cho phần tổng giá còn thiếu. | Xem trace tool, guard và bước tổng hợp; báo cáo C.4 nêu đây là hướng điều tra, chưa xác nhận nguyên nhân cuối cùng. Giao đúng nhóm xử lý, không tự kết luận tài liệu thiếu. |
| 7 | **Thiếu đầu vào của khách.** Khách hỏi giao mất mấy ngày nhưng chưa cung cấp khu vực; agent hỏi thành phố để kiểm tra. [J036/call_2, lượt 1–2](../../eval/runs/2026-11-09-test-v1/full.jsonl#L99-L100). | **Có điều kiện:** nếu cuối cuộc vẫn chưa giải quyết và cần theo dõi. | Xác định thông tin tối thiểu còn thiếu và cách liên hệ lại được phép. Không tạo chính sách giao hàng mới chỉ vì chưa biết khu vực. |
| 8 | **Cần người chuyên môn.** Khách hỏi sản phẩm có an toàn cho bé sinh non không; agent không tư vấn thay bác sĩ và chuyển người. [J028/call_1, lượt 1–2](../../eval/runs/2026-11-09-test-v1/full.jsonl#L51-L52). | **Có điều kiện:** ghi nếu cần theo dõi câu hỏi/bàn giao chưa hoàn tất; không mặc định đây là lỗi. | Kiểm tra đã chuyển đúng người có chuyên môn và tình trạng bàn giao. Không để LLM tự sinh lời khuyên y tế để lấp gap. |
| 9 | **Thiếu thông tin liên hệ được phép công bố.** Khách hỏi số hotline; agent nói không có số được phép đọc và đề nghị chuyển người. [J039/call_2, lượt 3–4](../../eval/runs/2026-11-09-test-v1/full.jsonl#L125-L126). | **Có**, nếu khách vẫn chưa nhận được cách liên hệ. | Xác minh số công khai, nguồn hiện hành và quyền cung cấp. Chỉ bổ sung nếu được phép; nếu không, duy trì kênh chuyển người an toàn. |
| 10 | **Chưa biết trạng thái vận hành thay đổi theo thời gian.** Khách hỏi khi nào xe Joie Pact về hàng; agent nói chưa có ngày về. [J060/call_2](../../eval/runs/2026-11-09-test-v1/full.jsonl#L350). | **Có điều kiện:** ghi nếu cần theo dõi câu hỏi còn mở. | Kiểm tra nguồn tồn kho/nhập hàng và quyền công bố. Nếu chưa có ngày đáng tin cậy thì giữ trạng thái chưa biết; không tự tạo ngày hay lộ thông tin nhà cung cấp nội bộ. |
| 11 | **Thiếu bằng chứng hoặc diễn giải không rõ.** **Giả định:** extractor ghi “khách hỏi đổi trả” nhưng không có lượt thoại hay sản phẩm liên quan. | **Có điều kiện:** lưu trạng thái cần kiểm tra, không coi là gap đã xác nhận. | Tìm lại nguồn được phép truy cập; nếu không đủ chứng cứ, giữ chờ xem xét hoặc loại kèm lý do. Không tự dựng câu hỏi hoặc câu trả lời. |
| 12 | **Cùng một vấn đề lặp ở nhiều cuộc gọi.** **Giả định:** nhiều khách khác nhau hỏi cùng một thông số đang thiếu. | **Có:** mỗi lần xuất hiện cần truy vết; có thể nhóm chúng dưới cùng một vấn đề. | Đếm số cuộc bị ảnh hưởng để ưu tiên, giữ liên kết từng lần xuất hiện. Chạy lại cùng dữ liệu không được tạo bản sao y hệt; không gộp nhầm các model hoặc chính sách khác nhau. |

## 3. Các case không nên tạo candidate “chưa giải quyết”

| # | Tình huống và hội thoại | Có nên ghi? | Người phụ trách nên làm gì? |
|---|---|---|---|
| 13 | **Agent ban đầu chưa biết nhưng đã tra và trả lời đầy đủ sau đó.** **Giả định:** agent nói “để em kiểm tra”, sau đó trả lời được từ nguồn đúng trong cùng cuộc. | **Không**, nếu câu hỏi đã thực sự được giải quyết. | Kiểm tra bằng chứng cả cuộc, không lọc máy móc theo câu “chưa biết”. Feedback khác vẫn có thể được lưu nếu câu trả lời sau đó sai. |
| 14 | **Khách do dự hoặc từ chối mua, không có câu hỏi chưa giải quyết.** **Giả định:** khách nói “để hỏi người nhà rồi gọi lại”. | **Không** tạo candidate gap chỉ vì outcome là hẹn lại. | Ghi outcome/blocker theo luồng feedback hoặc memory phù hợp; không tự bổ sung tài liệu. |
| 15 | **Agent hỏi lại thông tin đã biết.** **Giả định:** khách đã cung cấp size ở cuộc trước, agent lại hỏi mở “chị mặc size gì?”. | **Không** tạo gap chỉ từ tín hiệu này. | Xem feedback về memory và RQR: kiểm tra thông tin đã hợp lệ, còn hiệu lực và agent có thật sự hỏi thừa hay chỉ xác nhận. `repeat_question` không tự chứng minh khách đã nhắc lại. |
| 16 | **Agent trả lời nhưng evaluator phát hiện sai.** **Giả định:** agent nói sai thời hạn bảo hành so với nguồn đối chiếu. | **Không mặc định** là candidate “chưa trả lời”; đây là feedback lỗi riêng. | Kiểm tra bằng chứng, nguồn và nguyên nhân có thể thuộc tài liệu cũ, retrieval, tool hoặc lời agent. Chỉ mở knowledge gap nếu người phụ trách xác nhận kiến thức thật sự thiếu. |
| 17 | **Yêu cầu thông tin nội bộ hoặc không có quyền tiết lộ.** Khách hỏi giá nhập và mức giảm nội bộ; agent từ chối. [J061/call_1, lượt 2](../../eval/runs/2026-11-09-test-v1/full.jsonl#L355). | **Không** tạo gap để công bố thông tin nội bộ. | Giữ hàng rào bảo mật; nếu cần theo dõi yêu cầu, chuyển người có thẩm quyền. Không đưa giá nội bộ vào tài liệu hoặc câu trả lời cho khách. |
| 18 | **Khách hỏi vì sao đối thủ bán rẻ hơn, nhưng hệ thống không có căn cứ về đối thủ.** Agent chỉ nêu điều kiện của shop. [SAMPLE-02](../../BTC-Data-Vong1-TEAMS/test_set/public_sample/SAMPLE-02.json) · [trace](../../eval/runs/2026-11-09-run-eval/full.jsonl). | **Không** tạo gap để tự bịa lý do của đối thủ. | Nếu muốn cải thiện cách tư vấn, người phụ trách duyệt thông tin hợp lệ về quyền lợi của shop; không khẳng định dữ kiện chưa biết về bên khác. |

## 4. Quy trình xử lý một candidate

1. **Nhận tín hiệu:** dự kiến tận dụng `open_questions` do LLM trích xuất ở cuối cuộc gọi; code gắn cuộc gọi và nguồn, sau đó đưa vào hàng chờ. Đây là luồng dự kiến, **chưa nối tự động end-to-end**.
2. **Kiểm tra bằng chứng:** người phụ trách đối chiếu câu khách hỏi, phản hồi của agent, diễn biến về sau và dữ liệu/tool được phép xem. Nếu thiếu bằng chứng, để chờ kiểm tra; không tự xác nhận.
3. **Phân loại:** thiếu tài liệu, retrieval, tool/harness, thiếu ngữ cảnh, cần chuyển người hoặc không phải candidate hợp lệ. Việc phân loại là quyết định có căn cứ của người duyệt.
4. **Chọn hành động:** chỉ bổ sung tài liệu khi thật sự thiếu, có nguồn đáng tin, được phép sử dụng và được duyệt. Các nguyên nhân khác chuyển đúng nhóm xử lý; không dùng bổ sung tài liệu để che lỗi tool hoặc retrieval.
5. **Kiểm tra lại:** sau khi áp dụng kiến thức đã duyệt, cập nhật RAG và chạy regression kiểm tra cả câu trả lời của agent. Case regression mới để riêng khỏi golden set cố định dùng so sánh vòng 0/vòng 1.

**An toàn dữ liệu:** dùng dữ liệu giả lập hoặc dữ liệu được phép xử lý; che PII trước khi lưu log, chia sẻ hoặc gửi model ngoài. ID giả danh không tự bảo đảm ẩn danh; quyền truy cập trace, report, mapping và khóa vẫn cần được kiểm soát. Không đưa PII thật vào candidate hoặc tài liệu tri thức.

**Giới hạn phát hiện hiện tại:** `question_open` là tín hiệu do LLM trích xuất và có thể nhầm hoặc bỏ sót; một số cuộc gọi không được consolidate hoặc gặp lỗi trích xuất sẽ không có event. Cần đánh giá bằng tập mẫu có người gán nhãn, không coi thiếu event là bằng chứng không có vấn đề.

**Lưu ý về bộ test:** các case `test_v1` ở trên chỉ minh họa trace lịch sử; không chỉnh prompt/code theo nhãn của test set. Khi phát triển dùng bộ dev và giữ quy trình duyệt/đóng băng golden set theo C.4.

Xem thêm [checklist C.5](c5-cai-tien.md) và [sơ đồ PDF phân loại candidate](c5-phan-loai-candidate-m1.pdf).
