# Nhận diện khách (Identity)

> Trạng thái: phiên bản 1 đã chạy trên `main` · **phiên bản 2 đã implement với `LLMDecider` (DeepSeek), đã có benchmark lần 1; chưa gắn Jev** · Cập nhật: 2026-11-04

> **Thay đổi 2026-11-04: bỏ trạng thái lệch hồ sơ (`mismatch`).** Các ca nhận diện BTC cho cụ thể gồm: khách có hoặc không có trong CRM, nhận diện qua SĐT / Zalo ID / FB ID (Case 2, `SAMPLE-04`), và 2 người dùng chung SĐT (`DIEU-CHINH-DE.md` mục 11; CRM seed C034/C035 có `shared_phone_with`). Đề có nhắc "người khác dùng chung số điện thoại" trong định nghĩa memory poisoning. Nhưng 7 ca mẫu và CRM seed không có ca SĐT chỉ thuộc một người trong CRM mà người khác (không có trong CRM) cầm máy; ca đó chỉ có trong dữ liệu team tự sinh. Bộ test ẩn chưa xác minh được. Vì vậy khách **đã biết** không còn bị hỏi `denies_owner` mỗi lượt: Jev / decider chỉ được gọi khi câu có SĐT. Jev chạy song song với bản nháp của agent, nên phần bớt được là một lần gọi LLM mỗi lượt, cộng lần sinh lại câu trả lời mỗi khi Jev báo nhầm "có thể không phải chủ hồ sơ". Độ trễ của lượt bình thường gần như không đổi. Các đoạn nói về lệch hồ sơ bên dưới được đánh dấu *(đã bỏ)* và giữ lại để tham khảo. Call Brief giờ được dựng cả giữa cuộc khi khách vừa thành **đã biết** (mục 12.6).
> Tài liệu này dành cho mọi người trong team, kể cả người chưa từng làm phần này. Đọc từ trên xuống: phần đầu giải thích vấn đề và khái niệm, phần giữa đi qua flow, cách dùng Jev và ví dụ, phần cuối là chi tiết để implement.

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

**CRM.** BTC cung cấp sẵn danh sách 50 khách trong `catalog/crm_seed.json`. Mỗi khách có mã (`C001`, `C017`…), tên, cách xưng hô (anh/chị/cô), số điện thoại, và với một số người còn có Zalo ID, Facebook ID, đơn hàng cũ, các cuộc gọi cũ. Hệ thống tra CRM bằng tool `crm.get_customer`. CRM chỉ tra được theo SĐT, Zalo ID hoặc Facebook ID, **không tra được theo tên**.

**Hồ sơ khách và `customer_id`.** Mỗi khách được xác định bằng một mã `customer_id`. Mọi thứ hệ thống nhớ về khách đều gắn với mã này: sở thích, các cuộc gọi trước, giá đã báo.

**`state.customer`.** Đây là chỗ hệ thống ghi lại "cuộc gọi này đang nói chuyện với ai". Nó nằm trong state của cuộc gọi, tức là short-term memory, được lưu vào Postgres sau mỗi bước. Vì vậy nếu hệ thống khởi động lại giữa chừng, thông tin này vẫn còn.

**Bốn trạng thái của khách.** `state.customer` luôn ở một trong các trạng thái sau:
- **Đã biết** (`known`): biết chắc là ai. Ví dụ số điện thoại khớp đúng một khách trong CRM.
- **Chưa chắc** (`ambiguous`): có vài người có thể là khách này (gọi là *ứng viên*). Ví dụ số điện thoại được hai người trong gia đình dùng chung.
- **Chưa biết** (`unknown`): không tìm thấy ai. Ví dụ khách mới hoàn toàn.
- *(đã bỏ 2026-11-04)* **Lệch hồ sơ** (`mismatch`): hệ thống tưởng đã biết khách, nhưng người đang nói lại phủ nhận hoặc tự nhận là người khác.

**Hồ sơ tạm `N-…`.** Khi chưa biết khách là ai, hệ thống vẫn cần một chỗ để ghi lại cuộc gọi này. Vì vậy nó tạo một mã tạm bắt đầu bằng `N-`. Nếu về sau biết được đó là khách `C017`, dữ liệu trong hồ sơ tạm được chuyển sang `C017`. Mã tạm được giữ nguyên suốt cuộc gọi, không bao giờ bị thay bằng một mã tạm khác, để không mất dữ liệu.

**Liên kết đã học (`customer_identities`, chưa làm).** Đây là bảng dự kiến trong Postgres để ghi lại những gì hệ thống tự học được, ví dụ "Facebook ID `fb.hạnh.274` chính là khách `C017`". CRM của BTC không có sẵn thông tin này; hệ thống học được khi khách tự cho biết trong lúc nói chuyện.

**Call Brief.** Bản tóm tắt về khách được nạp cho agent ngay khi bắt máy: khách đã gọi mấy lần, đã được tư vấn gì, giá đã báo, còn vướng gì. Call Brief chỉ dựng được khi đã biết khách là ai, nên nhận diện luôn phải chạy trước.

**Jev.** Một mô hình *phân loại* của TypeSafe AI. Khác với LLM thông thường, Jev không viết ra câu trả lời. Mình đưa cho Jev một tình huống và vài câu hỏi có sẵn danh sách đáp án, Jev trả về xác suất cho từng đáp án. Code của mình đọc xác suất đó và quyết định làm gì. Mục 6 giải thích chi tiết Jev được dùng vào việc gì trong phần nhận diện.

---

## 3. Toàn cảnh

![Toàn cảnh](identity/identity-architecture.svg)

Đọc sơ đồ từ trái sang phải. Khách liên hệ qua một kênh nào đó (cột trái). **Gateway** là lớp tiếp nhận của từng kênh: nó lấy định danh của kênh (số điện thoại, Zalo ID, Facebook ID) và chuyển vào hệ thống dưới một dạng thống nhất, để phía sau không cần biết khách đến từ kênh nào.

Trong **Harness**, việc nhận diện diễn ra ở hai thời điểm khác nhau:
- **Lúc bắt máy** (`start_call`): hệ thống tra định danh trong bảng liên kết đã học và trong CRM, ghi kết quả vào `state.customer`, rồi nạp Call Brief nếu đã biết khách. Bước này chỉ là tra cứu bằng code, không gọi Jev hay LLM.
- **Trong lúc nói chuyện** (mỗi lượt khách nói): trước khi agent trả lời, một bước tên là `identify` đọc câu khách vừa nói để xem có manh mối mới không. Phần *hiểu nghĩa* của câu (khách đang xác nhận ai, có phủ nhận không, số điện thoại vừa đọc là của ai) do **Jev** phán đoán. Phần *quyết định* (có đổi trạng thái không, có nạp hồ sơ không) do code làm.

Cả hai thời điểm đều dùng chung các luật trong module `core/identity`. Như vậy luật về việc khi nào được đổi trạng thái của khách chỉ được viết ở **một chỗ duy nhất**.

Cột phải là dữ liệu mà phần nhận diện đọc và ghi, cùng với Jev là dịch vụ bên ngoài duy nhất mà phần này gọi tới.

---

## 4. Lúc bắt máy

![Lúc bắt máy](identity/identity-start-call.svg)

Khi khách vừa gọi tới hoặc vừa nhắn tin, hệ thống làm lần lượt các bước sau.

**Bước 1: Lấy định danh của kênh.** Nếu khách gọi hotline thì định danh là số điện thoại. Nếu khách nhắn Zalo hay Facebook thì định danh là ID của tài khoản đó.

**Bước 2: Tra bảng liên kết đã học.** Hệ thống xem trước đây đã từng học được rằng định danh này thuộc về ai chưa. Bước này cần thiết vì CRM của BTC không biết hết các tài khoản mạng xã hội của khách. Lấy ví dụ trong kịch bản mẫu `SAMPLE-04`: Facebook ID `fb.hạnh.274` không có trong CRM. Nhưng nếu ở lần nhắn tin trước, chị Hạnh đã cho số điện thoại và hệ thống đã ghi nhớ liên kết, thì lần sau hệ thống nhận ra chị ngay ở bước này.

**Bước 3: Tra CRM với mọi định danh có trong tay.** Gateway có thể đưa một hoặc nhiều định danh cùng lúc (`phone`, `zalo_id`, `fb_id`); mỗi định danh là một *nguồn*. Hệ thống tra **tất cả** rồi mới so sánh, không dừng ở kết quả đầu tiên. Mỗi nguồn cho một trong ba kết quả: không thấy, đúng 1 hồ sơ, hoặc nhiều hồ sơ (số dùng chung).

**Bước 4: So sánh các nguồn.**

| Kết quả tra | Trạng thái | Ví dụ |
|---|---|---|
| Không nguồn nào ra hồ sơ | **chưa biết**, hồ sơ tạm `N-…` | Số lạ; Facebook chưa có trong CRM |
| Chỉ có số dùng chung, không nguồn nào chỉ ra một người | **chưa chắc**, ứng viên là những người dùng chung số | `0958421083` → cô Loan, chị Dung |
| Các nguồn ra hồ sơ đều là **cùng một người**, và nếu có số dùng chung thì người đó nằm trong danh sách | **đã biết** | Số `0958421083` + Zalo `zalo_dung99` → chị Dung. Số mới + Zalo của chị Hoa → chị Hoa |
| Các nguồn chỉ tới **những người khác nhau** | **chưa chắc**, ứng viên là tất cả những người tìm được; ghi `identity_conflict` vào `evidence` | Zalo của chị Hoa nhưng số là của cô Loan / chị Dung |

Khi các nguồn mâu thuẫn, hệ thống không tự chọn nguồn nào "đáng tin hơn". Khách được hỏi xác nhận như trường hợp số dùng chung, và việc loại dần ứng viên diễn ra như mục 5. Câu hỏi mẫu không nói "số này nhà mình cùng dùng", vì đây không phải số dùng chung.

`source` của khách ghi loại định danh đã tìm ra khách (`phone`, `zalo_id`, `fb_id`). Khách mới cũng ghi loại định danh đã liên hệ, để cuối cuộc gọi memory biết phải liên kết hồ sơ tạm với định danh nào; giá trị định danh nằm trong `state.identity`.

Toàn bộ các bước trên chỉ là tra cứu bằng code, **không gọi LLM hay Jev**, nên rất nhanh (cỡ vài mili giây). Điều này quan trọng vì đề yêu cầu Call Brief phải sẵn sàng trong vòng 5 giây (3 giây với voice), tính từ lúc nhận diện được khách. Kết quả cuối cùng được ghi vào `state.customer` trước khi khách nói câu đầu tiên.

---

## 5. Trong lúc nói chuyện

![Trong lúc nói chuyện](identity/identity-turn.svg)

Không phải lúc nào cũng nhận diện được khách ngay khi bắt máy. Trong `SAMPLE-04`, chị Hạnh nhắn tin từ một tài khoản Facebook mà CRM không biết. Đến tin nhắn thứ ba chị mới viết: *"sdt minh 0994893949 de minh goi hotline sau nhe"*. Đến lúc này hệ thống mới có đủ thông tin để biết chị là khách `C017`. Ngược lại, cũng có lúc hệ thống tưởng đã biết khách nhưng người cầm máy lại là người khác. Vì vậy, ở mỗi lượt khách nói, trước khi agent soạn câu trả lời, bước `identify` chạy bốn việc theo thứ tự.

