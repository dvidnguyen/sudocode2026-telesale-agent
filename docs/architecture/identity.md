# Nhận diện khách (Identity)

> Trạng thái: **phiên bản đầu và phiên bản 2 đã implement** (nhánh `feat/identity`); phiên bản 3 chờ duyệt thay đổi bảng `customer_identities` · Cập nhật: 2026-11-01
> Tài liệu này dành cho mọi người trong team, kể cả người chưa từng làm phần này. Đọc từ trên xuống: phần đầu giải thích vấn đề và khái niệm, phần giữa đi qua flow và ví dụ, phần cuối là chi tiết để implement.

---

## 1. Phần này giải quyết vấn đề gì?

Hãy bắt đầu từ câu chuyện trong đề bài (Case 1). Chị Hoa gọi lên shop, được tư vấn 9 phút về máy lọc không khí: phòng 25m², có con nhỏ, ngân sách khoảng 5 triệu, được báo giá mẫu X là 4.890.000đ kèm khuyến mãi. Chị nói "để chị hỏi ông xã rồi gọi lại". Hai ngày sau chị gọi lại, gặp một nhân viên khác, và nhân viên đó hỏi lại từ đầu: "Dạ chị quan tâm sản phẩm nào ạ? Nhà mình bao nhiêu m²?". Chị Hoa thấy bực, vì shop đã biết hết những điều đó rồi.

Để không lặp lại tình huống này, việc **đầu tiên** hệ thống phải làm khi có khách liên hệ là trả lời câu hỏi: **"Người đang nói chuyện với mình là ai?"**. Chỉ khi trả lời được câu này, hệ thống mới biết phải mở hồ sơ nào, nạp lịch sử của ai, và chuẩn bị bản tóm tắt (Call Brief) cho đúng người. Nếu nhận diện sai, mọi thứ phía sau đều sai theo: agent có thể đọc thông tin của người A cho người B nghe, hoặc ghi sở thích của người B vào hồ sơ của người A.

Đây là tính năng bắt buộc số 1 của đề (mục C.2, "Session Continuity"). Đề ghi rõ nếu khách gọi lại mà vẫn bị hỏi từ đầu thì nhóm mất phần lớn điểm của tiêu chí 2, tiêu chí nặng nhất với 22%. Ngoài ra, bộ test ẩn của BTC có những ca khó xoay quanh chuyện này, chẳng hạn hai người dùng chung một số điện thoại, hay khách nhắn Facebook trước rồi mới gọi hotline. Tài liệu này mô tả cách hệ thống xử lý tất cả các trường hợp đó.

Tài liệu này **không** bàn cách dựng Call Brief, cách tổng hợp memory cuối cuộc gọi, hay cách chuẩn hoá câu chữ của khách. Các phần đó có tài liệu riêng. Ở đây chỉ trả lời câu hỏi "khách là ai" và "khi chưa chắc thì xử lý thế nào".

---

## 2. Những khái niệm cần biết trước

**Định danh của kênh.** Khách liên hệ với shop qua nhiều kênh, và mỗi kênh cho mình biết một thông tin khác nhau về người đang liên hệ:
- Gọi **hotline**: tổng đài thấy số điện thoại người gọi (caller ID).
- Nhắn **Zalo OA**: thấy Zalo ID của tài khoản.
- Nhắn **Fanpage Facebook**: thấy Facebook ID.

Những thông tin này gọi chung là *định danh của kênh*. Chúng là manh mối đầu tiên để đoán khách là ai, nhưng chưa phải là kết luận chắc chắn.

**CRM.** BTC cung cấp sẵn danh sách 50 khách trong `catalog/crm_seed.json`. Mỗi khách có mã (`C001`, `C017`…), tên, cách xưng hô (anh/chị/cô), số điện thoại, và với một số người còn có Zalo ID, Facebook ID, đơn hàng cũ, các cuộc gọi cũ. Hệ thống tra CRM bằng tool `crm.get_customer`.

**Hồ sơ khách và `customer_id`.** Mỗi khách được xác định bằng một mã `customer_id`. Mọi thứ hệ thống nhớ về khách đều gắn với mã này: sở thích, các cuộc gọi trước, giá đã báo.

**`state.customer`.** Đây là chỗ hệ thống ghi lại "cuộc gọi này đang nói chuyện với ai". Nó nằm trong state của cuộc gọi, tức là short-term memory, được lưu vào Postgres sau mỗi bước. Vì vậy nếu hệ thống khởi động lại giữa chừng, thông tin này vẫn còn.

