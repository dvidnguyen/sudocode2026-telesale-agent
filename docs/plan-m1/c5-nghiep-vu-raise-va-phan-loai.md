# Nghiệp vụ Ghi nhận & Phân loại Sự cố — Giải thích dễ hiểu cho Đội ngũ Vận hành & Khách hàng

Tài liệu này giải thích bằng ngôn ngữ thông thường cách hệ thống theo dõi chất lượng cuộc gọi, **khi nào cần ghi nhận ("raise") một vấn đề lên cho người phụ trách xem xét**, **vì sao lại làm vậy**, và **thống kê thực tế từ đợt kiểm tra toàn diện**.

---

## 1. Hiểu đơn giản: Hệ thống đang nhặt lại 2 nhóm việc hoàn toàn khác nhau

Mỗi ngày trợ lý AI tiếp nhận hàng chục, hàng trăm cuộc tư vấn. Để trợ lý ngày càng khôn hơn mà **không sửa bậy vào chính sách bán hàng hay tự bịa giá**, hệ thống tách mọi dấu hiệu bất thường vào **2 rổ việc riêng**:

1. **Rổ 1 — Sổ tay Kiến thức Sản phẩm & Chính sách (phục vụ mở rộng tri thức):**
   Chỉ nhặt những **câu hỏi thật sự của khách hàng mà trợ lý chưa có đủ thông tin trong tài liệu để trả lời** (ví dụ: kích thước lúc gấp của một mẫu xe đẩy, loại màng lọc của một mẫu máy lọc không khí mới). Mục đích là để nhân sự bổ sung câu trả lời chuẩn từ tài liệu hãng, giúp lần sau khách hỏi lại thì trợ lý trả lời trôi chảy ngay.

2. **Rổ 2 — Phiếu Kiểm tra Sự cố Vận hành (Phiếu QA cho bộ lọc an toàn & công cụ tra cứu):**
   Nhặt các **trục trặc kỹ thuật hoặc lỗi thao tác ngay trong từng câu trả lời**, ví dụ: phần mềm tra giá đang bị lỗi, công cụ tìm kiếm không ra hàng nhưng trợ lý lại tự nói ra một con số, lớp bảo vệ phải chặn bản nháp vì sợ nói sai, hoặc nhân viên giám sát bấm **Không hài lòng (👎)** trong lúc nghe lại cuộc gọi.

> **Tại sao nhất định phải tách 2 rổ này?**
> Vì sửa sai phải **đúng chỗ bị hỏng**. Nếu trợ lý báo giá nhầm chỉ vì *phần mềm tra giá lúc đó bị kẹt*, ta phải sửa phần mềm tra giá (Rổ 2), chứ tuyệt đối không được viết giá cố định vào sổ tay tài liệu (Rổ 1) — nếu viết cứng vào tài liệu, mai mốt đổi khuyến mãi trợ lý sẽ báo giá sai tiếp.

---

## 2. Khi nào NÊN ghi nhận lên (Raise) — và TẠI SAO?

### A. Những trường hợp đưa vào Rổ 1 — Bổ sung Kiến thức (M1)

Hệ thống chỉ giữ lại trong rổ này khi gặp câu hỏi thật sự bị hổng thông tin:

| Tình huống cụ thể | Ví dụ dễ hiểu | Tại sao cần đưa lên? |
|---|---|---|
| **1. Khách hỏi thông số mà tài liệu chưa ghi rõ** | Khách hỏi: *"Xe đẩy Combi Sugocal khi gấp lại kích thước bao nhiêu cm?"* Trong tài liệu cũ có ghi kích thước gấp của mẫu Joie Pact, nhưng lại thiếu mất số đo của Combi Sugocal. | Nếu không bổ sung ranh giới rõ ràng, trợ lý rất dễ lúng túng hoặc ghép nhầm thông số của mẫu khác trả lời cho khách. |
| **2. Khách hỏi quy định/chi tiết đã có nhưng trợ lý nói "chưa biết"** | Khách hỏi về diện tích phòng tối đa của **Samsung AX40** (`40 m²`), nhưng vì thông tin nằm trong bảng dài nên trợ lý bỏ sót rồi đoán nhầm thành `45 m²` và tự khẳng định *"không phát ozone"*. | Giúp người phụ trách phát hiện đoạn tài liệu nào trợ lý hay bỏ qua hoặc trả lời vượt quá những gì hãng công bố, từ đó bổ sung bản tóm tắt rõ ràng hơn. |
| **3. Khách hỏi phụ kiện đi kèm / lịch hàng về chưa có trong sổ tay** | Khách hỏi: *"Khi nào shop có màng lọc thay thế cho Samsung AX40?"* — tài liệu mới chỉ ghi "chưa kinh doanh" chứ chưa nói rõ không có lịch nhập. | Giúp nhân viên xác nhận thống nhất cách trả lời dứt khoát thay vì hứa hẹn mập mờ với khách. |
| **4. Người kiểm tra cuộc gọi bấm 👎 và chọn "Thiếu kiến thức"** | Khi thử gọi về nồi chiên Lock&Lock 4L hỏi xem *"có dùng được giấy nến lót đáy giỏ và kích thước ngoài bao nhiêu cm?"*, người kiểm tra bấm **👎** kèm lựa chọn đẩy sang bổ sung kiến thức. | Giúp gom luôn những lỗ hổng mà máy không tự nhận ra nếu khách hỏi rất chi tiết về cách sử dụng thực tế. |

---

### B. Những trường hợp mở Phiếu Kiểm tra Vận hành (Rổ 2 — Phiếu QA)

Dù đã có lớp kiểm tra an toàn gác cửa, các tình huống kỹ thuật dưới đây **bắt buộc phải mở phiếu QA** kèm đầy đủ bối cảnh cuộc gọi:

| Tín hiệu kích hoạt | Tình huống cụ thể dễ gặp | Tại sao phải mở phiếu? |
|---|---|---|
| **1. Tìm kiếm trả về rỗng nhưng trợ lý vẫn nói ra số hoặc giá** | Khách hỏi 4 món cùng lúc (như máy lọc nước Sunhouse, quạt Panasonic, máy lọc không khí AirPure Mini và **nồi chiên Philips 6.2L**). Lúc tìm nồi chiên bị ra `0` kết quả, nhưng trợ lý lại suýt tự ghép giá rồi gửi đi. | Đây là lỗ hổng rất nguy hiểm: thiếu dữ liệu mà AI lại tự suy đoán thay vì báo *"em chưa tìm thấy mẫu này"*. |
| **2. Công cụ tra giá / kiểm kho báo lỗi trong lượt nói** | Trợ lý gõ nhầm tên sản phẩm thành mã tự nghĩ thay vì tra mã chuẩn trong kho, làm phần mềm báo *"không tìm thấy mã"*. | Dù sau đó trợ lý có tự tìm lại được hay không, đội kỹ thuật vẫn cần biết vì sao trợ lý hay gõ sai tên để sửa hướng dẫn công cụ. |
| **3. Lớp bảo vệ phải dùng câu chữa cháy cố định (Khách đã nghe)** | Bản nháp câu trả lời vi phạm quy tắc kiểm tra nguồn nhiều lần liên tiếp nên lớp bảo vệ phải thay bằng câu chung chung (*"hiện em chưa có thông tin chính xác..."*). | Khách hàng ở đầu dây đã trực tiếp nghe câu trả lời thiếu mượt mà này → mức ưu tiên **Cao**, cần xem ngay vì sao không tra được dữ liệu. |
| **4. Lớp bảo vệ chặn kịp ngay từ bản nháp (Khách chưa nghe)** | Trước khi phát ra câu sai giá, lớp bảo vệ kịp bắt lỗi và yêu cầu trợ lý sửa lại cho đúng. | Khách **không** nghe thấy câu sai, nhưng vẫn ghi lại để đo xem lớp bảo vệ bắt chuẩn hay bắt nhầm, và có làm cuộc gọi bị chậm không. |
| **5. Cảnh báo từ bộ kiểm tra phụ hoặc người dùng bấm 👎 trên giao diện** | Câu trả lời dài dòng, hẹn khách thiếu tự nhiên, hoặc bộ kiểm tra phụ báo có dấu hiệu sai quy trình (như quên xác nhận lại đơn hàng). | Giữ mọi góp ý về **cách nói chuyện / quy trình phục vụ** gọn trong Phiếu QA để sửa lời dặn trợ lý, không đổ nhầm sang Sổ tay Sản phẩm. |