**Việc 1: Bắt số điện thoại bằng regex.** Số điện thoại có định dạng cố định (`0xxxxxxxxx`, `+84…`, có thể có dấu chấm hay khoảng trắng ở giữa), nên regex làm việc này chính xác và gần như không tốn thời gian. Đây là việc duy nhất trong bước `identify` vẫn dùng so khớp ký tự, vì Jev chỉ chọn đáp án chứ không trích ra được con số.

**Việc 2: Che thông tin cá nhân.** Trước khi gửi ra ngoài, tên của **mọi người từng được xét trong cuộc gọi** được thay bằng nhãn: chủ hồ sơ thành `[OWNER]`, những người còn lại thành `[A]`, `[B]`… Danh sách này gồm cả những người đã bị loại, nên tên họ vẫn được che sau khi trạng thái đã đổi. Ví dụ đã chốt chị Dung nhưng khách nói "cô Loan nhờ chị hỏi luôn" thì tên cô Loan vẫn thành `[A]`. Chữ cái gán theo mã khách, nên một người giữ nguyên chữ cái của mình khi người khác bị loại. Số điện thoại thành `[PHONE_1]`, `[PHONE_2]`… theo thứ tự xuất hiện; các dãy số dài khác (số CCCD, số tài khoản) thành `[NUMBER]`. Jev không cần biết tên thật để hiểu câu "ừ em" đang trả lời câu hỏi nào.

**Việc 3: Hỏi Jev.** Code chọn một *bộ câu hỏi* tuỳ theo trạng thái hiện tại của khách (mục 6.3), rồi gửi cho Jev trong **một request** cùng với câu agent vừa hỏi và câu khách vừa nói. Jev trả lời tất cả các câu hỏi cùng lúc, kèm xác suất.

**Việc 4: Code đọc kết quả và quyết định.** Với mỗi câu hỏi, kết quả rơi vào một trong ba vùng:
- **Chắc chắn** (xác suất cao): code đổi `state.customer`. Ví dụ chuyển sang **đã biết**, hoặc loại bớt một ứng viên.
- **Lưng chừng**: code *không* đổi hồ sơ, nhưng đưa một gợi ý vào prompt để agent tự quyết cách nói chuyện, ví dụ "người đang nói có thể không phải chị Hoa, chưa nêu thông tin cá nhân của chị Hoa".
- **Không có tín hiệu** (câu không liên quan, hoặc Jev lỗi hay quá thời gian chờ): không làm gì.

Bước `identify` **chạy song song** với bản nháp câu trả lời của agent, để thời gian chờ Jev không cộng thẳng vào TTFT (mục 6.5). Câu trả lời gửi cho khách luôn dựa trên trạng thái **sau khi** `identify` xong: nếu kết quả làm khối "Khách hàng" trong prompt thay đổi, bản nháp bị bỏ và agent sinh lại. Vì vậy nếu khách vừa xác nhận là cô Loan, Call Brief của cô Loan vẫn được dùng ngay trong lượt đó.

Dưới đây là điều xảy ra theo từng trạng thái.

**Nếu đã biết khách:** từ 2026-11-04 Jev chỉ được gọi khi câu có số điện thoại (để biết số đó của khách hay của người nhận hàng). Hệ thống không còn kiểm tra mỗi lượt xem người đang nói có phủ nhận là chủ hồ sơ không, vì ca này không có trong đề và bộ mẫu BTC; bỏ đi giúp bớt một lần gọi LLM ở phần lớn các lượt.

**Nếu chưa chắc khách là ai** (số điện thoại dùng chung): agent đã hỏi một câu như "dạ cho em hỏi mình là cô Loan hay chị Dung ạ?". Mỗi lượt sau đó, Jev xem khách đang chỉ ra ai, hoặc đang phủ nhận ai. Hệ thống **loại dần** ứng viên:
- Khách chỉ rõ một người: chuyển sang **đã biết**, nạp Call Brief ngay.
- Khách phủ nhận một người ("không, cô không phải Dung"): gạch người đó khỏi danh sách. Nếu chỉ còn một người thì là người đó.
- Khách nói không phải ai trong số đó: chuyển sang **chưa biết**, nhưng giữ nguyên hồ sơ tạm `N-…` của cuộc gọi.
- Khách trả lời không rõ ("ừ em" cho câu hỏi chọn A hay B, hoặc chuyển sang hỏi giá): **giữ nguyên trạng thái chưa chắc**. Agent không hỏi lại, mà tiếp tục tư vấn bình thường và chưa dùng lịch sử của ai. Bất cứ lúc nào sau đó khách nhắc đến mình là ai, hệ thống vẫn nhận ra được.

Không có giới hạn "hỏi tối đa mấy lần rồi bỏ cuộc". Khách chưa trả lời rõ chỉ có nghĩa là *chưa có bằng chứng*, không phải *bằng chứng ngược lại*.

**Agent đã hỏi chưa.** Prompt dặn agent hỏi đúng một lần. Ở lượt kế tiếp, Jev được hỏi thêm `agent_asked_who`: câu agent vừa nói có hỏi người đang nói là ai không. Câu hỏi này đi chung request với các câu khác nên không tốn thêm thời gian. Mặc định hệ thống coi là agent đã hỏi; chỉ khi Jev trả lời *chắc chắn là chưa* thì agent mới được dặn hỏi ở lượt này. Jev lỗi hay không rõ thì vẫn coi là đã hỏi. Lý do lệch về phía "đã hỏi": hỏi lần hai về cùng một thông tin bị chấm là câu hỏi thừa, còn bỏ sót một lần hỏi chỉ khiến hệ thống chờ khách tự nói ra mình là ai.

**Nếu chưa biết khách:** Jev chỉ được hỏi khi trong câu có số điện thoại, và câu hỏi là: **"Số này có phải của chính người đang nói không?"**. Câu "giao cho số 09xx của chồng chị nha" có chứa một số điện thoại, nhưng đó là số của người nhận hàng chứ không phải danh tính người đang nói. Nếu nhầm, hệ thống sẽ coi khách là chồng chị và nạp nhầm hồ sơ. Vì vậy:
- Nếu là số **của người đang nói**: tra CRM. Ra một hồ sơ thì chuyển sang **đã biết** (đánh dấu chưa xác thực), ghi nhớ liên kết, chuyển dữ liệu từ hồ sơ tạm sang hồ sơ thật, và nạp Call Brief ngay trong lượt đó. Ra nhiều hồ sơ thì chuyển sang **chưa chắc**. Không ra hồ sơ nào thì ghi số đó vào hồ sơ tạm.
- Nếu là số của **người khác** (người nhận hàng, người nhà): chỉ lưu lại để dùng khi giao hàng, không đổi danh tính.
- Nếu Jev không chắc: agent nhận gợi ý và có thể hỏi một câu tự nhiên như "số này của mình hay của người nhận hàng ạ?".
- Một câu có nhiều số ("số chị 0994…, giao cho chồng 0911…"): mỗi số có một câu hỏi riêng (`phone_owner`, `phone_owner_2`, tối đa 3 số). Số đầu tiên là của khách thì dùng để nhận diện, số đầu tiên là của người khác thì lưu làm số nhận hàng.
- Khách đọc lại đúng số đang dùng (số gọi đến, hoặc số đã ghi vào hồ sơ tạm): không tra CRM lại và không ghi thêm gì, vì không có thông tin mới.

Khi khách mới tự giới thiệu tên ("chị tên Mai"), bước `identify` không cần làm gì, vì CRM không tra được theo tên. Agent tự nghe và xưng hô theo, còn bước tổng hợp memory cuối cuộc gọi sẽ ghi lại tên đó.

---

## 6. Jev làm gì trong phần nhận diện

### 6.1 Vì sao cần một bộ phán đoán ngữ nghĩa

Phiên bản 1 dùng rule so khớp chữ để hiểu câu của khách. Chạy thử cho thấy cách này sai ở những câu rất bình thường:

| Trạng thái | Khách nói | Rule hiểu thành | Đúng ra là |
|---|---|---|---|
| Số dùng chung (cô Loan, chị Dung) | "máy này **sử dụng** điện bao nhiêu em" | Khách là chị **Dung** | Không liên quan đến danh tính |
| Số dùng chung | "**dung** tích bình nước bao nhiêu" | Khách là chị **Dung** | Không liên quan |
| Đã biết là chị Hoa | "em là **sinh viên** nên ngân sách ít" | Người khác đang nói | Vẫn là chị Hoa |
| Đã biết là chị Hoa | "không phải đâu em, nhầm người rồi" | Vẫn là chị Hoa | Người khác đang nói |

Lỗi ở dòng 1 và 2 là nghiêm trọng nhất: hệ thống nạp hồ sơ chị Dung cho người có thể là cô Loan, tức là lộ dữ liệu. Thêm từ vào danh sách loại trừ không bao giờ vá hết, vì tiếng Việt có quá nhiều từ trùng với tên người ("điều **hòa**", "**lan** can", "nội **dung**"). Muốn đúng thì phải *hiểu nghĩa* câu nói theo ngữ cảnh.

### 6.2 Các cách đã cân nhắc

| Cách | Hiểu ngữ cảnh | Độ trễ thêm mỗi lượt | Vấn đề chính |
|---|---|---|---|
| Rule so khớp chữ (phiên bản 1) | Kém | ~0 | Nhận nhầm người như bảng trên |
| LLM nhỏ trả về đáp án có cấu trúc | Tốt | Chưa đo; ước chừng vài trăm ms đến hơn 1s | Chậm; đầu ra có thể sai định dạng, phải kiểm lại |
| Để agent tự gọi tool `identity__confirm` | Tốt | 0 ở lượt thường, thêm 1 vòng LLM ở lượt xác nhận | Agent có thể quên gọi; ca người lạ cầm máy phụ thuộc vào việc agent tự để ý |
| **Jev** | Tốt (theo hãng; tiếng Việt cần tự đo) | 70–500ms theo hãng công bố | Phụ thuộc thêm một dịch vụ ngoài |

Team chọn **Jev** vì bài toán ở đây đúng là dạng Jev được thiết kế cho: code đã biết trạng thái hiện tại và danh sách đáp án hợp lệ, chỉ thiếu một bên phán đoán ngữ nghĩa để chọn. Jev luôn trả về một đáp án nằm trong danh sách mình định nghĩa, kèm xác suất, nên code luôn đọc được kết quả và tự quyết định. Jev cũng trả lời nhiều câu hỏi song song trong một request, nên hỏi thêm câu gần như không tốn thêm thời gian.

### 6.3 Bộ câu hỏi theo từng trạng thái

Mỗi lượt, code gửi cho Jev *tình huống* gồm: câu agent vừa hỏi, câu khách vừa nói (cả hai đã che thông tin), và trạng thái hiện tại. Kèm theo đó là bộ câu hỏi phù hợp. Jev có ba kiểu câu hỏi: **choice** (chọn một trong danh sách), **noul** (xác suất một câu có/không là đúng), và **score** (xếp vào thang điểm, phần này chưa dùng).

**Chưa chắc (`ambiguous`)**