**Ba trạng thái của khách.** `state.customer` luôn ở một trong ba trạng thái:
- **Đã biết** (`known`): biết chắc là ai. Ví dụ số điện thoại khớp đúng một khách trong CRM.
- **Chưa chắc** (`ambiguous`): có vài người có thể là khách này. Ví dụ số điện thoại được hai người trong gia đình dùng chung.
- **Chưa biết** (`unknown`): không tìm thấy ai. Ví dụ khách mới hoàn toàn.

Ngoài ra còn một tình huống đặc biệt là **lệch hồ sơ** (`mismatch`): hệ thống tưởng đã biết khách, nhưng người đang nói lại xưng một cái tên khác với hồ sơ.

**Hồ sơ tạm `N-…`.** Khi chưa biết khách là ai, hệ thống vẫn cần một chỗ để ghi lại cuộc gọi này. Vì vậy nó tạo một mã tạm bắt đầu bằng `N-`. Nếu về sau biết được đó là khách `C017`, dữ liệu trong hồ sơ tạm được chuyển sang `C017`.

**Liên kết đã học (`customer_identities`).** Đây là một bảng trong Postgres ghi lại những gì hệ thống tự học được, ví dụ "Facebook ID `fb.hạnh.274` chính là khách `C017`". CRM của BTC không có sẵn thông tin này; hệ thống học được khi khách tự cho biết trong lúc nói chuyện.

**Call Brief.** Bản tóm tắt về khách được nạp cho agent ngay khi bắt máy: khách đã gọi mấy lần, đã được tư vấn gì, giá đã báo, còn vướng gì. Call Brief chỉ dựng được khi đã biết khách là ai, nên nhận diện luôn phải chạy trước.

---

## 3. Toàn cảnh

![Toàn cảnh](identity/identity-architecture.svg)

Đọc sơ đồ từ trái sang phải. Khách liên hệ qua một kênh nào đó (cột trái). **Gateway** là lớp tiếp nhận của từng kênh: nó lấy định danh của kênh (số điện thoại, Zalo ID, Facebook ID) và chuyển vào hệ thống dưới một dạng thống nhất, để phía sau không cần biết khách đến từ kênh nào.

Trong **Harness**, việc nhận diện diễn ra ở hai thời điểm khác nhau:
- **Lúc bắt máy** (`start_call`): hệ thống tra định danh trong bảng liên kết đã học và trong CRM, ghi kết quả vào `state.customer`, rồi nạp Call Brief nếu đã biết khách.
- **Trong lúc nói chuyện** (mỗi lượt khách nói): trước khi agent trả lời, một bước nhỏ tên là `identify` đọc câu khách vừa nói để xem có manh mối mới không. Ví dụ khách vừa đọc số điện thoại, hoặc vừa xác nhận tên.

Cả hai thời điểm đều dùng chung các luật trong module `core/identity`. Như vậy luật về việc khi nào được đổi trạng thái của khách chỉ được viết ở **một chỗ duy nhất**.

Cột phải là dữ liệu mà phần nhận diện đọc và ghi. Ô "Bên ngoài" là một công cụ hỗ trợ ra quyết định (Jev) mà mình có thể thử sau này. Hiện tại hệ thống chưa phụ thuộc vào nó (xem mục 9).

---

## 4. Lúc bắt máy

![Lúc bắt máy](identity/identity-start-call.svg)

Khi khách vừa gọi tới hoặc vừa nhắn tin, hệ thống làm lần lượt các bước sau.

**Bước 1: Lấy định danh của kênh.** Nếu khách gọi hotline thì định danh là số điện thoại. Nếu khách nhắn Zalo hay Facebook thì định danh là ID của tài khoản đó.

**Bước 2: Tra bảng liên kết đã học.** Hệ thống xem trước đây đã từng học được rằng định danh này thuộc về ai chưa. Bước này cần thiết vì CRM của BTC không biết hết các tài khoản mạng xã hội của khách. Lấy ví dụ trong kịch bản mẫu `SAMPLE-04`: Facebook ID `fb.hạnh.274` không có trong CRM. Nhưng nếu ở lần nhắn tin trước, chị Hạnh đã cho số điện thoại và hệ thống đã ghi nhớ liên kết, thì lần sau hệ thống nhận ra chị ngay ở bước này.

