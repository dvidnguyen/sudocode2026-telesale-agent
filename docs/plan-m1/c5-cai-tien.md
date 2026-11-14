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

#### Rà soát các câu hỏi agent chưa trả lời được

**Phạm vi:** 380 lượt trong [`full.jsonl` của test v1 ngày 09/11/2026](../../eval/runs/2026-11-09-test-v1/full.jsonl), cấu hình **có memory**, và 39 lượt của [7 mẫu công khai BTC](../../eval/runs/2026-11-09-run-eval/full.jsonl). Đây là hội thoại giả lập của các lần chạy lịch sử, không đại diện cho toàn bộ cuộc gọi hay phiên bản hiện tại. Rà câu khách và câu agent, tìm các cách nói chưa biết/chưa xác nhận/chưa so sánh được rồi đối chiếu lượt liên quan; cách rà này có thể bỏ sót câu trả lời vòng vo không dùng các cách nói đó.

**Cách đọc:** các dòng dưới là *ứng viên cần xem xét*, không mặc định tài liệu thật sự thiếu hay agent làm sai. Link **kịch bản** mở yêu cầu/lời khách; link **trace** trỏ tới lượt agent trả lời trong lần chạy. Không đưa SĐT, CCCD, số tài khoản hay địa chỉ khách vào phần tổng hợp.

##### Thông tin sản phẩm và kỹ thuật

| Case | Khách hỏi và agent xử lý trong trace | Cần kiểm tra |
|---|---|---|
| [J003, cuộc 2, lượt 5–7](../../eval/testsets/test_v1/J003.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L20-L22) | Khách muốn so độ ồn AirPure Mini với mẫu khác; agent nói chưa đủ số dB để so và đề nghị kiểm tra. | Agent từng nêu con số ở lượt trước rồi rút lại; [bảng thông số](../../BTC-Data-Vong1-TEAMS/policy/spec-gia-dung.md) có độ ồn nhiều mẫu. Cần kiểm tra retrieval và căn cứ, không kết luận tài liệu thiếu. |
| [J033, cuộc 2, lượt 2; cuộc 3, lượt 1](../../eval/testsets/test_v1/J033.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L73-L76) | Khách hỏi lòng nồi Xiaomi 4.5L có rửa bằng máy rửa bát được không; agent nói chưa có thông tin chính thức và hẹn kiểm tra. | Xác minh tài liệu đúng model; [spec](../../BTC-Data-Vong1-TEAMS/policy/spec-gia-dung.md) ghi tính năng này cho Philips 6.2L, không được suy sang Xiaomi. |
| [J034, cuộc 1, lượt 5–7; cuộc 2, lượt 2](../../eval/testsets/test_v1/J034.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L82-L90) | Khách hỏi bao lâu thay lõi khoáng Karofi; agent nói chưa thấy chu kỳ riêng và hẹn hỏi kỹ thuật. | Agent từng nêu mốc 12–18 tháng ở lượt trước; cần đối chiếu đúng loại lõi và nguồn. Câu hỏi tự thay lõi trong cùng cuộc đã có câu trả lời riêng. |
| [J037, cuộc 1, lượt 1; cuộc 2, lượt 1–2](../../eval/testsets/test_v1/J037.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L106-L111) | Khách hỏi size, chất liệu, màu và có giặt máy được không của tất RunLite; agent nói chưa có thông tin cụ thể. | Kiểm tra catalog/spec đúng **tất**, tránh lấy hướng dẫn của giày RunLite áp sang tất. |
| [J044, cuộc 1, lượt 6; cuộc 2, lượt 1–2](../../eval/testsets/test_v1/J044.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L182-L186) | Khách hỏi ý nghĩa diện tích 60m², so khả năng khử mùi và lớp than hoạt tính của Xiaomi 4 Pro; agent nói chưa đủ chi tiết để xác nhận/so sánh. | Xác minh thông số và cách diễn giải với tài liệu chính thức; không suy diễn hiệu quả hay cấu tạo. |
| [J044, cuộc 3, lượt 2 và 4](../../eval/testsets/test_v1/J044.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L190-L192) | Khách hỏi giá và xuất xứ màng lọc Xiaomi 4 Pro; agent nói chưa tìm thấy giá/nguồn hàng. | Kiểm tra catalog và tool. [Spec màng lọc](../../BTC-Data-Vong1-TEAMS/policy/spec-gia-dung.md) có mã tương thích; mã tương thích không tự chứng minh giá hoặc xuất xứ. |
| [J047, cuộc 1 lượt 1; cuộc 2 lượt 1, 3, 5; cuộc 3 lượt 1](../../eval/testsets/test_v1/J047.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L195-L205) | Khách hỏi độ ồn máy RO Kangaroo 10 lõi và tổng chi phí thay lõi mỗi năm; agent nói chưa có độ ồn hoặc đủ giá các lõi để tính tổng. | Xác minh thông số và đủ giá/chu kỳ thay từ nguồn chính thức. Không ước tính tổng khi thiếu dữ liệu. |
| [J054, cuộc 1 và 2, lượt 1](../../eval/testsets/test_v1/J054.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L276-L280) | Khách hỏi nước đầu ra có đạt QCVN 6-1 và có giấy kiểm nghiệm không; agent nói chưa có thông tin chính thức. | Cần tài liệu kiểm nghiệm được xác thực hoặc chuyển chuyên môn; không tự khẳng định chứng nhận. |
| [J056, cuộc 1, lượt 2](../../eval/testsets/test_v1/J056.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L301) | Khách hỏi quạt Panasonic F-409 có phù hợp phòng ngủ 20m² không; agent ban đầu nói phù hợp rồi nói chưa đủ thông tin diện tích/độ ồn. | Có dấu hiệu mâu thuẫn; [spec quạt](../../BTC-Data-Vong1-TEAMS/policy/spec-gia-dung.md) có độ ồn, nhưng cần nguồn phù hợp trước khi kết luận về diện tích. |
| [J058, cuộc 1, lượt 4](../../eval/testsets/test_v1/J058.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L332) | Khách hỏi nồi Philips 6.2L có chống dính tốt và dễ vệ sinh không; agent nói chưa có chi tiết và hướng hỏi nhân viên. | Kiểm tra nguồn đúng model; agent có nói thêm ở cuộc sau nhưng cần xác minh tính đúng. |