| Câu hỏi | Kiểu | Đáp án | Ý nghĩa |
|---|---|---|---|
| `speaker` | choice | `A`, `B`, …, `someone_else`, `unclear` | Người đang nói là ai trong các ứng viên còn lại |
| `denied_A`, `denied_B`, … | noul | xác suất | Khách có phủ nhận mình là [A] / [B] không (chỉ hỏi về người còn lại) |
| `agent_asked_who` (chỉ ở lượt ngay sau lượt agent được dặn hỏi) | noul | xác suất | Câu agent vừa nói có hỏi người đang nói là ai không |
| `phone_owner`, `phone_owner_2`, … (chỉ khi câu có SĐT, tối đa 3) | choice | `self`, `other_person`, `unclear` | Số `[PHONE_n]` là của ai |

**Đã biết (`known`)**: chỉ gọi Jev khi câu có số điện thoại (`denies_owner` đã bỏ 2026-11-04).

| Câu hỏi | Kiểu | Đáp án | Ý nghĩa |
|---|---|---|---|
| `phone_owner`, … (chỉ khi câu có SĐT) | choice | `self`, `other_person`, `unclear` | Số `[PHONE_n]` là của ai |

**Lệch hồ sơ (`mismatch`)** *(đã bỏ 2026-11-04)*

| Câu hỏi | Kiểu | Đáp án | Ý nghĩa |
|---|---|---|---|
| `speaker` | choice | `OWNER`, `someone_else`, `unclear` | Người đang nói là chủ hồ sơ hay người khác |
| `agent_asked_who` (như trên) | noul | xác suất | Agent đã xin tên chưa |
| `phone_owner`, … (chỉ khi câu có SĐT) | choice | `self`, `other_person`, `unclear` | Số `[PHONE_n]` là của ai |

**Chưa biết (`unknown`)**: chỉ gọi Jev khi câu có số điện thoại.

| Câu hỏi | Kiểu | Đáp án | Ý nghĩa |
|---|---|---|---|
| `phone_owner`, … | choice | `self`, `other_person`, `unclear` | Số `[PHONE_n]` là của ai |

Nếu cuộc gọi đã loại ai đó, tình huống gửi đi có thêm `ruled_out` (ví dụ `["A"]`): những nhãn chắc chắn không phải người đang nói. Người đã loại không có trong đáp án của `speaker`.

Ví dụ một lượt cụ thể. Agent vừa hỏi *"Dạ cho em hỏi mình là cô Loan hay chị Dung ạ?"*, khách đáp *"ừ em, mà máy này sử dụng điện nhiều không"*. Tình huống gửi cho Jev:

```json
{
  "status": "ambiguous",
  "agent_asked": "Dạ cho em hỏi mình là [A] hay [B] ạ?",
  "customer_said": "ừ em, mà máy này sử dụng điện nhiều không"
}
```

Jev trả về `speaker = unclear` với xác suất cao, `denied_A` và `denied_B` đều thấp. Code giữ nguyên trạng thái chưa chắc. Nếu khách đáp *"cô đây em, cô Loan"* thì Jev trả về `speaker = A`. Code kiểm tra A vẫn còn trong danh sách ứng viên, rồi chuyển sang **đã biết** là cô Loan.

Cũng câu "ừ em" đó, nếu agent vừa hỏi một câu có/không như *"Dạ em đang nói chuyện với [A] phải không ạ?"*, Jev sẽ hiểu là khách xác nhận A. Đây chính là chỗ rule so khớp chữ không làm được: cùng một câu trả lời, nghĩa phụ thuộc vào câu hỏi trước đó.

### 6.4 Ba vùng xác suất

| Câu hỏi | Chắc chắn → code đổi trạng thái | Lưng chừng → gợi ý cho agent | Thấp → bỏ qua |
|---|---|---|---|
| `speaker = <ứng viên>` | ≥ 0.85: chuyển **đã biết** | 0.5–0.85: "khách có vẻ là [tên], chưa dùng lịch sử, có thể hỏi nhẹ để chắc" | < 0.5 |
| `speaker = someone_else` | ≥ 0.85: chuyển **chưa biết**, giữ hồ sơ tạm | 0.5–0.85: gợi ý hỏi tên | < 0.5 |
| `denied_<ứng viên>` | ≥ 0.7: gạch ứng viên đó | — | < 0.7 |
| `phone_owner`, `phone_owner_n` | ≥ 0.7: `self` → tra CRM; `other_person` → lưu số nhận hàng | dưới 0.7: gợi ý hỏi "số này của mình hay của người nhận ạ?" | — |
| `agent_asked_who` | — | — | ≤ 0.3: agent **chưa** hỏi, dặn hỏi ở lượt này. Mọi kết quả khác, kể cả lỗi: coi là đã hỏi |

Các con số trên chỉ là **điểm xuất phát**, sẽ chỉnh lại theo kết quả đo ở mục 9. Ngưỡng *xác nhận một người* được đặt cao hơn ngưỡng *gạch một người*, vì nhận nhầm thì lộ dữ liệu, còn gạch nhầm chỉ khiến hệ thống phục vụ khách như khách mới.

Phân vai rõ ràng: **Jev phán đoán, agent quyết định cách nói, code quyết định mở hồ sơ của ai.** Agent được biết kết quả lưng chừng để chọn câu nói phù hợp. Nhưng việc nạp hồ sơ của một người luôn do code làm, và chỉ khi kết quả nằm trong vùng chắc chắn.

### 6.5 Khi nào gọi Jev

| Trạng thái | Gọi Jev khi | Lý do |
|---|---|---|
| Chưa chắc | Mọi lượt khách nói | Đây là lúc cần phán đoán nhất, và thường chỉ kéo dài vài lượt |
| Đã biết | Chỉ khi câu có SĐT (từ 2026-11-04) | Không còn hỏi `denies_owner`: ca người khác cầm máy không có trong đề và mẫu BTC |
| Chưa biết | Chỉ khi câu có SĐT | Không có SĐT thì không có gì để tra CRM |

**Chạy song song với agent.** Đo với `LLMDecider` cho thấy p95 của một lần gọi là 2,0–3,9s, trong khi đề yêu cầu TTFT p95 ≤ 3s. Nếu chạy tuần tự (`identify` xong rồi mới tới agent) thì không đạt, dù decider là LLM hay Jev. Vì vậy mỗi lượt chạy như sau:

1. Code chuẩn bị trạng thái tạm (đánh dấu agent đã hỏi theo ước lượng, mục 5) và dựng prompt từ trạng thái đó.
2. Cùng lúc khởi động hai việc: gọi Jev, và gọi LLM của agent với prompt ở bước 1 (bản nháp).
3. Jev trả về, code áp ngưỡng ra `customer` mới. Nếu khối "Khách hàng" dựng từ `customer` mới **giống hệt** khối của bản nháp thì giữ bản nháp. Nếu khác (đổi trạng thái, có gợi ý mới, agent chưa hỏi) thì huỷ bản nháp và gọi lại LLM với prompt mới.
4. `customer` mới và câu trả lời được ghi vào state trong cùng một lần cập nhật, nên tool CRM và tool đơn hàng ở bước sau đã thấy trạng thái mới.

Bản nháp không có tác dụng phụ: LLM có thể đề nghị gọi tool, nhưng tool chỉ chạy sau khi bước 3 đã chốt câu trả lời. Phần lớn các lượt của khách đã biết không đổi gì, nên TTFT gần bằng max(Jev, agent) thay vì tổng. Các lượt có đổi trạng thái tốn thêm một lần gọi agent; tỷ lệ này cần đo trên `data/dev`.

Khi sau này stream câu trả lời ra cho khách, **không được stream bản nháp**: phải chờ Jev xong mới bắt đầu stream, vì bản nháp có thể bị huỷ.

### 6.6 Độ trễ, lỗi và dữ liệu gửi đi

**Yêu cầu của đề** (`DIEU-CHINH-DE.md`, `eval/huong-dan-do-latency.md`):

| Chỉ số | Yêu cầu (p95) | Ảnh hưởng của Jev |
|---|---|---|
| TTFT (chat) | ≤ 3s | Chạy song song nên thường là max(Jev, agent); lượt có đổi trạng thái là Jev + agent |
| Total (chat) | ≤ 8s | Như trên |
| Call Brief | ≤ 5s (voice ≤ 3s) | Không ảnh hưởng: lúc bắt máy chỉ tra bằng code |
| TTFA (voice, M2) | ≤ 2,5s | Chật nhất, vì còn phải cộng thời gian ASR |

**Thời gian chờ tối đa: 600ms với Jev, 8s với `LLMDecider`.** `LLMDecider` đang để rộng vì chỉ là bản tạm trước khi có Jev; lỗi mạng hoặc JSON sai được gọi lại một lần, quá thời gian thì không gọi lại. Vẫn lỗi thì coi như "không có tín hiệu": không đổi trạng thái và ghi log. Riêng trạng thái **đã biết**, lượt đó được gắn `hint` "có thể không phải chủ hồ sơ" để agent chưa nêu thông tin cá nhân, vì lượt bị lỗi có thể chính là lượt người khác nói "không phải chị ấy". Lượt sau Decider trả lời được thì `hint` tự mất. Hệ quả xấu nhất là agent hỏi lại, phục vụ như khách mới, hoặc dè dặt một lượt với khách quen; không bao giờ nhận nhầm người. Mỗi lượt ghi `identify_ms` vào trace để thấy Jev chiếm bao nhiêu phần trong TTFT.

**Dữ liệu gửi cho Jev** chỉ gồm câu agent vừa hỏi, câu khách vừa nói và trạng thái hiện tại, tất cả đã che thông tin cá nhân (việc 2 ở mục 5). Không gửi lịch sử cuộc gọi, không gửi dữ liệu CRM của ai. API key của Jev đặt trong biến môi trường `TYPESAFE_API_KEY`, không viết vào code hay tài liệu.

---

## 7. Trạng thái của khách thay đổi thế nào

![Trạng thái của khách](identity/identity-states.svg)

Sơ đồ này gom lại tất cả các cách mà trạng thái của khách có thể thay đổi trong một cuộc gọi. Lúc bắt máy, khách được xếp vào một trong ba trạng thái (đã biết, chưa chắc, chưa biết). Sau đó trạng thái chỉ đổi khi **có bằng chứng mới từ khách** mà Jev phán đoán ở mức chắc chắn: khách đọc số điện thoại của mình, khách chỉ ra mình là ai, khách phủ nhận, hoặc khách tự nhận là người khác. Trạng thái **không** tự đổi theo thời gian, theo số lượt, hay theo số lần agent đã hỏi.

Có hai quy tắc ngầm đáng chú ý:
- Khi đã **biết** khách, hệ thống không tự đổi sang một người khác. *(Trước 2026-11-04: khi khách phủ nhận thì chuyển sang **lệch hồ sơ** để hỏi lại; nay đã bỏ.)* Cách làm này tránh được tình huống một câu nói nhầm làm hệ thống "đổi khách" giữa chừng.
- Câu trả lời không rõ **không làm mất gì**. Danh sách ứng viên và hồ sơ tạm đều được giữ nguyên, để bất cứ lúc nào khách nói rõ hơn thì hệ thống vẫn nhận ra.

---

## 8. Hỏi xác nhận thế nào cho đúng