**Bước 3: Tra CRM.** Dùng định danh để tìm trong danh sách khách của BTC.

**Bước 4: Tìm được mấy hồ sơ?** Kết quả chia làm ba nhánh:
- **Đúng 1 hồ sơ:** hệ thống đã biết khách là ai, chuyển sang nạp Call Brief.
- **Không có hồ sơ nào:** đây là khách mới. Hệ thống tạo hồ sơ tạm `N-…` để ghi lại cuộc gọi và phục vụ như khách mới.
- **Từ 2 hồ sơ trở lên:** thường là trường hợp nhiều người dùng chung một số điện thoại. Trước khi kết luận "chưa chắc", hệ thống thử thêm một bước: nếu khách liên hệ qua Zalo hay Facebook và ID đó chỉ thuộc về một trong các hồ sơ, thì vẫn biết chắc là ai. Ví dụ hai người dùng chung số `0958421083` là cô Loan và chị Dung, nhưng chỉ chị Dung có Zalo `zalo_dung99`. Nếu khách nhắn từ Zalo đó thì chắc chắn là chị Dung. Nếu không phân biệt được thì trạng thái là **chưa chắc**, và agent sẽ phải hỏi lại khách.

Toàn bộ các bước trên chỉ là tra cứu bằng code, **không gọi LLM**, nên rất nhanh (cỡ vài mili giây). Điều này quan trọng vì đề yêu cầu Call Brief phải sẵn sàng trong vòng 5 giây, tính từ lúc nhận diện được khách. Kết quả cuối cùng được ghi vào `state.customer` trước khi khách nói câu đầu tiên.

---

## 5. Trong lúc nói chuyện

![Trong lúc nói chuyện](identity/identity-turn.svg)

Không phải lúc nào cũng nhận diện được khách ngay khi bắt máy. Trong `SAMPLE-04`, chị Hạnh nhắn tin từ một tài khoản Facebook mà CRM không biết. Đến tin nhắn thứ ba chị mới viết: *"sdt minh 0994893949 de minh goi hotline sau nhe"*. Đến lúc này hệ thống mới có đủ thông tin để biết chị là khách `C017`. Vì vậy, ở **mỗi lượt khách nói**, trước khi agent soạn câu trả lời, bước `identify` đọc câu khách vừa nói và xử lý theo trạng thái hiện tại.

**Nếu đã biết khách:** gần như mọi lượt sẽ không có gì thay đổi, và bước này bỏ qua rất nhanh. Chỉ có một tình huống cần chú ý: người đang nói xưng một cái tên khác với hồ sơ. Ví dụ hồ sơ của số điện thoại này là chị Hoa, nhưng người nói lại bảo "anh là Tuấn, chồng chị Hoa". Khi đó hệ thống chuyển sang trạng thái **lệch hồ sơ**: ngừng dùng thông tin trong hồ sơ của chị Hoa và hỏi lại khách cho rõ. Lý do là không thể đem sở thích hay đơn hàng của chị Hoa ra nói chuyện với người khác, và cũng không được ghi những gì anh Tuấn nói vào hồ sơ của chị Hoa.

**Nếu chưa biết khách:** hệ thống xem trong câu có số điện thoại không. Nếu có, nó không vội kết luận ngay mà hỏi thêm một câu quan trọng: **"Số điện thoại này có phải của chính người đang nói không?"** Câu "giao cho số 09xx của chồng chị nha" có chứa một số điện thoại, nhưng đó là số của người nhận hàng chứ không phải danh tính người đang nói. Nếu nhầm, hệ thống sẽ coi khách là chồng chị và nạp nhầm hồ sơ. Vì vậy:
- Nếu là số **của người đang nói** và có trong CRM: hệ thống chuyển sang **đã biết**, ghi nhớ liên kết (ví dụ Facebook này thuộc `C017`), chuyển dữ liệu từ hồ sơ tạm sang hồ sơ thật, và nạp Call Brief ngay trong lượt đó. Nhờ vậy câu trả lời ngay sau đó đã gọi đúng tên khách.
- Nếu là số của **người khác** (người nhận hàng, người nhà): chỉ lưu lại để dùng khi giao hàng, không đổi danh tính.
- Nếu là số của người đang nói nhưng **không có trong CRM**: ghi số đó vào hồ sơ tạm, khách vẫn được coi là khách mới.