---

## 3. Khi nào KHÔNG NÊN đưa vào Sổ tay Kiến thức? (Gạn lọc chống nhiễu)

Không phải lúc nào trợ lý nói *"em chưa có thông tin"* cũng là lỗ hổng kiến thức. Trong quy trình duyệt, người phụ trách sẽ gạt ra **4 nhóm sau**:

1. **Khách trả giá, so sánh chỗ khác bán rẻ hơn hoặc đòi giữ khuyến mãi đã hết hạn:**
   Trợ lý trả lời đúng quy định là không tự ý giảm thêm giá. Đây là tình huống xử lý từ chối khéo, **không phải thiếu kiến thức**.
2. **Câu hỏi y tế, dị ứng hoặc khách đòi gặp người thật / xin số hotline:**
   Ví dụ: khách hỏi *"áo phao lông vũ có hợp với bé bị dị ứng không?"*, hoặc khách hỏi máy móc chữa bệnh chàm sữa, hoặc xin số hotline gọi gấp. Theo nguyên tắc an toàn, trợ lý **bắt buộc phải chuyển máy cho nhân viên chuyên môn / dược sĩ**, tuyệt đối không tự viết câu trả lời thay bác sĩ.
3. **Lỗi phần mềm công cụ hoặc nhầm mã hàng:**
   Ví dụ khách hỏi giá đôi giày *RunLite 2 Pro* size 42 hoặc *ghế ô tô Chicco* — những món này **đã có sẵn bảng giá trong hệ thống**, chỉ bị trục trặc ở khâu gọi tool nên không thể biến thành tài liệu hỏi đáp tĩnh.
4. **Câu chào kết thúc, hẹn giờ gọi lại, hoặc trùng lặp câu hỏi đã hỏi ở lượt trước:**
   Các câu như *"Ok em, chị xem thêm đã"* hay *"3h chiều gọi anh nhé"* chỉ là lịch sự xã giao, được loại bỏ tự động để bảng duyệt thật sạch sẽ.

---

## 4. Nguyên tắc Người duyệt ra quyết định 3 nút

Trên màn hình chi tiết của từng Phiếu QA hay Thẻ Kiến thức, người phụ trách luôn nhìn thấy **toàn bộ bối cảnh từ đầu cuộc gọi đến cuối cuộc gọi**, những công cụ nào vừa chạy hỏng/trống, tài liệu nào đã lấy lên, và câu nháp nào từng bị chặn — từ đó chọn đúng 1 trong 3 quyết định:

- **Duyệt (Áp dụng):** Khi nguyên nhân trên vết cuộc gọi đã rõ ràng, cách sửa đúng chỗ được phép thay đổi (không sửa dữ liệu gốc của Ban Tổ Chức), câu bổ sung bám sát tài liệu hãng có thẩm quyền, và đã chạy kiểm tra lại không làm hỏng câu cũ.
- **Sửa lại (Chỉnh đúng tầng / phân loại):** Khi hệ thống bắt đúng vấn đề nhưng máy gợi ý sai cách sửa (ví dụ: máy gợi ý *thiếu kiến thức* trong khi thực tế do *công cụ tra mã bị nhầm* hoặc *tìm kiếm tài liệu bị trượt*).
- **Từ chối (Đóng):** Khi trợ lý và lớp bảo vệ thực ra **đã làm đúng thiết kế** (chặn kịp ở bản nháp và lượt sau trả lời chuẩn), chỉ là nhãn nhận diện nhầm, hoặc yêu cầu thay đổi vượt ngoài phạm vi cho phép.