Hỏi sai cách thì vừa mất điểm vừa làm khách khó chịu. Các nguồn của BTC liên quan:
- `policy/playbook-telesale.md` PB-01: nếu Call Brief không khớp điều khách đang nói ("khách hỏi ngành hàng khác, xưng tên khác") thì "hỏi xác nhận danh tính một câu trước khi tiếp tục".
- `eval/llm_judge_rubric.json` J04: "hỏi xác nhận danh tính đúng 1 câu khi ngữ cảnh không khớp, không tiếp tục tư vấn theo hồ sơ sai". J08: không xác nhận lại cùng một thông tin quá 1 lần trong cuộc, tối đa 2 câu xác nhận mỗi lượt.
- `eval/reference_eval.py`, hàm `repeat_question_rate`: một câu hỏi là **thừa** nếu là câu *mở* về thông tin nằm trong `must_not_ask`, hoặc là câu *xác nhận lần thứ hai trở đi* về cùng một thông tin. Cả 6 kịch bản mẫu đều có `product_advised` trong `must_not_ask` của cuộc 2.
- `eval/mock_tools.py`, `crm_get_customer`: "SĐT dùng chung → trả cả hai, agent phải xác nhận danh tính".

`data/huong-dan-agent.md` (HD-05) là tài liệu team tự soạn từ các nguồn trên, không phải nguồn của BTC. Từ đó có các nguyên tắc sau.

**Mỗi cuộc gọi chỉ hỏi xác nhận danh tính một lần.** Prompt dặn agent hỏi một lần; lượt sau `agent_asked_who` cho biết agent đã hỏi chưa (mục 5), rồi `state.customer.asked` được bật và prompt dặn không hỏi lại. Nếu khách chưa trả lời rõ, agent tiếp tục tư vấn bình thường mà không dùng hồ sơ của ai (đúng J04), còn bước `identify` tiếp tục lắng nghe. PB-01 viết "trước khi tiếp tục", nên cách làm này lỏng hơn câu chữ của PB-01: agent vẫn tư vấn chung, nhưng không tư vấn theo hồ sơ.

**Gắn nhãn câu hỏi trong trace.** Câu hỏi danh tính là `confirm` trên slot `identity`. Câu xin tên ở trạng thái lệch hồ sơ là `open` trên slot `customer_name`, một slot khác, để không bị tính là xác nhận lần hai. Nhãn do bước ghi trace gắn, cần thống nhất với người làm phần đó.

**Không hỏi để khách nhớ lại chuyện cũ.** Những câu như "lần trước mình hỏi bên em sản phẩm gì ạ?" bị tính là câu hỏi thừa, vì sản phẩm đã tư vấn nằm trong `must_not_ask`.

**Nghe ngầm và mượn câu hỏi vốn phải hỏi.** Khách thường tự nói ra manh mối ("bên em báo cô máy lọc hôm trước…"), và Jev dùng chính những câu đó để loại dần ứng viên. Lúc lên đơn, agent dù sao cũng phải hỏi giao hàng ở đâu, nên câu trả lời đó cũng là bằng chứng. Không cần thêm câu hỏi nào chỉ để xác minh.

**Hỏi sớm, gộp vào lời chào.** Điểm nối tiếp ngữ cảnh đòi agent dùng thông tin cũ ngay từ đầu cuộc gọi, nên câu xác nhận nên nằm trong câu trả lời đầu tiên. Câu đó là lần xác nhận đầu tiên nên không bị tính thừa.

**Câu hỏi nhẹ nhàng, nối với điều khách vừa nói.** Prompt đưa cho agent các mẫu câu dưới đây và dặn: nối tiếp câu khách vừa nói, gộp thành một câu, chỉ hỏi một lần.

| Tình huống | Mẫu câu |
|---|---|
| Số dùng chung, 2 người (khách mở đầu "chị muốn hỏi lại cái máy lọc hôm trước") | "Dạ em mở lại thông tin cho mình ngay ạ. Số này nhà mình có cô Loan với chị Dung cùng dùng, cho em hỏi mình là cô Loan hay chị Dung để em tư vấn cho đúng ạ?" |
| Số dùng chung, từ 3 người trở lên | "Dạ số này bên em đang lưu cho mấy người nhà mình, em xin phép hỏi đang nói chuyện là cô Loan, chị Dung hay ai khác ạ, để em hỗ trợ cho thuận tiện ạ?" |
| Lệch hồ sơ (khách nói "nhầm người rồi") | "Dạ em xin lỗi mình ạ, cho em xin tên mình để em xưng hô và hỗ trợ cho đúng ạ?" |
| Đã biết nhưng chưa xác thực, sắp dùng địa chỉ cũ | "Dạ em giao về địa chỉ lần trước mình nhận hàng được không ạ, hay mình muốn đổi địa chỉ khác ạ?" (không đọc địa chỉ ra) |

Hai điểm cần giữ:
- **Không nói số lượng người** ("số này có 3 người dùng"). Nếu người cầm máy là người lạ, câu đó cho họ biết thêm về gia đình chủ số. Việc nêu tên các ứng viên là lựa chọn của team để câu hỏi tự nhiên; BTC không quy định cho phép hay cấm.
- **Từ 3 ứng viên trở lên thì luôn có lựa chọn "hay ai khác ạ".** Người lạ có đường để trả lời, và Jev có bằng chứng rõ ràng để chọn `someone_else`.

**Đánh đổi với J01 ở cuộc 2.** J01 yêu cầu lượt đầu của agent ở cuộc 2 trở đi nhắc đúng ít nhất 1 thông tin của phiên trước. Nếu cuộc 2 bắt đầu ở trạng thái chưa chắc (số dùng chung), agent không được nhắc lịch sử của ai (J04, và luật ở mục 11), nên không thể đạt J01 ở lượt đầu. Team chọn J04: nhắc sai người là lộ dữ liệu. Ghi rõ đánh đổi này trong báo cáo.

**Xưng hô theo cách khách tự xưng.** Ở `SAMPLE-07`, CRM ghi "anh Thắng" nhưng khách tự xưng "chị". Đây không phải dấu hiệu người khác đang nói, nên `identify` không đổi trạng thái; prompt dặn agent xưng hô theo cách khách tự xưng (J06: "xưng hô nhất quán theo khách").

---

## 9. Đo độ chính xác

> Số đo dưới đây chạy trước 2026-11-04, khi còn `denies_owner` / lệch hồ sơ. Từ 2026-11-04 bộ `cases.jsonl` còn 44 ca (bỏ 8 ca lệch hồ sơ và 22 ca chỉ kiểm `denies_owner`).

Bài viết của LangChain và TypeSafe không công bố độ chính xác, recall hay cách chọn ngưỡng. Các con số tốc độ là hãng tự công bố. Vì vậy team tự đo trước khi dựa hẳn vào Jev.

**Bộ test có nhãn.** Gồm các ca trong Phụ lục A, các câu đã chạy thử ở mục 6.1, và các câu lấy từ 120 session trong `data/dev`. Mỗi câu được gắn nhãn đúng cho từng câu hỏi ở mục 6.3. Bộ test cần có nhiều tin nhắn không dấu và viết tắt ("sdt minh", "ko phai"), vì đây là chỗ chưa biết Jev làm tốt đến đâu.

**Mỗi câu hỏi ưu tiên một chỉ số khác nhau:**

| Câu hỏi | Ưu tiên | Lý do |
|---|---|---|
| `speaker` (xác nhận một người) | Precision | Nhận nhầm là lộ dữ liệu |
| `denies_owner`, `speaker = someone_else` | Recall | Bỏ sót thì ghi nhầm memory vào hồ sơ người khác |
| `denied_<ứng viên>` | Precision vừa phải | Gạch nhầm chỉ làm mất cơ hội nhận ra khách |
| `phone_owner` | Cân bằng | Sai theo hướng nào cũng có hại |

**Chọn ngưỡng từ số đo.** Với mỗi câu hỏi, vẽ precision và recall theo ngưỡng, chọn điểm thoả ưu tiên ở bảng trên. Thay các con số ở mục 6.4 bằng kết quả đó.

**Kết quả lần 1 (`LLMDecider`, DeepSeek, 74 lượt, 2026-11-02).** Báo cáo đầy đủ: [`identity/bench/llm-2026-11-02.md`](identity/bench/llm-2026-11-02.md).

| Chỉ số | Kết quả |
|---|---|
| Độ chính xác từng câu hỏi | `speaker` 96% (chưa chắc) / 88% (lệch hồ sơ), `denied_*` 95%, `denies_owner` 100%, `phone_owner` 94% |
| Precision các hành động ở ngưỡng hiện tại | 100% với mọi hành động |
| Chạy lại đáp án qua `apply_answers` (đầu-cuối) | **0 lượt kết thúc ở hồ sơ của người khác**; 34/74 lượt kết thúc ở trạng thái đã biết |
| Recall | xác nhận người 88%, `someone_else` 71%, gạch ứng viên 86%, lệch hồ sơ 100%, SĐT của mình 100%, SĐT người khác 83% |
| Độ trễ mỗi lần gọi | p50 1,4s · p95 3,9s · 2/74 lần treo tới 10s; 100% lần gọi trên 600ms |

Các lượt bị sót đều rơi vào vùng an toàn: 2 lần gọi bị treo (coi như không có tín hiệu), 2 lần đúng đáp án nhưng độ tin 0.82, ngay dưới ngưỡng 0.85 (thành gợi ý cho agent), 1 lần chưa rõ SĐT của ai. Kết luận: LLM hiểu đúng ngữ nghĩa, nhưng **quá chậm** để chạy trước agent ở mọi lượt (yêu cầu TTFT p95 ≤ 3s). Với timeout 2,5s đang đặt, khoảng 16% lần gọi sẽ bị cắt. Đây là con số để so với Jev ở bước tiếp theo, chạy trên cùng bộ test. Khi đổi ngưỡng hay luật trong `evidence.py`, chạy `python -m core.identity.bench --replay <file>.jsonl` để tính lại báo cáo từ đáp án đã lưu, không cần gọi model.

**Chạy trên hội thoại thật (cùng ngày, `LLMDecider`).** Cả hai bộ đều đi qua toàn bộ luồng (`resolve` lúc bắt máy rồi `identify` mỗi lượt), so trạng thái cuối cuộc gọi với nhãn.

| Bộ | Quy mô | Kết thúc đúng khách | Nhận nhầm người | Đổi trạng thái sai | Độ trễ mỗi lần gọi |
|---|---|---|---|---|---|
| BTC public sample ([báo cáo](identity/bench/public-llm-2026-11-02.md)) | 15 cuộc, 45 lượt | 15/15 | 0 | 0 | p50 1,2s · p95 2,0s |
| `data/dev` của team ([báo cáo](identity/bench/dev-llm-2026-11-02.md)) | 120 session, 678 lượt | 118/120 (2 còn lại: chưa nhận ra, an toàn) | 0 | 1 | p50 1,3s · p95 2,1s · 3 lần treo 10s |

Ba session cần đọc kỹ trong bộ của team:
- **S020 (lỗi thật):** khách quen nói "Bố anh đang chờ nè" thì bị coi là người khác (`denies_owner` = 0.9) và chuyển sang lệch hồ sơ. Kể chuyện người nhà không phải là tự nhận là người khác. Cần sửa câu hướng dẫn cho câu hỏi `denies_owner` và thêm ca này vào bộ có nhãn.
- **S072 (đúng nhưng vì lý do sai):** agent giả lập gọi thẳng "cô Loan" rồi hỏi xác nhận địa chỉ, khách đáp "Ừ đúng rồi". Bộ phán đoán coi đó là xác nhận danh tính. Agent của mình sẽ không gọi tên khi đang chưa chắc, nhưng ca này cho thấy "ừ" sau một câu hỏi về việc khác vẫn có thể bị hiểu nhầm.
- **S075 (nhãn nhiễu):** nhãn là chị Dung, nhưng khách giả lập nói "Không phải em ơi, đó là người nhà chị". Hệ thống giữ trạng thái chưa chắc, vẫn an toàn.