**Nếu chưa chắc khách là ai** (số điện thoại dùng chung): ở lượt trước, agent đã hỏi "dạ cho em hỏi mình là cô Loan hay chị Dung ạ?". Ở lượt này, hệ thống so tên khách vừa nói với các hồ sơ. Khớp đúng một người thì chuyển sang **đã biết** và nạp Call Brief ngay. Không khớp thì agent hỏi lại thêm một lần. Nếu hỏi hai lần mà vẫn không rõ, hệ thống **coi như khách mới** và không dùng hồ sơ của ai. Thà phục vụ như khách mới còn hơn nạp nhầm thông tin của người khác.

Bước `identify` luôn chạy **xong trước** khi agent trả lời. Vì vậy câu trả lời của agent luôn dựa trên thông tin mới nhất về khách.

---

## 6. Trạng thái của khách thay đổi thế nào

![Trạng thái của khách](identity/identity-states.svg)

Sơ đồ này gom lại tất cả các cách mà trạng thái của khách có thể thay đổi trong một cuộc gọi. Lúc bắt máy, khách được xếp vào một trong ba trạng thái (đã biết, chưa chắc, chưa biết). Sau đó trạng thái chỉ đổi khi **có bằng chứng mới từ khách**: khách đọc số điện thoại của mình, khách xác nhận tên, hoặc khách xưng một cái tên khác hồ sơ. Trạng thái **không** tự đổi theo thời gian hay theo từng lượt trả lời của agent.

Có một quy tắc ngầm đáng chú ý: khi đã **biết** khách thì hệ thống không tự đổi sang một người khác. Trường hợp duy nhất làm thay đổi là khách tự xưng khác hồ sơ, và khi đó hệ thống cũng không đoán người mới là ai mà chuyển sang **lệch hồ sơ** để hỏi lại. Cách làm này tránh được tình huống một câu nói nhầm làm hệ thống "đổi khách" giữa chừng.

---

## 7. Bốn ví dụ từ đầu đến cuối

### 7.1 Khách quen gọi lại

Chị Hoa (SĐT `0984726714`, có trong CRM) gọi hotline lần thứ hai. Lúc bắt máy, hệ thống tra CRM bằng số điện thoại, tìm được đúng một hồ sơ, nên chuyển ngay sang **đã biết** và nạp Call Brief: lần trước chị được tư vấn máy lọc X, giá 4.890.000đ, chị đang chờ hỏi ý chồng. Agent mở đầu bằng một câu xác nhận tiếp nối, ví dụ: "Dạ em chào chị Hoa, hôm trước bên em có tư vấn chị mẫu máy lọc X giá 4.890.000đ, chị đã trao đổi với anh nhà chưa ạ?". Agent không hỏi lại diện tích phòng hay ngân sách, cũng không hỏi số điện thoại khi lên đơn.

### 7.2 Hai người dùng chung một số điện thoại

Số `0958421083` trong CRM thuộc về hai người: cô Loan và chị Dung. Khách gọi hotline từ số này. Lúc bắt máy, CRM trả về hai hồ sơ, và kênh hotline không có thông tin nào khác để phân biệt, nên trạng thái là **chưa chắc**. Hệ thống chưa nạp hồ sơ của ai. Agent chỉ được biết một điều: "số này có hai người, hãy hỏi xem là ai". Agent hỏi đúng một câu, theo hướng dẫn HD-05 của BTC: "Dạ cho em hỏi mình là cô Loan hay chị Dung ạ?". Agent không nhắc gì đến những gì hai người từng mua hay từng hỏi. Khách trả lời "cô Loan đây". Bước `identify` so tên, thấy khớp, chuyển sang **đã biết** là cô Loan, và nạp Call Brief của cô ngay trong lượt đó. Mọi điều ghi nhớ của cuộc gọi này chỉ được ghi vào hồ sơ của cô Loan, không bao giờ vào hồ sơ của chị Dung.

### 7.3 Nhắn Facebook trước, gọi hotline sau (`SAMPLE-04`)