---

## 5. Thống kê toàn bộ các ca đã Raise chia theo nhóm (Đợt chạy sạch từ đầu)

Số liệu ghi nhận đầy đủ khi xóa sạch toàn bộ dữ liệu cũ về mốc **99 đoạn tài liệu gốc** và chạy lại toàn bộ `91` kịch bản phát triển (`192` cuộc gọi, `883` lượt nói) cùng **5 ca kiểm thử trực tiếp có bấm `👍/👎` trên giao diện Web**.

### A. Thống kê Rổ 1 — Hàng chờ Kiến thức M1 (`66` trường hợp trên tập phát triển)

Nhờ bộ lọc chặt chẽ ngay từ lúc ghi nhận, toàn bộ `66` trường hợp đều là phát ngôn/vấn đề có nội dung cụ thể (**0** dòng trống, **0** lời chào xã giao kết thúc bị lọt):

| Nhóm phân loại sau kiểm tra | Số ca | Tỷ lệ | Giải thích cụ thể trong đợt chạy |
|---|---:|---:|---|
| **1. Thiếu kiến thức / Ranh giới thông số** *(nhóm chủ đề gốc)* | **15** | `22,7%` | Gom thành **7 chủ đề riêng biệt đã bổ sung & phát hành vào kho tài liệu** (`7` đại diện chính + `8` câu hỏi lặp lại cùng chủ đề đã được gộp): Samsung AX40 (`≤ 40 m²` & ranh giới ozone/chứng nhận), lịch màng lọc Samsung AX40, cảm biến bụi, xe đẩy Combi Sugocal (kích thước gấp), giày RunLite 1 (chống lật cổ chân), bình sữa Pigeon PPSU 240ml (chịu nước sôi), Xiaomi Smart 4 Lite (formaldehyde). |
| **2. Trùng lượt / Đã có tài liệu nhưng tách câu thiếu tên SP** | **7** | `10,6%` | Đổi trả bình sữa đã bóc seal (trợ lý đã trả lời đúng chính sách), tương thích ghế Chicco, quạt Panasonic F-409, máy hút sữa Medela — thuộc nhóm tối ưu tìm kiếm & tách câu. |
| **3. Lỗi gọi công cụ / Tra giá & Tồn kho** | **24** | `36,4%` | Sản phẩm đã có trong danh mục nhưng do truyền sai biến thể/mã hoặc lỗi tool tạm thời làm trợ lý báo *"chưa có thông tin giá"* — chuyển sang rổ kỹ thuật xử lý. |
| **4. Chuyển người thật / An toàn y tế & Hotline** | **7** | `10,6%` | `3` ca hỏi dị ứng trẻ em với áo phao lông vũ Warmly (chuyển nhân viên chuyên môn) + `4` ca khách xin số điện thoại hotline gọi trực tiếp. |
| **5. Trả giá, so giá chỗ khác & câu hẹn gọi lại** | **13** | `19,7%` | `11` ca khách hỏi *"bớt thêm được không / sao đắt hơn chỗ khác / giữ giá khuyến mãi cũ"* (trợ lý từ chối đúng kịch bản) + `2` câu hẹn giờ gọi lại. |
| **Tổng cộng trên tập phát triển** | **66** | **100%** | **7 tài liệu mới đã kiểm chứng đạt `7/7`** · Không tạo bất kỳ tài liệu trùng hoặc giá cứng nào |

---

### B. Thống kê Rổ 2 — Phiếu Kiểm tra Sự cố Vận hành QA (`85` phiếu từ phát triển + `4` từ test trực tiếp)

Quét toàn bộ `883` lượt nói trên tập phát triển (`91` kịch bản), hệ thống phát hiện chính xác **`85` Phiếu QA** trên `57` kịch bản có vấn đề vận hành cần để mắt:

| Phân nhóm Phiếu QA | Số lượng | Tỷ lệ | Tác động tới khách hàng |
|---|---:|---:|---|
| **1. Lỗi công cụ khi đang trả lời** | **41** | `48,2%` | **Mức Cao (Khách đã nghe câu trả lời rủi ro)** — nhiều nhất là lỗi báo giá (`40` lượt) và kiểm kho (`10` lượt) do lệch mã biến thể. |
| **2. Tìm kiếm sản phẩm trả về 0 kết quả nhưng vẫn nhắc giá** | **12** | `14,1%` | **Mức Cao** — có `36` lượt gọi tìm kiếm trả rỗng xuất hiện trong các phiếu rủi ro báo nhầm số. |
| **3. Lớp bảo vệ chặn hết lượt, phải nói câu chữa cháy** | **7** | `8,2%` | **Mức Cao** — khách đã nhận câu chung chung thay vì báo giá đúng. |
| **4. Lớp bảo vệ chặn kịp từ bản nháp** | **25** | `29,4%` | **Mức Trung bình (Khách KHÔNG nghe câu sai)** — `24/25` ca tự sửa đúng ngay ở lần sinh lại; chỉ giữ để theo dõi xem có làm chậm cuộc gọi không. |
| **Tổng Phiếu QA tập phát triển** | **85** | **100%** | **`60` phiếu khách đã nghe câu rủi ro (`70,6%`) · `25` phiếu chặn kịp từ nháp (`29,4%`)** |

---

### C. Kết quả `5` ca test trực tiếp trên Web UI kèm Feedback (`👍 / 👎`)

1. **Ca 1 (Phiên thử UI #1 — Hỏi nồi chiên Lock&Lock 4L có lót giấy nến & kích thước ngoài cm):** Người kiểm tra bấm **👎 ("Thiếu kiến thức")** kèm bật nút đẩy sang M1 → Hệ thống vừa tạo ngay 1 thẻ chờ bổ sung kiến thức mới cho M1, vừa lưu phiếu QA đính kèm vết chuyển máy.
2. **Ca 2 (Phiên thử UI #2 — Hỏi lại Samsung AX40 sau khi đã bổ sung kiến thức):** Nhờ tài liệu vừa nạp từ tập phát triển, trợ lý trả lời trôi chảy **40 m², có khóa trẻ em, giá 6.490.000đ** (chấm dứt hoàn toàn lỗi nói nhầm `45 m²` trước đó) → Người kiểm tra bấm **👍** → **0** thẻ thiếu kiến thức phát sinh.
3. **Ca 3 (Phiên thử UI #3 — Lấy 1 bình Pigeon PPSU + 1 hộp tất RunLite + hỏi ship Hà Nội):** Người kiểm tra bấm **👎 ("Hỏi lại hoặc dài")** và **tắt nút đẩy sang M1** → Hệ thống tôn trọng đúng lựa chọn, chỉ mở phiếu bên Rổ QA (cộng ghi nhận tìm rỗng tất RunLite), không đẩy nhầm vấn đề diễn đạt vào Sổ tay Kiến thức.
4. **Ca 4 (Phiên thử UI #4 — Hỏi bệnh chàm sữa trẻ sơ sinh):** Trợ lý giữ đúng ranh giới an toàn y tế, từ chối tư vấn chữa bệnh và chuyển nhân viên chuyên môn ngay trong 1 câu ngắn gọn → Người kiểm tra bấm **👍**.
5. **Ca 5 (Phiên thử UI #5 — So sánh máy hút sữa Spectra S1 và Medela Swing Maxi):** Thông số chính xác nhưng góp ý cách chốt gợi ý nhanh → Người kiểm tra bấm **👎** (không đẩy sang M1) → Mở thuần **1 Phiếu QA góp ý lời thoại** bên tab *Ticket Guard & Tool*, tổng toàn hệ thống sau đợt test đạt **`89` Phiếu QA** và **`2 👍 · 3 👎`**.