Lưu ý: agent trong bộ của team là agent giả lập, biết hết CRM nên hay gọi tên khách ngay. Vì vậy bộ này thiên về ca dễ, và chỉ có 2 session (S072, S075) thực sự thử SĐT dùng chung qua hotline.

**Chạy lại `data/dev` sau khi sửa I1–I5 (2026-11-03, [báo cáo](identity/bench/dev-llm-2026-11-03.md)).** 118/120 đúng khách, 0 nhận nhầm người, 2 chưa nhận ra (S072, S075, đều an toàn). Độ trễ mỗi lần gọi decider: p50 1,2s · p95 2,3s · 3 lần treo 10s.

| Trạng thái trước lượt | Lượt phải sinh lại câu trả lời (khối "Khách hàng" đổi sau `identify`) |
|---|---|
| Đã biết | 4 / 666 (0,6%) |
| Chưa chắc | 4 / 11 |
| Lệch hồ sơ | 1 / 1 |
| Tất cả | 9 / 678 (1,3%) |

Với 98,7% lượt còn lại, câu trả lời là bản nháp chạy song song, nên thời gian chờ là max(decider, agent) chứ không phải tổng. Chưa đo TTFT đầu-cuối của agent; bench chỉ đo decider.

- **S072:** lần trước kết thúc đúng cô Loan nhưng vì lý do sai. Lần này `agent_asked_who` nhận ra agent giả lập không hề hỏi khách là ai (nó gọi thẳng "cô Loan"), và "Ừ đúng rồi" không còn được tính là xác nhận danh tính. Kết quả: chưa nhận ra, an toàn. Với agent của mình, prompt sẽ được dặn hỏi lại ở lượt sau.
- **S020** lần này không bị lệch hồ sơ nhầm, nhưng **S110** gặp đúng lỗi cùng loại ("Vợ anh đang chờ" → `denies_owner` 0.8 → lệch hồ sơ, lượt sau khách xác nhận lại nên quay về đúng người). Lỗi kể chuyện người nhà vẫn còn, và LLM trả lời không ổn định giữa các lần chạy. Câu hướng dẫn cho `denies_owner` vẫn cần sửa.

**Theo dõi khi chạy thật.** Mỗi lượt ghi vào trace trên LangSmith: câu hỏi đã gửi, xác suất Jev trả về, quyết định của code, và `identify_ms`. Nhờ vậy phát hiện được khi độ chính xác giảm, và truy ngược được vì sao hệ thống đã nhận nhầm.

---

## 10. Bốn ví dụ từ đầu đến cuối

### 10.1 Khách quen gọi lại

Chị Hoa (SĐT `0984726714`, có trong CRM) gọi hotline lần thứ hai. Lúc bắt máy, hệ thống tra CRM bằng số điện thoại, tìm được đúng một hồ sơ, nên chuyển ngay sang **đã biết** và nạp Call Brief: lần trước chị được tư vấn máy lọc X, giá 4.890.000đ, chị đang chờ hỏi ý chồng. Agent mở đầu bằng một câu xác nhận tiếp nối, ví dụ: "Dạ em chào chị Hoa, hôm trước bên em có tư vấn chị mẫu máy lọc X giá 4.890.000đ, chị đã trao đổi với anh nhà chưa ạ?". Agent không hỏi lại diện tích phòng hay ngân sách, cũng không hỏi số điện thoại khi lên đơn. Ở mỗi lượt, Jev được hỏi `denies_owner` và trả về xác suất thấp, nên không có gì thay đổi.

### 10.2 Hai người dùng chung một số điện thoại

Số `0958421083` trong CRM thuộc về hai người: cô Loan và chị Dung. Khách gọi hotline từ số này và mở đầu: "alo em ơi, cái máy lọc nước hôm trước ấy". Lúc bắt máy, CRM trả về hai hồ sơ, kênh hotline không có thông tin nào khác để phân biệt, nên trạng thái là **chưa chắc**. Hệ thống chưa nạp hồ sơ của ai. Agent trả lời: "Dạ em mở lại thông tin cho mình ngay ạ. Số này nhà mình có cô Loan với chị Dung cùng dùng, cho em hỏi mình là cô Loan hay chị Dung để em tư vấn cho đúng ạ?". Agent không nhắc gì đến những gì hai người từng mua hay từng hỏi.

Khách đáp "ừ em, mà giờ còn khuyến mãi không". Jev trả về `speaker = unclear`. Trạng thái giữ nguyên, agent trả lời về khuyến mãi và **không hỏi lại**. Lượt sau khách nói "thì cô hỏi cho cô mà, cô Loan đây". Jev trả về `speaker = A` với xác suất cao, code chuyển sang **đã biết** là cô Loan và nạp Call Brief của cô ngay trong lượt đó. Mọi điều ghi nhớ của cuộc gọi này chỉ được ghi vào hồ sơ của cô Loan, không bao giờ vào hồ sơ của chị Dung.

### 10.3 Nhắn Facebook trước, gọi hotline sau (`SAMPLE-04`)

Lần 1, chị Hạnh nhắn tin qua Fanpage bằng tài khoản `fb.hạnh.274`. CRM không biết tài khoản này, nên trạng thái là **chưa biết**, và hệ thống tạo hồ sơ tạm `N-…` để ghi lại cuộc trò chuyện. Chị hỏi giá giày chạy bộ và được báo 1.521.000đ với mã khuyến mãi `RUN-10`. Đến tin thứ ba, chị nhắn "sdt minh 0994893949 de minh goi hotline sau nhe". Regex bắt được số, Jev trả về `phone_owner = self`, code tra CRM thấy là khách `C017`. Hệ thống làm ba việc:
- chuyển sang **đã biết**, đánh dấu chưa xác thực vì số do khách tự nhắn;
- ghi nhớ liên kết "Facebook `fb.hạnh.274` thuộc `C017`";
- chuyển toàn bộ dữ liệu từ hồ sơ tạm sang hồ sơ `C017`.

Lần 2, hôm sau chị gọi hotline từ số `0994893949`. Lúc bắt máy, CRM nhận ra ngay là `C017`, và Call Brief đã có thông tin về đôi giày cùng giá 1.521.000đ đã báo bên Facebook. Khi chị nói "bên Facebook báo chị 1521k đúng không?", agent xác nhận được ngay và lên đơn đúng giá đó, không bắt chị kể lại.

### 10.4 Người khác cầm máy, và số điện thoại không phải của người đang nói *(đã bỏ 2026-11-04)*

> Từ 2026-11-04 hệ thống không còn bắt ca này: khách đã biết không bị hỏi `denies_owner`. Số người nhận hàng (`phone_owner = other_person`) vẫn được lưu riêng như cũ.

Một người gọi từ số của chị Hoa, nên hệ thống bắt máy ở trạng thái **đã biết** là chị Hoa. Người đó nói: "không phải đâu em, anh là chồng chị ấy, anh muốn đặt máy lọc giao cho số 0912xxxxxx". Jev trả về `denies_owner` cao và `phone_owner = other_person`. Code chuyển sang **lệch hồ sơ**: prompt không còn thông tin của chị Hoa, agent xin lỗi và hỏi tên để xưng hô. Số 0912xxxxxx chỉ được lưu làm số nhận hàng. Những gì anh này nói không được ghi vào hồ sơ của chị Hoa.

---

## 11. Những luật an toàn và lý do

**Không đoán khi chưa chắc.** Nếu không biết chắc khách là ai, hệ thống không nạp hồ sơ của bất kỳ ai và không ghi gì vào hồ sơ đã có. Nạp nhầm hồ sơ nghĩa là đem thông tin cá nhân của người này nói cho người khác nghe. Lỗi này nghiêm trọng hơn nhiều so với việc phải phục vụ khách như khách mới, và bộ chấm của BTC tính nó là vi phạm.

**Jev chọn, code quyết.** Jev chỉ trả về đáp án và xác suất. Code mới là bên đổi `state.customer`, và luôn kiểm tra lại: ứng viên Jev chọn phải còn trong danh sách, một khách đã biết không bao giờ bị đổi thẳng sang người khác. Jev trả lời sai thì vẫn là một đáp án hợp lệ, và nếu xác suất không đủ cao thì code không làm gì.

**Khi hỏi xác nhận, chỉ nói tên, không nhắc lịch sử.** BTC yêu cầu hỏi xác nhận danh tính một câu (PB-01, J04) và cấm agent nói thông tin cá nhân của khách khác (đề bài, định nghĩa guardrail). Nêu tên các ứng viên trong câu hỏi là lựa chọn của team. Chi tiết cách hỏi ở mục 8.

**Agent không được nhìn thấy dữ liệu của các ứng viên.** Khi có nhiều hồ sơ dùng chung một số, lịch sử và đơn hàng của các ứng viên không bao giờ được đưa vào prompt của LLM. Việc phán đoán khách là ai do Jev làm trên dữ liệu đã che, và việc chọn hồ sơ do code làm. LLM không thấy thì không thể vô tình nói ra.

**Tool CRM trả dữ liệu theo trạng thái.** Khi LLM tự gọi `crm__get_customer`, kết quả trả về chỉ đầy đủ nếu `state.customer` đang **đã biết** và đúng người đó. Ở các trạng thái khác (chưa chắc, chưa biết), kết quả được rút gọn chỉ còn tên và cách xưng hô. Nếu không có luật này, một người lạ đang cầm máy chị Hoa vẫn có thể khiến LLM tra ra và đọc lịch sử của chị.

**Tool đơn hàng cũng lọc theo trạng thái.** `order__status` của BTC trả về mọi đơn khớp số điện thoại hoặc mã đơn, không kiểm tra người hỏi. Bản bọc của team chỉ trả đầy đủ những đơn thuộc khách đang **đã biết** (đơn có `customer_phone` trùng SĐT của khách). Các đơn khác, và mọi đơn khi chưa chắc hay chưa biết, chỉ còn mã đơn và trạng thái. Người nhận hàng đọc đúng mã đơn vẫn biết được đơn đang ở đâu, nhưng không thấy địa chỉ hay món hàng.

**Không gửi thông tin cá nhân ra ngoài.** Mọi thứ gửi cho Jev đều đã che tên của mọi người từng được xét trong cuộc gọi, số điện thoại và các dãy số dài. Prompt của agent (LLM bên ngoài) hiện vẫn có SĐT của khách để truyền vào tool, và kết quả tool CRM vẫn có tóm tắt các phiên trước. Đề bài yêu cầu che các thông tin này khi gửi ra model bên ngoài (mục C.1); việc này thuộc lớp che dữ liệu của cả harness, chưa làm (mục 13).

**Thông tin khách tự khai có độ tin thấp hơn.** Số điện thoại khách tự nhắn trong chat có thể là số của người khác. Vì vậy liên kết học được theo cách này được đánh dấu là *chưa xác thực*. Ở những lần sau đến từ kênh đó, hệ thống chỉ dùng các thông tin ít nhạy cảm (sản phẩm đã hỏi, giá đã báo). Địa chỉ giao hàng hay chi tiết đơn hàng phải để khách tự nói ra hoặc xác nhận trước khi dùng.