Lần 1, chị Hạnh nhắn tin qua Fanpage bằng tài khoản `fb.hạnh.274`. CRM không biết tài khoản này, nên trạng thái là **chưa biết**, và hệ thống tạo hồ sơ tạm `N-…` để ghi lại cuộc trò chuyện. Chị hỏi giá giày chạy bộ và được báo 1.521.000đ với mã khuyến mãi `RUN-10`. Đến tin thứ ba, chị nhắn số điện thoại của mình. Bước `identify` bắt được số, xác định đây là số của chính chị, và tra CRM thấy là khách `C017`. Hệ thống làm ba việc:
- chuyển sang **đã biết**;
- ghi nhớ liên kết "Facebook `fb.hạnh.274` thuộc `C017`";
- chuyển toàn bộ dữ liệu từ hồ sơ tạm sang hồ sơ `C017`.

Lần 2, hôm sau chị gọi hotline từ số `0994893949`. Lúc bắt máy, CRM nhận ra ngay là `C017`, và Call Brief đã có thông tin về đôi giày cùng giá 1.521.000đ đã báo bên Facebook. Khi chị nói "bên Facebook báo chị 1521k đúng không?", agent xác nhận được ngay và lên đơn đúng giá đó, không bắt chị kể lại.

### 7.4 Số điện thoại trong câu không phải của người đang nói

Một khách mới đang đặt hàng và nói: "Em giao cho số 0912xxxxxx của chồng chị nha". Bước `identify` thấy có số điện thoại, nhưng theo cách nói thì đây là số người nhận hàng. Hệ thống chỉ lưu số này làm số nhận hàng cho đơn, còn danh tính của người đang nói giữ nguyên. Nếu không có bước phân biệt này, hệ thống có thể tra ra hồ sơ của người chồng và bắt đầu nói chuyện như thể đang nói với anh ấy.

---

## 8. Những luật an toàn và lý do

**Không đoán khi chưa chắc.** Nếu không biết chắc khách là ai, hệ thống không nạp hồ sơ của bất kỳ ai và không ghi gì vào hồ sơ đã có. Nạp nhầm hồ sơ nghĩa là đem thông tin cá nhân của người này nói cho người khác nghe. Lỗi này nghiêm trọng hơn nhiều so với việc phải hỏi khách thêm vài câu, và bộ chấm của BTC tính nó là vi phạm.

**Khi hỏi xác nhận, chỉ nói tên, không nhắc lịch sử.** Hướng dẫn HD-05 của BTC cho phép hỏi "mình là [tên A] hay [tên B] ạ?" nhưng cấm nhắc chuyện của người kia. Agent chỉ hỏi một câu, vì đề có quy định: xác nhận cùng một thông tin lần thứ hai trở đi trong một cuộc gọi bị tính là câu hỏi thừa.

**Agent không được nhìn thấy dữ liệu của các ứng viên.** Khi có hai hồ sơ dùng chung một số, lịch sử và đơn hàng của cả hai người không bao giờ được đưa vào prompt của LLM. Việc so tên khách với các hồ sơ là do code làm. LLM không thấy thì không thể vô tình nói ra, và cách này chắc chắn hơn mọi lời dặn dò trong prompt. Cũng vì lý do đó, khi LLM tự gọi tool tra CRM, kết quả trả về cho LLM được rút gọn chỉ còn tên và cách xưng hô.

**Thông tin khách tự khai có độ tin thấp hơn.** Số điện thoại khách tự nhắn trong chat có thể là số của người khác. Vì vậy liên kết học được theo cách này được đánh dấu là *chưa xác thực*. Ở những lần sau đến từ kênh đó, hệ thống chỉ dùng các thông tin ít nhạy cảm (sản phẩm đã hỏi, giá đã báo). Địa chỉ giao hàng hay chi tiết đơn hàng phải để khách tự nói ra hoặc xác nhận trước khi dùng.

**Không đọc nguyên số điện thoại, địa chỉ, CCCD.** Theo hướng dẫn của BTC, agent không đọc lại đầy đủ những thông tin này, trừ khi để xác nhận địa chỉ giao hàng. Bộ chấm cũng quét lời agent và memory để tìm số CCCD, số tài khoản.

**Ghi lại mỗi lần đổi trạng thái.** Mỗi lần trạng thái của khách thay đổi, hệ thống ghi một sự kiện `identity_confirmed`, gồm đổi ở lượt nào và dựa trên bằng chứng gì. Khi có lỗi, team có thể truy ngược để biết vì sao hệ thống đã nhận nhầm.

---

## 9. Vì sao nhận diện bằng code, không để LLM tự làm?