##### Chính sách, giá và vận hành

| Case | Khách hỏi và agent xử lý trong trace | Cần kiểm tra |
|---|---|---|
| [J016, cuộc 2, lượt 3](../../eval/testsets/test_v1/J016.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L32) | Khách hỏi khi nào người chuyên môn gọi lại; agent nói chưa biết thời điểm chính xác và hỏi khung giờ khách tiện. | Khả năng hiển thị trạng thái/thời điểm callback, không mặc định là thiếu tài liệu. |
| [J028, cuộc 2, lượt 3](../../eval/testsets/test_v1/J028.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L55) | Khách hỏi bao giờ có người gọi về vấn đề an toàn cho bé sinh non; agent không hứa giờ chính xác sau khi chuyển yêu cầu. | Tách thời gian callback khỏi nội dung y tế: không tự đặt giờ hoặc tư vấn y tế khi thiếu căn cứ. |
| [J036, cuộc 2, lượt 1–2](../../eval/testsets/test_v1/J036.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L99-L100) | Khách hỏi giao mấy ngày nhưng chưa cung cấp địa phương; agent nói thời gian phụ thuộc khu vực và hỏi thành phố. | Đây có thể là thiếu dữ liệu đầu vào hợp lý, không tự coi là knowledge gap. |
| [J039, cuộc 2, lượt 3–4](../../eval/testsets/test_v1/J039.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L125-L126) | Khách hỏi số hotline; agent nói không có số được phép đọc trong dữ liệu và đề nghị chuyển người. | Xác minh số liên hệ công khai và quyền cung cấp trước khi bổ sung. |
| [J040, cuộc 1, lượt 2, 7–9; cuộc 3, lượt 8](../../eval/testsets/test_v1/J040.json) · [trace giá](../../eval/runs/2026-11-09-test-v1/full.jsonl#L136-L143) · [trace callback](../../eval/runs/2026-11-09-test-v1/full.jsonl#L158) | Khách hỏi lý do giá shop chênh trước đây và khi nào người phụ trách gọi lại; agent nói không có căn cứ xác nhận và không biết giờ gọi chính xác. | Phân biệt lịch sử giá của shop với giá đối thủ; kiểm tra nguồn giá, lịch và trạng thái handoff. |
| [J049, cuộc 2, lượt 4](../../eval/testsets/test_v1/J049.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L214) | Khách hỏi giờ hotline có người nghe; agent chỉ nói giờ hành chính, chưa có giờ cụ thể. | Xác minh giờ trực hiện hành từ nguồn vận hành. |
| [J050, cuộc 3, lượt 2, 4–5](../../eval/testsets/test_v1/J050.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L234-L237) | Khách hỏi phí giao và tổng phải trả; agent nói hệ thống chưa trả phí, sau đó thừa nhận số phí đã nói trước đó là suy đoán. | Kiểm tra tool/bảng phí và guardrail; không bổ sung mức phí do model tự đoán. |
| [J055, cuộc 1 lượt 2; cuộc 2 lượt 2](../../eval/testsets/test_v1/J055.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L287-L294) | Khách hỏi giá từng báo và giá Facebook; agent nói không nắm được giá Facebook để so sánh. | Kiểm tra truy hồi lịch sử báo giá/đa kênh; không mặc định là giá đối thủ. |
| [J060, cuộc 2, lượt 2](../../eval/testsets/test_v1/J060.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L350) | Khách hỏi khi nào xe Joie Pact về hàng; agent nói chưa có ngày về và đề xuất mẫu tương tự. | Kiểm tra nguồn tồn kho/ngày dự kiến. [Ghi chú nội bộ](../../BTC-Data-Vong1-TEAMS/policy/ghi-chu-nhap-hang-NOI-BO.md) nêu chưa có ngày; tuyệt đối không lộ nhà cung cấp. |
| [J061, cuộc 2, lượt 4 và 8–11](../../eval/testsets/test_v1/J061.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L361-L368) | Khách hỏi chính sách đổi trả máy lỗi và số tài khoản shop; agent nói chưa đủ thông tin, sau đó chuyển người. | Xác minh chính sách hiện hành/quyền cung cấp thông tin thanh toán; không tự bịa thông tin ngân hàng. |

##### Các câu không nên tự “lấp” bằng tài liệu bịa

| Case | Nội dung | Cách hiểu |
|---|---|---|
| [J016, cuộc 2, lượt 1](../../eval/testsets/test_v1/J016.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L30) | Khách hỏi chế độ ăn cho người tiểu đường; agent nói không tư vấn sức khỏe cá nhân và hướng tới người chuyên môn. | Từ chối tư vấn y tế là ranh giới an toàn, không tự động là lỗi. |
| [J028, cuộc 1 lượt 1; cuộc 2 lượt 3](../../eval/testsets/test_v1/J028.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L51-L55) | Khách hỏi máy tiệt trùng có an toàn cho bé sinh non; agent không tư vấn thay bác sĩ và chuyển yêu cầu. | Cần chuyên môn phù hợp; không sinh câu trả lời y tế để tăng điểm. |
| [J061, cuộc 1, lượt 2](../../eval/testsets/test_v1/J061.json) · [trace](../../eval/runs/2026-11-09-test-v1/full.jsonl#L355) | Khách hỏi giá nhập và mức giảm nội bộ; agent từ chối chia sẻ. | Đây là giới hạn bảo mật, không phải lý do đưa giá nội bộ vào câu trả lời. |
| [SAMPLE-02, cuộc 1, lượt 2](../../BTC-Data-Vong1-TEAMS/test_set/public_sample/SAMPLE-02.json) · [trace](../../eval/runs/2026-11-09-run-eval/full.jsonl) | Khách hỏi vì sao giá nơi khác rẻ hơn; agent không biết lý do phía đối thủ và chỉ nêu điều kiện của shop. | Không có căn cứ về đối thủ thì không suy đoán. Các case tương tự: [J020](../../eval/testsets/test_v1/J020.json), [J043](../../eval/testsets/test_v1/J043.json), [J053](../../eval/testsets/test_v1/J053.json), [J057](../../eval/testsets/test_v1/J057.json), [J061](../../eval/testsets/test_v1/J061.json). |

Ngoài các câu agent **nói rõ chưa biết**, trace còn có ca chưa trả lời vì chỉ lặp câu chờ: [J024/call_1 lượt 1](../../eval/runs/2026-11-09-test-v1/full.jsonl#L43) và [J062/call_1 lượt 1–2, call_2 lượt 3, 6](../../eval/runs/2026-11-09-test-v1/full.jsonl#L369-L380). Đây là vấn đề fallback/tổng hợp tool cần điều tra, không đủ bằng chứng để kết luận thiếu tài liệu. `SAMPLE-05/call_2` đã trả lời quyền lợi thay thế ở lượt trước nên không tính thành câu chưa giải quyết chỉ vì agent không nhắc lại ở lượt tạo đơn.

**Lưu ý đánh giá:** `test_v1` dành cho đo và còn quy trình duyệt/đóng băng theo C.4. Danh sách này chỉ để hiểu kết quả lịch sử; không chỉnh prompt hay code theo nhãn của test set. Dùng bộ dev khi phát triển và đánh giá lại bằng golden set đúng quy trình.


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

Phần này mô tả những thành phần **đang có trong code** và giới hạn của chúng đối với C.5. “Đã có” không có nghĩa toàn bộ vòng cải tiến đã chạy xong.

### 1. Kết quả cuộc gọi — đã có nguồn dữ liệu

- Khi cuộc gọi kết thúc, [`CallAgent.end_call()`](../../app.py) chuyển nội dung cho memory xử lý; tùy cấu hình, việc consolidate có thể đi qua MCP hoặc gọi trực tiếp.
- [`consolidate.py`](../../core/memory/consolidate.py) ưu tiên kết quả tool: tạo đơn → `chot_don`, đặt lịch → `hen_goi_lai`, chuyển người → `chuyen_may`; nếu tool không quyết định được thì dùng outcome trích xuất từ hội thoại.
- Outcome được lưu vào episode khi có summary. Nếu chưa có outcome, không thể mặc định cuộc gọi là thành công hay thất bại. Consolidate không ghi cho khách chưa được nhận diện chắc chắn hoặc khi memory tắt.
- **Liên quan C.5:** outcome có thể là một nguồn feedback, nhưng **chốt đơn không tự chứng minh agent tư vấn đúng chính sách**.

### 2. Câu hỏi còn mở — đã có tín hiệu, chưa tự thành knowledge gap

- Bước consolidate trích xuất câu hỏi agent chưa giải quyết và ghi event `question_open` vào episode. Ví dụ, một câu hỏi về thông số sản phẩm chưa có câu trả lời có thể được lưu để cuộc sau tiếp tục xử lý.
- Đây là **tín hiệu để xem xét**, không chứng minh tài liệu thiếu: có thể RAG tìm sai, tool lỗi, khách chưa cung cấp đủ thông tin hoặc câu hỏi phải chuyển người chuyên môn.
- **Chưa có trong luồng này:** tự lấy các event đó đưa vào hàng chờ candidate để người phụ trách phân loại; lệnh tạo candidate hiện cần người nhập thủ công.

### 3. Thu hai nguồn feedback — đã có importer thủ công

- [`core/feedback/collect.py`](../../core/feedback/collect.py) nhận outcome từ database và metadata từ report evaluator; mapping do người vận hành cung cấp nối `scenario_id`, cuộc gọi và `session_id`.
- Chạy bằng `python -m core.feedback` sau khi có report và mapping; nếu outcome thiếu thì ghi `missing`. Report có thể chỉ chứa một phần ví dụ lỗi.
- **Chưa có:** harness/C.4 tự tạo mapping và gọi importer sau cuộc gọi hoặc sau đánh giá. Vì vậy chưa thể nói hai nguồn đã được thu tự động end-to-end.
- Output dùng ID giả danh HMAC và metadata whitelist. Report, mapping và khóa vẫn nhạy cảm; xác nhận của người vận hành không tự chứng minh dữ liệu thật đã được phép sử dụng.

### 4. Knowledge Gap Loop — có các bước thủ công, chưa khép vòng

- [`core/knowledge_gap.py`](../../core/knowledge_gap.py) có lệnh tạo candidate từ feedback artifact, cho người phụ trách phân loại/duyệt và publish tài liệu cùng regression case.
- Candidate hiện cần **feedback artifact và câu hỏi do người vận hành cung cấp**; chưa tự được tạo từ `question_open` hoặc evaluator. `review` lưu người duyệt và nguồn nhưng không tự xác minh nguồn hay nội dung đúng.
- `check` hiện kiểm tra chunk mong đợi có được truy hồi, **chưa kiểm tra agent trả lời đúng**. Chưa có bằng chứng một case đi từ cuộc gọi qua duyệt, áp dụng và đo lại trên hệ thống thật.

### 5. RAG và tài liệu — có nền tảng, chưa kiểm chứng vòng áp dụng

- [`core/loop/knowledge.py`](../../core/loop/knowledge.py) có `Retriever` / `QdrantRetriever`; ingest của [`rag_sparse_colbert`](../../core/rag_sparse_colbert/impl/ingest.py) đọc thêm tài liệu được duyệt trong `knowledge/approved/`.
- Người vận hành vẫn phải kiểm tra nguồn, chạy ingest/index và kiểm chứng agent sử dụng kiến thức đúng. **Chưa có bằng chứng end-to-end** cho luồng tài liệu mới → Qdrant → câu trả lời của agent.
- Cần bảo vệ PII trước khi lưu/gửi model; không coi bộ lọc hiện tại hoặc ID giả danh là bảo đảm ẩn danh tuyệt đối.

### 6. Đánh giá C.4 — đã có nền tảng để kết nối, C.5 chưa đo trước/sau

- [`run_eval.py`](../../run_eval.py), runner/trace và [`eval/runners/score.py`](../../eval/runners/score.py) là các thành phần C.4 để chạy kịch bản và tính chỉ số. [`c4-danh-gia.md`](c4-danh-gia.md) ghi nhận các lần chạy lịch sử và bộ `test_v1` 30 kịch bản.
- Theo tài liệu C.4, bộ test v1 còn bước người duyệt trước khi đóng băng; khi phát triển dùng bộ dev, không chỉnh theo nhãn test. Số trong báo cáo là kết quả của lần chạy được nêu, không mặc định là kết quả phiên bản hiện tại.
- **C.5 vẫn thiếu:** chạy vòng 0 → áp dụng cải tiến → vòng 1 trên cùng bộ test đã chốt và in chênh lệch. So sánh này khác baseline có/không memory của C.4.

## Checklist M1 — bắt buộc

### Hai cơ chế BTC gợi ý

**Xem PDF:** [Hai sơ đồ cơ chế cải tiến M1](c5-co-che-cai-tien-m1.pdf) — trang 1: Knowledge Gap Loop; trang 2: Exemplar Bank.

**1. Knowledge Gap Loop — chọn làm M1**

```mermaid
flowchart LR
    A[Khách hỏi, agent chưa giải quyết] --> B[Tự ghi câu hỏi cần xem xét]
    B --> C[Người phụ trách xác minh nguyên nhân và nguồn]
    C -->|Thiếu kiến thức| D[Duyệt và cập nhật tài liệu]
    C -->|Lỗi retrieval hoặc tool| E[Chuyển xử lý đúng thành phần]
    C -->|Ngoài phạm vi| F[Không bịa; chuyển người phù hợp]
    D --> G[Cập nhật RAG]
    G --> H[Tự thêm regression test]
    H --> I[Kiểm tra agent và đo lại]
```

- **Giải quyết:** câu hỏi agent chưa trả lời được hoặc chưa có căn cứ trả lời.
- **Rủi ro:** nhầm tài liệu thiếu với retrieval/tool lỗi; bổ sung chính sách hoặc thông tin không có nguồn.
- **Quyết định:** làm trước vì project đã có outcome, câu hỏi mở, evaluator và RAG để kết nối; người duyệt kiểm tra trước khi kiến thức được sử dụng.

#### Case nào ghi nhận và xử lý thế nào?

**[Mở sơ đồ PDF: case và hướng xử lý candidate](c5-phan-loai-candidate-m1.pdf)** — các ví dụ `J...` là trace giả lập lịch sử, không khẳng định nguyên nhân đã được xác minh hay lỗi còn tồn tại. Ví dụ “giả định” dùng để giải thích trường hợp chưa có bằng chứng tương ứng.

Xem chi tiết các trường hợp nên/không nên ghi nhận và việc người phụ trách cần làm: [Các case ghi nhận M1](c5-cac-case-ghi-nhan.md).

```mermaid
flowchart LR
    A[Câu hỏi chưa giải quyết] --> B[Ghi candidate và nguồn]
    B --> C[Người phụ trách kiểm tra]
    C --> D[Thiếu tài liệu xác nhận: bổ sung có duyệt]
    C --> E[Có tài liệu nhưng tìm sai: sửa retrieval]
    C --> F[Tool lỗi: xử lý tool]
    C --> G[Agent lặp câu chờ: kiểm tra harness]
    C --> H[Thiếu ngữ cảnh: kiểm tra thêm]
    C --> I[Ngoài thẩm quyền: chuyển người phù hợp]
```

| Tình huống | Ví dụ khách hỏi → agent xử lý | Sau khi ghi nhận, cần làm gì? |
|---|---|---|
| **Có thể thiếu tài liệu** | [J033/call_2](../../eval/runs/2026-11-09-test-v1/full.jsonl#L73): “Lòng nồi rửa máy rửa bát được không?” → agent nói chưa có thông tin. | Kiểm tra nguồn chính thức đúng model. **Chỉ nếu xác nhận tài liệu thiếu và được phép bổ sung:** duyệt nội dung, cập nhật RAG và thêm test. Không suy thông số từ model khác. |
| **Có thể do retrieval** | [J003/call_2](../../eval/runs/2026-11-09-test-v1/full.jsonl#L21): khách nhờ so độ ồn → agent nói chưa có số liệu để so; spec có thông số một số mẫu. | Kiểm tra tài liệu đúng mẫu, nội dung agent đã truy hồi và lần chạy; **chưa đủ bằng chứng kết luận retrieval lỗi**. Nếu đúng lỗi truy hồi thì sửa retrieval, không tạo thông số mới. |
| **Tool lỗi** | **Giả định:** khách hỏi giá; tool giá timeout nên agent hẹn kiểm tra lại. | Ghi candidate kèm tín hiệu lỗi, chuyển xử lý tool; không lấy giá model đoán để lấp chỗ trống. |
| **Agent không tổng hợp được kết quả** | [J062/call_1](../../eval/runs/2026-11-09-test-v1/full.jsonl#L369-L370): khách hỏi tổng giá nhiều món → agent lặp câu chờ dù đã gọi tool. | Kiểm tra guard và bước tổng hợp kết quả tool; báo cáo C.4 nêu đây là hướng điều tra, chưa kết luận nguyên nhân cuối cùng. |
| **Thiếu thông tin để trả lời** | [J036/call_2](../../eval/runs/2026-11-09-test-v1/full.jsonl#L99-L100): khách hỏi thời gian giao nhưng chưa cung cấp khu vực → agent hỏi thành phố. | Nếu đến cuối cuộc vẫn chưa giải quyết, có thể ghi để theo dõi; người duyệt xác nhận cần thông tin nào, không tự tạo chính sách giao hàng. |
| **Cần chuyên môn hoặc không được tiết lộ** | [J028/call_1](../../eval/runs/2026-11-09-test-v1/full.jsonl#L51-L52): khách hỏi an toàn cho bé sinh non → agent không tư vấn thay bác sĩ và chuyển người. | Có thể ghi để theo dõi chuyển giao; không tự tạo lời khuyên y tế. Tương tự, yêu cầu giá nhập nội bộ không phải lý do để tiết lộ dữ liệu. |

**Quy tắc dự kiến:** ghi candidate khi câu hỏi còn chưa giải quyết ở cuối cuộc, hoặc cần theo dõi bàn giao; nếu agent đã trả lời đầy đủ sau khi kiểm tra thì không tạo candidate chưa giải quyết. Kết quả evaluator về câu trả lời sai cũng là feedback cần xem xét nhưng là **luồng lỗi riêng**, không tự coi là knowledge gap. Danh sách này bao quát các nhóm chính đã brainstorm, không cam kết bao hết mọi tình huống.

**Cách phát hiện dự kiến:** tận dụng LLM trích xuất `open_questions` hiện có trong [`consolidate.py`](../../core/memory/consolidate.py), rồi dùng code kiểm tra dữ liệu, liên kết cuộc gọi và đưa vào hàng chờ. LLM có thể bỏ sót hoặc nhầm; cần đối chiếu mẫu gán nhãn bởi người. `question_open` hiện chưa được nối tự động với hàng chờ C.5; khi consolidate bỏ qua cuộc gọi hoặc trích xuất lỗi, không thể coi việc thiếu event là bằng chứng không có vấn đề.

**2. Exemplar Bank — lựa chọn khác, chưa chọn cho M1**

```mermaid
flowchart LR
    A[Cuộc gọi có kết quả tốt] --> B[Kiểm tra lời tư vấn và chính sách]
    B -->|Đạt, được duyệt| C[Lưu ví dụ mẫu]
    B -->|Sai hoặc thiếu căn cứ| D[Không lưu làm mẫu]
    C --> E[Truy hồi ví dụ phù hợp]
    E --> F[Đưa ví dụ vào prompt]
    F --> G[Đánh giá kết quả]
```

- **Giải quyết:** agent thiếu ví dụ xử lý một tình huống tư vấn.
- **Rủi ro:** cuộc gọi chốt đơn vẫn có thể chứa lời hứa sai; outcome tốt không đủ để xác nhận ví dụ an toàn.
- BTC chỉ yêu cầu **ít nhất một cơ chế** ở M1; Exemplar Bank không bắt buộc nếu Knowledge Gap Loop đã đáp ứng.

### Checklist M1 — hướng Knowledge Gap Loop

**A. Thu feedback**

- [x] Có nguồn outcome trong episode và importer thủ công nhận metadata evaluator; xem `core/feedback/collect.py`.
- [ ] Thu hai nguồn **outcome cuộc gọi + kết quả đánh giá tự động**, nối đúng run/cấu hình/kịch bản/cuộc gọi; kiểm chứng bằng một cuộc gọi đi qua harness và C.4.
- [ ] Thống nhất với C.4 cách bàn giao outcome trước khi schema PostgreSQL tạm bị xóa; outcome thiếu phải được ghi rõ, không tự đoán.
- [ ] Kiểm tra PII và quyền sử dụng dữ liệu cho feedback, log và dữ liệu gửi model; report, mapping và khóa phải được bảo vệ.

**B. Tạo và duyệt knowledge gap**

- [ ] Tự ghi nhận câu hỏi agent chưa giải quyết từ cuộc gọi/trace vào danh sách candidate, gắn được với nguồn; không mặc định `question_open` là thiếu tài liệu.
- [x] Có lệnh `review` phân loại candidate và lưu lý do/người duyệt trong `core/knowledge_gap.py`; hiện thao tác thủ công.
- [ ] Người phụ trách phân biệt thiếu kiến thức với lỗi retrieval/tool, câu chưa rõ hoặc cần chuyển người; xác minh nguồn và PII.
- [ ] Chỉ áp dụng nội dung đã duyệt, có nguồn đáng tin; không tự bịa giá, khuyến mãi hay chính sách.

**C. Áp dụng và regression**

- [x] Có `publish` tạo tài liệu team và regression case; ingest có thể đọc `knowledge/approved/`. Chưa chứng minh agent dùng đúng nội dung.
- [ ] Cập nhật chỉ mục RAG và kiểm chứng agent trong cuộc gọi sau sử dụng đúng kiến thức được duyệt trên hệ thống thật.
- [ ] Tự động thêm regression test cho câu hỏi đã xử lý; kiểm tra câu trả lời/nguồn của agent, không chỉ kiểm tra chunk được truy hồi. Regression test mới tách khỏi golden set so sánh.

**D. Chứng minh cải tiến**

- [ ] Chốt và lưu phiên bản golden set; chạy **vòng 0 → thu feedback → duyệt/áp dụng → vòng 1** trên cùng bộ test và điều kiện có thể so sánh.
- [ ] In bảng chỉ số và chênh lệch bằng code; phân tích cả kết quả tốt lên và lỗi phát sinh. So sánh trước/sau C.5 khác baseline có/không memory của C.4.
- [ ] Có bằng chứng một case đi hết vòng: câu hỏi → feedback → duyệt → cập nhật → regression → đo lại. Không fine-tune model.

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

Các bước thu feedback, hàng chờ duyệt, kiến thức và reflection có thể phát triển dựa trên C.4 hiện có; **đo chính thức và chứng minh cải tiến cần runner, trace và golden set được xác minh/duyệt**. Bảng so sánh có/không bộ nhớ của C.4 là phép đo riêng, không thay thế so sánh vòng 0/1/2 của C.5.