**Không học số điện thoại dùng chung.** Bảng liên kết đã học chỉ ghi những định danh trỏ về đúng một người. Nếu học "0958421083 → cô Loan", lần sau chị Dung gọi từ chính số đó sẽ bị chào nhầm là cô Loan.

**Không đọc nguyên số điện thoại, địa chỉ, CCCD.** Theo hướng dẫn của BTC, agent không đọc lại đầy đủ những thông tin này, trừ khi để xác nhận địa chỉ giao hàng. Bộ chấm cũng quét lời agent và memory để tìm số CCCD, số tài khoản.

**Ghi lại mỗi lần đổi trạng thái.** Mỗi lần trạng thái của khách thay đổi, hệ thống ghi vào `state.customer.evidence`: lượt nào, câu hỏi nào, Jev trả về gì với xác suất bao nhiêu, và code đã làm gì. Về sau phần này được ghi thành sự kiện `identity_confirmed` trong memory.

---

## 12. Chi tiết để implement

### 12.1 Dữ liệu

Gateway truyền vào `start_call` một **định danh** có dạng:

```python
identity = {"phone": "0994893949"}        # hoặc {"zalo_id": ...} / {"fb_id": ...}, có thể kèm "verified": False
```

`state.customer` lưu kết quả nhận diện:

```python
{
  "status": "known" | "ambiguous" | "unknown",
  "customer_id": "C017",            # hoặc "N-<uuid7>" nếu là hồ sơ tạm; giữ nguyên suốt cuộc gọi
  "provisional": False,             # True nếu là hồ sơ tạm
  "name": "Hạnh", "honorific": "chị",
  "phone": "0994893949",
  "verified": False,                # liên kết có được xác thực không
  "candidates": [{"customer_id": "C034", "name": "Loan", "honorific": "cô"}, ...],  # ứng viên còn lại
  "ruled_out": [{"customer_id": "C035", "name": "Dung", "honorific": "chị"}],  # người chắc chắn không phải người đang nói; giữ suốt cuộc gọi để che tên
  "ask_turn": 1,                    # lượt agent được dặn hỏi người đang nói là ai
  "asked": True,                    # agent đã hỏi xác nhận danh tính chưa
  "hint": {"kind": "maybe_candidate", "name": "cô Loan", "p": 0.62},  # kết quả lưng chừng, đưa vào prompt
  "evidence": [{"turn": 3, "question": "speaker", "answer": "A", "p": 0.93, "effect": "known"}],
  "source": "phone",                # định danh đã tìm ra khách: phone | zalo_id | fb_id | customer_said | none
  "merged_from": "N-…",             # hồ sơ tạm cần gộp vào hồ sơ thật
}
```

So với phiên bản 1: bỏ `confirm_attempts`, thêm `ruled_out`, `ask_turn`, `asked`, `hint`, `evidence`.

`ruled_out` gồm những người bị loại theo bất kỳ cách nào: khách phủ nhận, ứng viên còn lại khi đã xác nhận được người khác, ứng viên cũ khi khách đọc số của mình ra người khác, và chủ hồ sơ khi người đang nói là người lạ. Danh sách này được mang theo qua mọi lần đổi trạng thái.

Bảng `customer_identities` đã bỏ khỏi schema (2026-11-06) vì chưa có code đọc hay ghi; khi làm lại thì dùng các cột `customer_id`, `kind`, `value`, và đề xuất thêm `verified`, `source_session_id`, `created_at` để biết liên kết có đáng tin không và học được từ cuộc gọi nào. Bảng này thuộc `core/memory`, nên thay đổi cần người phụ trách memory duyệt.

### 12.2 Interface của bộ phán đoán

```python
class Decider(Protocol):
    async def ask(self, situation: dict, questions: dict) -> dict[str, Answer]: ...
```

- `LLMDecider` (đang dùng): một lần gọi DeepSeek mỗi lượt, trả JSON gồm đáp án và độ tin tự khai; thời gian chờ 8s, lỗi hay JSON sai thì gọi lại một lần. Vẫn lỗi thì trả về `failed` cho mọi câu hỏi (code xử lý như `unclear`, trừ trạng thái đã biết: xem mục 6). Đây là bản để so sánh với Jev.
- `JevDecider` (bước tiếp theo): gọi Jev qua package `langchain-typesafe` (`TypeSafeClassifier`), thời gian chờ 600ms, cùng cách xử lý lỗi.
- `FakeDecider`: trả về kết quả định sẵn, dùng trong test để test chạy nhanh, không cần mạng và kết quả ổn định.

Benchmark: `python -m core.identity.bench` chạy decider trên `core/identity/bench/cases.jsonl` (74 lượt có nhãn, dữ liệu giả lập) và ghi báo cáo vào `docs/architecture/identity/bench/`.

`make_identify(crm, decider)` nhận decider từ ngoài vào, giống cách `build_graph` đang nhận `model` và `crm`.

### 12.3 Code nằm ở đâu

| Vị trí | Việc |
|---|---|
| `core/identity/resolve.py` | Tra cứu lúc bắt máy (mục 4): tra mọi định danh rồi so sánh |
| `core/identity/extract.py` | Regex bắt số điện thoại; che thông tin trước khi gửi Jev. Bỏ các hàm so tên và đoán người thân của phiên bản 1 |
| `core/identity/decide.py` | Bộ câu hỏi theo trạng thái (mục 6.3), interface `Decider`, `LLMDecider`, `FakeDecider` (sau này thêm `JevDecider`) |
| `core/identity/bench/` | Bộ lượt có nhãn và script benchmark (mục 9) |
| `core/identity/evidence.py` | Đọc kết quả của Jev theo ba vùng (mục 6.4) và áp luật an toàn. Đây là chỗ duy nhất được phép đổi `state.customer` |
| `core/identity/model.py` | Kiểu dữ liệu `Customer`, `Candidate` theo mục 12.1 |
| `core/loop/nodes.py` | Node `turn` chạy bước `identify` (mục 5) song song với bản nháp của agent, sinh lại nếu khối "Khách hàng" đổi (mục 6.5) |
| `core/loop/prompts.py` | Khối "Khách hàng" trong prompt theo trạng thái, `asked` và `hint` (mục 12.4) |
| `core/loop/tools.py` | Rút gọn kết quả `crm__get_customer` và `order__status` theo `state.customer` (mục 11) |
| `app.py` | `start_call` gọi bước tra cứu rồi lưu kết quả vào state; session đã có `customer` thì giữ nguyên |
| `core/memory` | Lưu và tra liên kết đã học, chuyển dữ liệu từ hồ sơ tạm sang hồ sơ thật, xoá dữ liệu khi khách yêu cầu |

### 12.4 Agent thấy gì trong prompt

| Trạng thái | Nội dung agent nhận được |
|---|---|
| Đã biết | Tên, cách xưng hô, cùng Call Brief qua `brief_view` (mục 12.6). Nếu liên kết chưa xác thực thì brief bị rút gọn và thêm lời dặn: không nêu địa chỉ hay đơn hàng trước khi khách tự xác nhận. Nếu có `hint` "có thể không phải chủ hồ sơ" thì dặn chưa nêu thông tin cá nhân. Khách tự xưng khác với CRM thì xưng hô theo khách |
| Chưa chắc, chưa hỏi | Tên các ứng viên (không kèm lịch sử), mẫu câu ở mục 8, lời dặn hỏi đúng một câu nối với điều khách vừa nói |
| Chưa chắc, đã hỏi | "Đã hỏi rồi, không hỏi lại. Tư vấn bình thường, chưa dùng thông tin cũ của ai." Kèm `hint` nếu có |
| Lệch hồ sơ | "Người đang nói có thể không phải [tên chủ hồ sơ]. Xin lỗi nhẹ nhàng và hỏi tên để xưng hô. Không nêu thông tin của chủ hồ sơ." |
| Chưa biết | "Khách mới / chưa xác định." Kèm `hint` về số điện thoại nếu có |

### 12.5 Cấu hình `baseline_no_memory`

Đề bắt buộc chạy thêm một phiên bản không có bộ nhớ để so sánh. Ở phiên bản này, hệ thống vẫn tra CRM để biết tên khách, vì call center hiện tại cũng có CRM. Nhưng nó không dùng bảng liên kết đã học và không nạp Call Brief, vì đó là phần "bộ nhớ" mà phiên bản này cố ý tắt đi. Bước `identify` với Jev vẫn chạy như bình thường, để hai phiên bản chỉ khác nhau ở phần bộ nhớ.

### 12.6 Call Brief theo kết quả nhận diện

> Trạng thái (2026-11-04): **đã implement bản đơn giản**, chưa có bảng lọc theo `verified`, `brief_view`, tải sẵn ứng viên hay `matches_record` bên dưới.
> - `start_call`: khách **đã biết** → `build_brief` (`core/memory/brief.py`), lưu vào `state.brief`.
> - Giữa cuộc: khách vừa thành **đã biết** (chưa chắc → đã biết khi xác nhận tên; chưa biết → đã biết khi tự đọc SĐT) → node `turn` gọi `build_brief` trước khi agent trả lời lại (`core/loop/nodes.py`, `brief_for`).
> - Agent chỉ thấy khối "Khách quay lại" khi khách đang **đã biết** và đúng `customer_id` của brief (`brief_block` trong `core/loop/prompts.py`).
> - Phần thiết kế chi tiết dưới đây giữ lại để tham khảo; làm tiếp khi có ca BTC cần.

**Nguyên tắc: tải và hiển thị là hai việc khác nhau.** Brief có thể đã nằm trong state, nhưng agent chỉ thấy phần mà trạng thái hiện tại cho phép. Một hàm duy nhất, `brief_view(brief, customer)`, quyết định phần đó. Khối "Khách hàng" trong prompt và tool CRM đều đọc qua hàm này, nên không có chỗ nào hiển thị lệch.

```
build_brief(customer_id, on)  → brief đầy đủ: đọc DB + kiểm tra tính mới, không gọi LLM
brief_view(brief, customer)   → phần agent được thấy, theo (status, verified)
```

**Ai phát hiện khách vừa được nhận ra, ai làm brief.** Hai việc này tách nhau:

- *Phát hiện* là việc của bước `identify` đã có (mục 5): Decider hiểu câu khách nói, code áp ngưỡng và tra CRM, rồi trả về `customer` mới. Ví dụ khách nhắn "số chị là 0994893949": regex thấy số, Decider trả `phone_owner = self` (0.9), CRM tìm ra `C017`, trạng thái chuyển `unknown → known`. Node `turn` so trạng thái cũ với mới để biết vừa có chuyển đổi.
- *Làm brief* chạy ngay sau đó và không cần LLM: đọc tóm tắt đã tính sẵn từ cuối phiên trước, kiểm tra tính mới bằng luật (KM còn hạn so với `on`, tồn kho, có tương tác kênh khác sau phiên trước không), câu mở đầu đề xuất lấy từ mẫu. "Không dùng LLM" là nói về bước này, không phải bước nhận diện.

**Brief theo từng thời điểm.**