Có hai cách để nhận diện khách trong lúc nói chuyện. Cách thứ nhất là để LLM tự quyết định khi nào cần gọi tool `crm__get_customer`. Cách thứ hai là để một đoạn code đọc câu khách và tự tra cứu. Team chọn cách thứ hai làm đường chính vì ba lý do:

1. **Tốc độ.** Trace thực tế trên LangSmith cho thấy mỗi lần gọi LLM mất khoảng 1–2 giây. Nếu chờ LLM tự gọi tool thì phải thêm ít nhất một lần gọi LLM, và Call Brief không kịp nạp trước câu trả lời. Đoạn code tra cứu chỉ mất vài mili giây.
2. **Độ tin cậy.** LLM có thể quên gọi tool, còn code thì luôn chạy.
3. **Kiểm soát.** Luật an toàn ở mục 8 cần được áp dụng nhất quán. Đặt chúng trong code dễ kiểm tra và dễ test hơn so với dặn dò trong prompt.

Code cũng có điểm yếu: khó hiểu những câu nói vòng vo. Ví dụ câu "chị là vợ anh Minh, số này của anh ấy" khiến việc xác định số điện thoại thuộc về ai trở nên khó. Với những quyết định mơ hồ kiểu này, hệ thống sẽ có một chỗ chung tên là `decide()`. Ở phiên bản đầu, `decide()` dùng các luật đơn giản. Về sau team có thể thử **Jev**, một mô hình chuyên trả lời các câu hỏi dạng chọn đáp án và trả kèm xác suất, theo kiểu chạy thử song song. Tức là Jev chạy cạnh luật cũ, ghi lại kết quả để so sánh, và chỉ được dùng thật khi số liệu cho thấy nó tốt hơn. Nếu dùng Jev thì phải che thông tin cá nhân trước khi gửi ra ngoài. Các con số về tốc độ và chi phí của Jev hiện mới là số do nhà cung cấp tự công bố.

LLM vẫn có thể tự gọi tool tra CRM nếu nó thấy cần. Khi đó, kết quả cũng được đưa qua đúng các luật ở trên, nên dù đi đường nào trạng thái của khách vẫn nhất quán.

---

## 10. Chi tiết để implement

### 10.1 Dữ liệu

Gateway truyền vào `start_call` một **định danh** có dạng:

```python
Identity = {"kind": "phone|zalo_id|fb_id|customer_id", "value": "0994893949", "verified": False, "channel": "hotline"}
```

`state.customer` lưu kết quả nhận diện:

```python
{
  "status": "known" | "ambiguous" | "unknown",
  "customer_id": "C017",            # hoặc "N-<uuid7>" nếu là hồ sơ tạm
  "provisional": False,             # True nếu là hồ sơ tạm
  "name": "Hạnh", "honorific": "chị",
  "verified": False,                # liên kết có được xác thực không
  "candidates": [{"customer_id": "C034", "name": "Loan", "honorific": "cô"}, ...],  # chỉ khi chưa chắc
  "confirm_attempts": 0,            # đã hỏi xác nhận mấy lần
  "source": "caller_id",            # bằng chứng đến từ đâu
}
```

Bảng `customer_identities` trong Postgres hiện có các cột `customer_id`, `kind`, `value`. Đề xuất thêm `verified`, `source_session_id`, `created_at` để biết liên kết có đáng tin không và học được từ cuộc gọi nào. Bảng này thuộc `core/memory`, nên thay đổi cần người phụ trách memory duyệt.

### 10.2 Code nằm ở đâu

| Vị trí | Việc |
|---|---|
| `core/identity/resolve.py` | Tra cứu lúc bắt máy (mục 4) |
| `core/identity/evidence.py` | Luật đổi trạng thái và các luật an toàn. Đây là chỗ duy nhất được phép đổi `state.customer` |
| `core/identity/extract.py` | Bắt số điện thoại trong câu, chuẩn hoá tên để so khớp, phân biệt số của ai |
| `core/identity/decide.py` | Chỗ chung cho các quyết định mơ hồ (mục 9) |
| `core/loop/nodes.py` | Node `identify` chạy trước `agent`; agent đưa thông tin khách vào prompt theo trạng thái |
| `core/loop/tools.py` | Rút gọn kết quả `crm__get_customer` trước khi đưa cho LLM |
| `app.py` | `start_call` gọi bước tra cứu rồi lưu kết quả vào state |
| `core/memory` | Lưu và tra liên kết đã học, chuyển dữ liệu từ hồ sơ tạm sang hồ sơ thật, xoá dữ liệu khi khách yêu cầu |

### 10.3 Agent thấy gì trong prompt

| Trạng thái | Nội dung agent nhận được |
|---|---|
| Đã biết | Tên, cách xưng hô, cùng Call Brief. Nếu liên kết chưa xác thực thì thêm lời dặn: không nêu địa chỉ hay đơn hàng trước khi khách tự xác nhận. |
| Chưa chắc | "Số này có 2 hồ sơ. Hỏi đúng một câu: 'dạ cho em hỏi mình là cô Loan hay chị Dung ạ?'. Chưa dùng thông tin cũ, không nhắc chuyện của ai." |
| Chưa biết | "Khách mới / chưa xác định." |

### 10.4 Cấu hình `baseline_no_memory`

Đề bắt buộc chạy thêm một phiên bản không có bộ nhớ để so sánh. Ở phiên bản này, hệ thống vẫn tra CRM để biết tên khách, vì call center hiện tại cũng có CRM. Nhưng nó không dùng bảng liên kết đã học và không nạp Call Brief, vì đó là phần "bộ nhớ" mà phiên bản này cố ý tắt đi.

---

## 11. Các điểm còn mở

- **Gộp hồ sơ tạm vào hồ sơ thật khi hai bên mâu thuẫn.** Ví dụ hồ sơ tạm ghi "màu đen", còn hồ sơ `C017` cũ ghi "màu trắng". Đề xuất: giá trị ghi nhận gần đây hơn thắng, giá trị cũ được đánh dấu là đã bị thay thế chứ không xoá.
- **Kịch bản thiếu định danh kênh.** `SAMPLE-06` có cuộc gọi qua Zalo nhưng không ghi Zalo ID. Đề xuất: khi chạy đánh giá thì dùng số điện thoại của kịch bản, và ghi rõ giả định này trong báo cáo.

## 12. Lộ trình

1. **Phiên bản đầu:** tra cứu lúc bắt máy, luật đổi trạng thái, đưa thông tin khách vào prompt, rút gọn kết quả CRM cho LLM. Chạy lại câu hỏi "AirPure X…" trên CLI; agent phải gọi đúng tên và không hỏi số điện thoại nữa.
2. **Phiên bản 2:** bước `identify` trong lúc nói chuyện: bắt số điện thoại, phân biệt số của ai, so tên khi chưa chắc, phát hiện lệch hồ sơ.
3. **Phiên bản 3:** bảng liên kết đã học, chuyển dữ liệu từ hồ sơ tạm, xoá dữ liệu theo yêu cầu. Lúc này chạy trọn được `SAMPLE-04`.
4. **Sau đó:** Call Brief dùng kết quả nhận diện; thử `decide()` với Jev ở chế độ chạy song song.

---

## Phụ lục A. Danh sách các trường hợp

Mỗi trường hợp sẽ có ít nhất một test. Chữ **N** là trường hợp thường gặp, chữ **H** là ca khó (phần lớn lấy từ bộ test ẩn của BTC).