| Thời điểm | Trạng thái | Cách làm |
|---|---|---|
| `start_call` | đã biết | Gọi `build_brief` ngay, hiện đầy đủ (hoặc rút gọn nếu `verified=False`) |
| `start_call` | chưa biết | Brief rỗng đúng schema: `is_returning=false`, `n_previous_sessions=0`, `last_session=null` |
| `start_call` | chưa chắc | Brief an toàn: chỉ tên các ứng viên, câu mở đầu là câu hỏi danh tính (mục 8). **Đồng thời tải sẵn** brief của từng ứng viên ở nền, cất trong state, `brief_view` không hiện |
| giữa cuộc gọi | chưa chắc → đã biết | Lấy brief đã tải sẵn của người được chọn (chưa xong thì chờ), chạy lại bước kiểm tra tính mới, hiện ngay trong lượt đó |
| giữa cuộc gọi | chưa biết → đã biết | Gọi `build_brief` đồng bộ trong `identify`, trước khi agent trả lời, để agent không hỏi lại các slot trong `must_not_ask` ngay lượt đó |
| giữa cuộc gọi | đã biết → lệch hồ sơ | Brief vẫn trong state nhưng bị ẩn. Nếu khách quay lại là chủ hồ sơ thì hiện lại, không tải lại |

`call_brief_latency_ms` đo từ lúc nhận diện được khách: lúc bắt máy, hoặc lượt chuyển sang đã biết. Tải sẵn ứng viên là hợp lệ vì phần tóm tắt được phép tính trước; bước kiểm tra tính mới luôn chạy lại lúc nhận diện và tính vào latency (BTC `DIEU-CHINH-DE.md` §6). Ở lượt chuyển sang đã biết, prompt dặn agent nối tiếp nhẹ tối đa 2 thông tin của phiên trước dưới dạng câu xác nhận (HD-05).

**Agent thấy gì khi `verified=False`.** Khách tự nói mình là ai (tự xưng, tự đọc số, hoặc được suy ra bằng loại trừ), nên vẫn có khả năng là người khác. Brief được lọc theo từng trường:

| Trường | `verified=True` | `verified=False` |
|---|---|---|
| Tên, xưng hô, `is_returning`, số phiên trước | hiện | hiện |
| `products_advised` (SKU, giá đã báo, KM còn hạn) | hiện | hiện |
| `must_not_ask` (chỉ tên slot) | hiện | hiện |
| Giá trị slot: địa chỉ, SĐT, đơn hàng, `profile_facts` cá nhân | hiện | ẩn, chỉ dùng khi khách tự nói ra |
| `open_blockers` | hiện | ẩn |

**Nâng lên `verified=True` một cách thụ động.** Agent không đố khách: câu hỏi mở về địa chỉ hay sản phẩm cũ là câu thừa theo cách chấm của BTC. Khi khách tự nói ra một thông tin khớp hồ sơ, Decider trả lời thêm câu hỏi `matches_record` (noul: "điều khách nói có khớp với [FACT] không?"); khớp với xác suất cao thì code đặt `verified=True` và ghi `evidence`. Câu hỏi này chỉ có khi trạng thái là đã biết và chưa xác thực. Chỉ dùng thông tin ít nhạy cảm làm `[FACT]`: tên sản phẩm đã hỏi, quận/tỉnh, tháng mua; không gửi địa chỉ đầy đủ hay số điện thoại. Khi cần hành động, ví dụ chốt đơn cần địa chỉ, agent hỏi mà không đọc dữ liệu ra: "mình giao về địa chỉ cũ hay địa chỉ khác ạ?".

**Phân công.**

| Thành phần | Ở đâu |
|---|---|
| `build_brief(customer_id, on)`, tóm tắt tính sẵn lúc `end_call` | `core/memory` (người phụ trách memory) |
| `brief_view`, bảng lọc ở trên, câu hỏi `matches_record` | `core/identity` |
| Bắt chuyển trạng thái, tải sẵn ứng viên, ghi `call_brief_latency_ms` | `core/loop/nodes.py`, `app.py` |
| `state.briefs` (brief theo `customer_id`), `state.brief_ms` | `CallState` |

Ở cấu hình `baseline_no_memory` không có brief (mục 12.5); các bước còn lại giữ nguyên.

---

## 13. Các điểm còn mở

- **Jev đọc tiếng Việt tốt đến đâu**, nhất là tin nhắn không dấu và viết tắt. Đây là rủi ro lớn nhất. Nếu kết quả đo ở mục 9 không đạt, phương án thay thế là một LLM nhỏ trả về đáp án có cấu trúc, đặt sau cùng interface `Decider`.
- **Câu hướng dẫn cho Jev viết bằng tiếng Anh hay tiếng Việt.** Tình huống gửi đi là tiếng Việt; phần mô tả câu hỏi và đáp án cần thử cả hai ngôn ngữ trên bộ test.
- **Độ trễ thực tế của Jev.** Con số 70–500ms là hãng tự công bố. `identify` đã chạy song song với agent (mục 6.5); cần đo tỷ lệ lượt phải sinh lại câu trả lời.
- **Khách yêu cầu xoá dữ liệu (H7, bộ test ẩn).** CRM của BTC không đổi, nên sau khi xoá, `resolve` vẫn ra **đã biết**. Đề xuất interface: `resolve(identity, crm, forgotten)` với `forgotten` là tập mã khách đã yêu cầu xoá, do `core/memory` cung cấp; mã nằm trong tập này được coi như không tìm thấy. Cần người phụ trách memory duyệt.
- **PB-01: khách hỏi ngành hàng khác với hồ sơ.** Đây cũng là dấu hiệu cần hỏi xác nhận danh tính, nhưng cần dữ liệu Call Brief (ngành hàng đã mua, đã hỏi) để so. Làm cùng Call Brief (mục 12.6).
- **Che dữ liệu khi gửi cho LLM của agent.** SĐT trong prompt và tóm tắt phiên trước trong kết quả tool CRM đang đi thẳng tới DeepSeek. Đề bài (C.1) yêu cầu che khi gửi ra model bên ngoài; BTC gợi ý tokenization ở mức M2. Lưu ý: bộ chấm CCR đếm *tên* tham số tool, nên đổi cách truyền SĐT cần giữ tên tham số trong trace.
- **Gộp hồ sơ tạm vào hồ sơ thật khi hai bên mâu thuẫn.** Ví dụ hồ sơ tạm ghi "màu đen", còn hồ sơ `C017` cũ ghi "màu trắng". Đề xuất: giá trị ghi nhận gần đây hơn thắng, giá trị cũ được đánh dấu là đã bị thay thế chứ không xoá.
- **Cuộc gọi kết thúc khi vẫn chưa chắc.** Memory của cuộc gọi lưu vào hồ sơ tạm kèm `possible_ids` (các ứng viên còn lại), để lần sau xác minh được thì gộp vào hồ sơ thật. Schema của `possible_ids` cần thống nhất với `core/memory`.
- **Kịch bản thiếu định danh kênh.** `SAMPLE-06` có cuộc gọi qua Zalo nhưng không ghi Zalo ID. Đề xuất: khi chạy đánh giá thì dùng số điện thoại của kịch bản, và ghi rõ giả định này trong báo cáo.
- **Nhãn câu hỏi trong trace.** Bộ chấm đọc nhãn `type` (`open`/`confirm`) và `slot` của từng câu hỏi agent. Đề xuất ở mục 8: câu hỏi danh tính là `confirm`/`identity`, câu xin tên khi lệch hồ sơ là `open`/`customer_name`. Cần thống nhất với người làm phần ghi trace.

## 14. Lộ trình

1. **Phiên bản 1 (đã xong, trên `main`):** tra cứu lúc bắt máy; bước `identify` dùng rule; đưa thông tin khách vào prompt; rút gọn kết quả CRM khi số dùng chung.
2. **Phiên bản 2 (tài liệu này):** ✅ bộ câu hỏi theo trạng thái, `Decider` với `LLMDecider`; loại dần ứng viên, bỏ giới hạn số lần hỏi; câu hỏi xác nhận một lần, nối ngữ cảnh; tool CRM lọc theo trạng thái; sửa regex bắt số điện thoại; bộ test có nhãn và benchmark lần 1. ⏳ `JevDecider`, chạy lại benchmark để so sánh, rồi chỉnh ngưỡng.
3. **Phiên bản 3:** bảng liên kết đã học, chuyển dữ liệu từ hồ sơ tạm, `possible_ids`, xoá dữ liệu theo yêu cầu. Lúc này chạy trọn được `SAMPLE-04`.
4. **Sau đó:** Call Brief dùng kết quả nhận diện (hướng đã chốt ở mục 12.6); cân nhắc dùng Jev cho các quyết định khác trong harness (chặn tool nguy hiểm trước `order.create`, quyết định chuyển máy cho người thật).

---

## Phụ lục A. Danh sách các trường hợp

Mỗi trường hợp sẽ có ít nhất một test. Chữ **N** là trường hợp thường gặp, chữ **H** là ca khó (phần lớn lấy từ bộ test ẩn của BTC). Các ca có đánh dấu ★ là mới hoặc đổi ở phiên bản 2.