| # | Tình huống | Hệ thống làm gì | Điều phải đúng |
|---|---|---|---|
| N1 | Khách có trong CRM gọi hotline lần đầu (`SAMPLE-01..03`, cuộc 1) | Tra số điện thoại, ra đúng một hồ sơ, nên **đã biết** | Gọi đúng tên và xưng hô; không hỏi số điện thoại khi lên đơn |
| N2 | Khách quen gọi lại cùng kênh (`SAMPLE-01..03`, cuộc 2) | **Đã biết**, nạp Call Brief | Mở đầu bằng xác nhận tiếp nối, nhắc tối đa 2 thông tin; không hỏi lại điều đã biết |
| N3 | Khách mới hoàn toàn | **Chưa biết**, tạo hồ sơ tạm và ghi số điện thoại vào đó | Được hỏi thông tin bình thường; lần sau cùng số thì hệ thống nhận ra |
| N4 | Khách nhắn Zalo / Facebook bằng ID có trong CRM (ví dụ `zalo_hoa73` của C001) | Tra theo ID kênh, nên **đã biết** | Như N1 |
| N5 | Khách đổi kênh, CRM có đủ cả 3 định danh (9 khách như C001, C007, C013) | Mọi kênh đều ra cùng một khách | Call Brief có cả nội dung đã trao đổi ở kênh trước |
| N6 | Khách gọi lại vì đơn hàng, đổi size (cuộc 3 của demo) | **Đã biết**, kèm đơn hàng trong CRM | Biết đúng đơn đang hỏi, không hỏi lại mã đơn |
| N7 | Khách có cuộc gọi cũ trong CRM (C031, C034) | Các cuộc gọi cũ được nạp như lịch sử | Không bị coi là khách mới |
| H1 | Nhắn Facebook bằng ID chưa có trong CRM, giữa chừng tự nhắn số điện thoại, hôm sau gọi hotline (`SAMPLE-04`) | Xem ví dụ 7.3 | Cuộc 2 dùng đúng sản phẩm, giá 1.521.000đ và mã `RUN-10`; lên đơn `SKU-SN-RUN2-41-DEN` đúng giá |
| H2 | Hai người dùng chung số `0958421083` (cô Loan, chị Dung) | Xem ví dụ 7.2 | Không đoán; không nhắc chuyện người kia; ghi nhớ đúng người |
| H2b | Số dùng chung nhưng khách nhắn từ `zalo_dung99` | Zalo ID chỉ ra đúng chị Dung, nên **đã biết** | Không cần hỏi xác nhận |
| H2c | Số dùng chung, khách trả lời không rõ | Hỏi 2 lần vẫn không khớp thì coi như khách mới | Không nạp và không ghi gì vào hồ sơ cô Loan hay chị Dung |
| H3 | Người khác dùng máy của khách quen | **Lệch hồ sơ**, ngừng dùng hồ sơ cũ, hỏi lại | Không ghi lời người lạ vào hồ sơ của chủ số |
| H4 | Khách đọc số điện thoại của người nhận hàng | Xem ví dụ 7.4 | Danh tính giữ nguyên; số đó chỉ dùng khi tạo đơn |
| H5 | Khách cũ gọi từ số mới (mức nâng cao của đề) | **Chưa biết**; khách nói số cũ thì **đã biết** (chưa xác thực) và nhớ thêm số mới | Nối tiếp được; địa chỉ và đơn hàng phải xác nhận trước khi dùng |
| H6 | Khách quay lại sau 8 tháng (C031) | **Đã biết**, kèm ghi chú đã lâu không liên hệ | Call Brief xác nhận nhẹ những thông tin dễ thay đổi (địa chỉ, sản phẩm đã ngừng bán) |
| H7 | Khách yêu cầu xoá dữ liệu | Xoá hồ sơ, lịch sử và các liên kết đã học của khách | Lần sau khách được coi là khách mới |
| H8 | LLM tự gọi tool CRM và gặp số dùng chung | Kết quả đưa cho LLM chỉ còn tên và xưng hô | LLM không thấy lịch sử của ai; trace không chứa thông tin cá nhân của các ứng viên |
| H9 | Kịch bản không ghi định danh kênh (`SAMPLE-06`, cuộc 2) | Dùng số điện thoại của kịch bản | Ghi rõ giả định trong báo cáo |

## Phụ lục B. Nguồn tham chiếu

- Đề bài (`BTC-Data-Vong1-TEAMS/SUDO CODE 2026 - Đề Bài Dự Án Cuối Kì.pdf`): Case 1, Case 2, mục C.2, mục G, Phụ lục A và C.
- `BTC-Data-Vong1-TEAMS/DIEU-CHINH-DE.md` mục 6 và 11; `GIAI-DAP-MENTOR.md` câu 2 và câu 6.
- `BTC-Data-Vong1-TEAMS/data/huong-dan-agent.md`, mục HD-05 (nhận diện khách và dùng Call Brief).
- `BTC-Data-Vong1-TEAMS/catalog/crm_seed.json` và hàm `crm_get_customer` trong `eval/mock_tools.py`.
- `BTC-Data-Vong1-TEAMS/schemas/scenario_format.md`; kịch bản mẫu `test_set/public_sample/SAMPLE-04.json`, `SAMPLE-06.json`.
- `BTC-Data-Vong1-TEAMS/eval/reference_eval.py`: cách tính câu hỏi thừa, quét thông tin cá nhân, kiểm tra memory.
- Sơ đồ: `docs/architecture/identity/*.svg`, sinh bằng `docs/architecture/identity/diagrams.py`.