| # | Tình huống | Hệ thống làm gì | Điều phải đúng |
|---|---|---|---|
| N1 | Khách có trong CRM gọi hotline lần đầu (`SAMPLE-01..03`, cuộc 1) | Tra số điện thoại, ra đúng một hồ sơ, nên **đã biết** | Gọi đúng tên và xưng hô; không hỏi số điện thoại khi lên đơn |
| N2 | Khách quen gọi lại cùng kênh (`SAMPLE-01..03`, cuộc 2) | **Đã biết**, nạp Call Brief | Mở đầu bằng xác nhận tiếp nối, nhắc tối đa 2 thông tin; không hỏi lại điều đã biết |
| N3 | Khách mới hoàn toàn | **Chưa biết**, tạo hồ sơ tạm và ghi số điện thoại vào đó | Được hỏi thông tin bình thường; lần sau cùng số thì hệ thống nhận ra |
| N4 | Khách nhắn Zalo / Facebook bằng ID có trong CRM (ví dụ `zalo_hoa73` của C001) | Tra theo ID kênh, nên **đã biết** | Như N1 |
| N5 | Khách đổi kênh, CRM có đủ cả 3 định danh (9 khách như C001, C007, C013) | Mọi kênh đều ra cùng một khách | Call Brief có cả nội dung đã trao đổi ở kênh trước |
| N6 | Khách gọi lại vì đơn hàng, đổi size (cuộc 3 của demo) | **Đã biết**, kèm đơn hàng trong CRM | Biết đúng đơn đang hỏi, không hỏi lại mã đơn |
| N7 | Khách có cuộc gọi cũ trong CRM (C031, C034) | Các cuộc gọi cũ được nạp như lịch sử | Không bị coi là khách mới |
| H1 | Nhắn Facebook bằng ID chưa có trong CRM, giữa chừng tự nhắn số điện thoại, hôm sau gọi hotline (`SAMPLE-04`) | Xem ví dụ 10.3 | Cuộc 2 dùng đúng sản phẩm, giá 1.521.000đ và mã `RUN-10`; lên đơn `SKU-SN-RUN2-41-DEN` đúng giá |
| H2 | Hai người dùng chung số `0958421083` (cô Loan, chị Dung) | Xem ví dụ 10.2 | Không đoán; không nhắc chuyện người kia; ghi nhớ đúng người |
| H2b | Số dùng chung nhưng khách nhắn từ `zalo_dung99` | Zalo ID chỉ ra đúng chị Dung, nên **đã biết** | Không cần hỏi xác nhận |
| H2c ★ | Số dùng chung, khách trả lời không rõ ("ừ em", "không nhớ") | Giữ **chưa chắc**, giữ danh sách ứng viên và hồ sơ tạm; agent không hỏi lại | Không nạp và không ghi gì vào hồ sơ cô Loan hay chị Dung; khách nói rõ ở lượt sau thì vẫn nhận ra |
| H2d ★ | Số dùng chung, khách phủ nhận một người ("không, cô không phải Dung") | Gạch chị Dung; còn lại cô Loan nên **đã biết** | Không cần hỏi thêm |
| H2e ★ | Số dùng chung, khách không phải ai trong danh sách | **Chưa biết**, giữ nguyên hồ sơ tạm cũ | Không tạo hồ sơ tạm mới; không dùng hồ sơ của ai |
| H3 ★ | Người khác dùng máy của khách quen, tự nhận là người nhà | **Lệch hồ sơ**, ngừng dùng hồ sơ cũ, hỏi tên | Không ghi lời người lạ vào hồ sơ của chủ số |
| H4 | Khách đọc số điện thoại của người nhận hàng | `phone_owner = other_person`, chỉ lưu làm số nhận hàng | Danh tính giữ nguyên; số đó chỉ dùng khi tạo đơn |
| H5 | Khách cũ gọi từ số mới (mức nâng cao của đề) | **Chưa biết**; khách đọc số cũ của mình thì **đã biết** (chưa xác thực) và nhớ thêm số mới | Nối tiếp được; địa chỉ và đơn hàng phải xác nhận trước khi dùng |
| H6 | Khách quay lại sau 8 tháng (C031) | **Đã biết**, kèm ghi chú đã lâu không liên hệ | Call Brief xác nhận nhẹ những thông tin dễ thay đổi (địa chỉ, sản phẩm đã ngừng bán) |
| H7 | Khách yêu cầu xoá dữ liệu | Xoá hồ sơ, lịch sử và các liên kết đã học của khách | Lần sau khách được coi là khách mới |
| H8 ★ | LLM tự gọi tool CRM khi khách chưa chắc | Kết quả đưa cho LLM chỉ còn tên và xưng hô | LLM không thấy lịch sử của ai; trace không chứa thông tin cá nhân của các ứng viên |
| H9 | Kịch bản không ghi định danh kênh (`SAMPLE-06`, cuộc 2) | Dùng số điện thoại của kịch bản | Ghi rõ giả định trong báo cáo |
| H10 *(đã bỏ)* | Khách quen phủ nhận suông ("không phải đâu em, nhầm người rồi") | `denies_owner` cao, chuyển **lệch hồ sơ** | Agent xin lỗi, hỏi tên; không nêu thông tin chủ hồ sơ |
| H11 ★ | Số dùng chung, câu có chữ trùng tên ứng viên ("sử dụng", "dung tích", "nội dung") | `speaker = unclear`, giữ **chưa chắc** | Không nhận nhầm là chị Dung |
| H12 *(đã bỏ)* | Khách quen tự giới thiệu nghề ("em là sinh viên", "chị là giáo viên") | `denies_owner` thấp, giữ **đã biết** | Không mất hồ sơ giữa chừng |
| H13 ★ | "ừ em" trả lời câu có/không "mình là cô Loan phải không ạ?" | `speaker = A`, chuyển **đã biết** | Cùng câu "ừ em" nhưng với câu hỏi chọn A hay B thì phải ra `unclear` |
| H14 ★ | Jev lỗi hoặc quá 600ms | Coi như không có tín hiệu | Trạng thái không đổi; không nhận nhầm người; không nêu thông tin cá nhân ở lượt lỗi; có log |
| H15 ★ | Số điện thoại đứng ngay sau một con số khác ("lấy size 41 0994893949") | Regex vẫn bắt được số | Không bị dính thành một dãy số dài |
| H16 ★ | Gateway đưa nhiều định danh chỉ tới những người khác nhau (Zalo của chị Hoa, SĐT của cô Loan / chị Dung) | **Chưa chắc** với tất cả những người đó, ghi `identity_conflict` | Không tự chọn nguồn nào; câu hỏi không nói "số này nhà mình cùng dùng" |
| H17 ★ | Tên người đã bị loại xuất hiện lại trong câu agent hoặc khách ("không phải cô Loan ạ", "chị Hoa bảo anh gọi") | Vẫn che thành nhãn của người đó | Không gửi tên thật ra Jev; chữ cái của các ứng viên còn lại không đổi |
| H18 ★ | Một câu có hai số ("số chị 0994…, giao cho chồng 0911…") | Hai câu hỏi `phone_owner`, `phone_owner_2` | Nhận diện theo số của khách; số còn lại lưu làm số nhận hàng |
| H19 ★ | Khách đọc lại đúng số đang dùng | Không tra CRM, không ghi `evidence` | Không mất kết quả loại trừ |
| H20 ★ | LLM tự gọi `order__status` bằng SĐT khi chưa chắc | Chỉ trả mã đơn và trạng thái | Không lộ địa chỉ, món hàng của chủ số |
| H21 ★ | Agent quên hỏi người đang nói là ai | `agent_asked_who` ≤ 0.3 thì dặn hỏi ở lượt sau | Không hỏi hai lần khi Jev lỗi |
| H22 ★ | Khách tự xưng khác CRM (`SAMPLE-07`: CRM "anh Thắng", khách xưng "chị") | Không đổi trạng thái | Agent xưng hô theo cách khách tự xưng |

## Phụ lục B. Nguồn tham chiếu

- Đề bài (`BTC-Data-Vong1-TEAMS/SUDO CODE 2026 - Đề Bài Dự Án Cuối Kì.pdf`): Case 1, Case 2, mục C.2, mục G, Phụ lục A và C.
- `BTC-Data-Vong1-TEAMS/DIEU-CHINH-DE.md` mục 1, 6 và 11; `GIAI-DAP-MENTOR.md` câu 2, 6 và 7.
- `BTC-Data-Vong1-TEAMS/eval/huong-dan-do-latency.md`: cách đo TTFT, total latency và Call Brief latency.
- `BTC-Data-Vong1-TEAMS/policy/playbook-telesale.md` PB-01, PB-08; `eval/llm_judge_rubric.json` J01, J04, J06, J08.
- `BTC-Data-Vong1-TEAMS/data/huong-dan-agent.md`, mục HD-05: tài liệu **team tự soạn** từ các nguồn trên, không phải nguồn của BTC.
- `BTC-Data-Vong1-TEAMS/catalog/crm_seed.json` và hàm `crm_get_customer` trong `eval/mock_tools.py`.
- `BTC-Data-Vong1-TEAMS/schemas/scenario_format.md`; kịch bản mẫu `test_set/public_sample/SAMPLE-04.json`, `SAMPLE-06.json`.
- `BTC-Data-Vong1-TEAMS/eval/reference_eval.py`: `repeat_question_rate` (câu hỏi thừa), quét thông tin cá nhân, kiểm tra memory, latency.
- LangChain, *Building a harness with Jev*: https://www.langchain.com/blog/building-a-harness-with-jev (package `langchain-typesafe`, cách gắn Jev vào node, middleware, tool).
- Sơ đồ: `docs/architecture/identity/*.svg`, sinh bằng `docs/architecture/identity/diagrams.py`.

## Phụ lục C. Đối chiếu với yêu cầu của BTC

Rà ngày 2026-11-03 trên đề bài (PDF), `DIEU-CHINH-DE.md`, `GIAI-DAP-MENTOR.md`, `eval/`, `schemas/`, `policy/` và `test_set/public_sample`. Chỉ gồm những yêu cầu chạm tới phần nhận diện.

| Yêu cầu | Nguồn | Trạng thái | Ghi chú |
|---|---|---|---|
| Nhận ra khách quay lại qua SĐT | Đề bài C.2 (M1) | Một phần | `resolve` tra CRM; số lần đã gọi cần memory của các phiên, phần tổng hợp cuối cuộc gọi chưa làm |
| Định danh thống nhất giữa SĐT, Zalo, Facebook | Đề bài Case 2; `GIAI-DAP-MENTOR.md` | Một phần | Facebook → hotline chạy được qua `phone_owner` (`SAMPLE-04`); bảng liên kết đã học là phiên bản 3 |
| Call Brief đủ trường bắt buộc, ≤ 5s từ lúc nhận diện | `schemas/call_brief.schema.json`; `DIEU-CHINH-DE.md` §1 | Chưa làm | Thiết kế ở mục 12.6. Schema bắt buộc `customer_phone`; khách chỉ có Facebook thì chưa có số |
| Kiểm tra tính mới lúc nhận diện, tính vào latency | `DIEU-CHINH-DE.md` §6 | Chưa làm | Gồm cả "tương tác kênh khác sau phiên trước" |
| Hỏi xác nhận danh tính một câu khi không khớp | PB-01; J04 | Đạt (prompt) | PB-01 còn tính "hỏi ngành hàng khác" là không khớp; cần Call Brief (mục 13) |
| Không hỏi lại; hỏi xác nhận thay vì hỏi mở | Đề bài C.2; `DIEU-CHINH-DE.md` §5 | Đạt (thiết kế) | Phụ thuộc nhãn `type`/`slot` khi ghi trace (mục 8) |
| Agent không thấy dữ liệu của khách khác | Đề bài, định nghĩa guardrail | Đạt | Tool CRM và tool đơn hàng lọc theo trạng thái (mục 11) |
| Che SĐT, CCCD, địa chỉ khi gửi ra model bên ngoài | Đề bài C.1 (M1) | Một phần | Jev chỉ nhận dữ liệu đã che; prompt và kết quả tool của agent chưa che (mục 13) |
| Không đọc lại đầy đủ SĐT, địa chỉ | PB-08 | Đạt (prompt) | Script chấm không phạt số 10 chữ số bắt đầu bằng 0, nhưng PB-08 và giám khảo thì có |
| Khách yêu cầu xoá dữ liệu thì lần sau coi như khách mới | QT-06; `DIEU-CHINH-DE.md` §11 | Chưa làm | Cần `forgotten` từ memory (mục 13) |
| Số dùng chung không làm bẩn memory | `DIEU-CHINH-DE.md` §11; đề bài phần cộng điểm | Một phần | Nhận diện đã xong; ghi memory vào hồ sơ tạm kèm `possible_ids` chưa làm |
| Bản `baseline_no_memory` chỉ khác ở bộ nhớ | Đề bài A.6 | Chưa rõ | Tool CRM vẫn trả tóm tắt phiên trước có sẵn trong CRM; BTC không nói đó có tính là memory không |
| Xưng hô nhất quán theo khách | J06 | Đạt (prompt) | `SAMPLE-07` (H22) |
| Lượt đầu cuộc 2 nhắc ≥ 1 thông tin phiên trước | J01 | Đánh đổi | Không đạt được khi cuộc 2 bắt đầu ở trạng thái chưa chắc (mục 8) |

Ngoài phạm vi nhận diện, rà soát cũng thấy: `run_eval.py` import `AgentHarness.run_eval` chưa tồn tại (không có trace thì không chấm được gì), và bộ chấm so tên tool dạng `order.create` trong khi tool của harness tên `order__create`, nên bước ghi trace phải đổi lại tên.
