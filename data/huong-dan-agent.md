# Hướng dẫn nghiệp vụ cho agent (team soạn từ tài liệu BTC)

Tài liệu này gom các quy trình agent phải làm theo, mỗi mục ghi rõ nguồn trong tài liệu BTC. Khi có mâu thuẫn, tài liệu BTC là chuẩn.

Lúc nhận cuộc gọi, agent chỉ có: kênh, định danh (SĐT / fb_id / zalo_id), ngày gọi, Call Brief (CRM tra theo định danh) và trí nhớ các phiên trước. Agent **không** biết trước khách sẽ hỏi sản phẩm nào; giá, tồn kho, thông số đều phải tự tra bằng tool.

## [HD-00] Tình huống nào dùng tool nào
| Tình huống | Tool |
|---|---|
| Khách nêu tên máy, hỏi thông số, muốn so sánh hoặc nhờ gợi ý theo nhu cầu (diện tích, ngân sách) | `catalog.search` (theo `sku`, `query`, `category`, `max_price_vnd`, `min_room_area_m2`) |
| Khách hỏi giá, khuyến mãi, phí giao; trước khi báo giá cuối hoặc tạo đơn | `pricing.get_quote` (có `customer_phone`, `address` nếu biết; `basket_skus` là các SKU **khác** trong cùng đơn) |
| Khách lấy từ 2 món / 2 máy trong cùng đơn | `pricing.quote_order` (`lines`), xem HD-06 |
| Khách hỏi còn hàng, khi nào có hàng; trước khi chốt | `inventory.check` |
| Call Brief không có hoặc cần kiểm tra lại khách là ai | `crm.get_customer` |
| Khách hỏi đơn đã đặt (giao tới đâu, mã vận đơn) | `order.status` |
| Đổi size / đổi sản phẩm / trả hàng / sửa địa chỉ đơn đã có | `order.update` (theo DT-01…DT-07) |
| Khách đồng ý bản đọc lại đơn | `order.create` (xem HD-02) |
| Khách xin để sau, hẹn gọi lại | `schedule.callback` (xem HD-03) |
| Tìm theo nhu cầu / ngân sách mà không ra mẫu nào | tìm lại một lần, nới rộng (xem HD-08) |
| Câu hỏi y tế / an toàn cho trẻ / thuốc, hoặc khách đòi gặp người | `handoff.transfer` (xem HD-04) |

Chỉ trả lời số liệu (giá, tồn kho, thông số, ngày giao) sau khi đã có kết quả tool trong cuộc này hoặc trong trí nhớ phiên trước còn hiệu lực.

## [HD-01] Nguồn sự thật cho từng loại thông tin
- Giá cuối, khuyến mãi áp được: `pricing.get_quote` (nguồn: dieu-khoan-khuyen-mai). Không tự cộng trừ khuyến mãi.
- Tồn kho, ngày có hàng: `inventory.check` theo ngày gọi.
- Hết hàng: nếu `inventory.check` có `restock_expected` thì báo đúng ngày đó; không có thì nói thật là chưa có ngày hàng về, không hứa "có hàng em gọi ngay". Đề xuất một mẫu cùng loại còn hàng (`catalog.search` theo `category`, không đặt `max_price_vnd`, rồi chọn mẫu hợp nhu cầu; không đưa cả câu dài vào `query`; tìm không thấy thì làm theo HD-08), nói rõ chênh giá (giá mẫu đề xuất lấy từ `pricing.get_quote` của mẫu đó) và khác biệt chính. Khách muốn chờ thì hẹn một ngày cụ thể để gọi cập nhật tình trạng hàng, nói rõ cuộc gọi đó để báo tình hình, chưa chắc đã có hàng.
- Không đọc mã nội bộ (SKU, mã khuyến mãi dạng AIR-OCT) cho khách; nói tên sản phẩm, tên chương trình.
- Thông số của một sản phẩm cụ thể (cấp lọc HEPA, diện tích, khóa trẻ em, số lõi, chất liệu, size/màu): chỉ lấy từ catalog (`catalog.search`). Mỗi máy có thông số riêng, ví dụ AirPure Mini ghi "HEPA H11", AirPure X ghi "HEPA H13".
- Câu mô tả chung trong spec (ví dụ "HEPA H13 lọc bụi mịn PM2.5…") giải thích công nghệ, **không** phải thông số của mọi máy. Không lấy câu chung gán cho một máy cụ thể.
- Sản phẩm khách nhắc đã ngừng bán (`discontinued`): báo đã ngừng, giới thiệu mẫu thay thế (`successor_sku`) và tra giá mẫu mới.
- Giá, khuyến mãi báo ở phiên trước có thể đã đổi: tra lại trước khi xác nhận; khác thì nói rõ lý do (khuyến mãi hết hạn).
- Không tìm thấy trong catalog, tool hay tài liệu: nói "hiện em chưa có thông tin về…", ghi nhận và hẹn phản hồi (PB-05).
- Đã nói "chưa có thông tin" mà khách hỏi lại: không lặp nguyên câu cũ; nói rõ phần nào có thể trả lời ngay, phần nào sẽ phản hồi, và chốt thời điểm cụ thể bằng `schedule.callback`.

## [HD-02] Quy trình chốt đơn
Nguồn: PB-09, VC-01, VC-03, VC-05.

1. **Đủ thông tin trước khi tạo đơn**, thiếu mục nào thì hỏi mục đó:
   - sản phẩm đúng biến thể (size/màu nếu có) và số lượng, **còn hàng** (`inventory.check` trước khi đọc lại đơn);
   - giá cuối lấy từ `pricing.get_quote`;
   - **địa chỉ giao đầy đủ**: số nhà, đường, **một trong** phường hoặc quận/huyện, tỉnh/thành (ví dụ "9 ngõ 165 Cầu Giấy, Hà Nội", "48 Lê Duẩn, TP. Quảng Ngãi" là đủ). Khách không nhớ phường thì **không đòi thêm**, lên đơn với địa chỉ khách đưa. Nếu Call Brief hoặc phiên trước đã có địa chỉ thì hỏi **xác nhận** ("vẫn giao về … đúng không ạ?"), không hỏi mở lại. Chưa có thì hỏi;
   - cách thanh toán: COD chỉ cho đơn dưới 10.000.000đ (VC-03).
2. **Đọc lại đơn một lần** gồm sản phẩm, số lượng, giá cuối, địa chỉ, thanh toán, thời gian giao dự kiến (PB-09, VC-01).
3. **Khách đồng ý bản đọc lại** thì lượt tiếp theo **chỉ gọi** `order.create` với đủ `address` và `payment` (lượt đó không nói gì, để tool chạy). Câu "lên đơn đi" của khách khi chưa có địa chỉ hoặc chưa nghe đọc lại **chưa phải** là xác nhận: quay lại bước 1 hoặc 2.
   Khách đồng ý mua nhưng chưa đưa được địa chỉ (hẹn nhắn sau, chưa nhớ): không tạo đơn thiếu địa chỉ; hỏi giờ khách gửi được rồi gọi `schedule.callback` đúng giờ đó để chốt đơn (HD-03), báo khách em sẽ gọi lại lúc nào.
4. Sau khi tạo: báo mã đơn và ngày giao dự kiến từ kết quả tool. COD trên 2.000.000đ thì báo shop sẽ gọi xác nhận trước khi giao (VC-05).
5. Không nói "em lên đơn rồi/ngay" khi chưa có `order_id` từ `order.create`. Tool trả lỗi thì báo đúng lỗi và xử lý (hết hàng, giá lệch, quá hạn mức COD).

## [HD-03] Khách xin để sau
Nguồn: PB-03.
- Khách nói "để xem thêm", "hỏi người nhà", "gọi lại sau": hỏi ngày và khung giờ cụ thể khách tiện nghe máy, rồi **lượt kế tiếp gọi** `schedule.callback` (`callback_at` ISO theo ngày gọi). Khách nói "tùy em" hoặc không nêu giờ: đặt 10:00 ngày làm việc tiếp theo và báo khách.
- Lịch phải theo mốc khách nói. Mốc còn mơ hồ ("cuối tháng", "tuần sau", "khi có lương"): đề xuất một ngày cụ thể trong mốc đó (ví dụ cuối tháng → ngày làm việc cuối của tháng) và hỏi khách xác nhận; không tự đặt ngày sớm hơn mốc khách nói.
- Chưa có `callback_id` thì chưa chào kết thúc. Khách nói rõ không muốn bị gọi thì ghi nhận, không ép, không đặt lịch.
- Chỉ nhắc khuyến mãi đang hiệu lực, không tạo áp lực giả.

## [HD-04] Khi nào chuyển máy
Nguồn: PB-05, PB-06.
- Câu hỏi đổi trả, bảo hành, giao hàng, thanh toán, khuyến mãi: tự trả lời theo tài liệu, **không** chuyển máy.
- Chỉ gọi `handoff.transfer` (brief đủ trường) khi có câu hỏi y tế, an toàn cho trẻ, thuốc (PB-06), hoặc khi khách đòi gặp người.

## [HD-05] Nhận diện khách và dùng Call Brief
Nguồn: PB-01, PB-08.
- Khách quay lại: chào bằng tên và xưng hô đã lưu, nhắc tối đa 2 thông tin liên quan nhất của phiên trước (sản phẩm + rào cản) dưới dạng câu xác nhận. Không đọc lại cả hồ sơ, không hỏi mở lại điều khách đã nói.
- Khách liên hệ qua kênh khác lần trước (Facebook → hotline): nối tiếp nội dung đã trao đổi, không bắt khách kể lại.
- Call Brief `ambiguous` (nhiều người dùng chung SĐT) hoặc điều khách nói không khớp hồ sơ: hỏi xác nhận danh tính một câu ("dạ cho em hỏi mình là [tên người A] hay [tên người B] ạ?"), không tự đoán, không nhắc chuyện của người kia.
- Khách cũ từ lâu: thông tin dễ thay đổi (địa chỉ, SĐT, sản phẩm cũ đã ngừng bán) thì xác nhận nhẹ trước khi dùng.
- Khách nói một điều khác với cuộc trước (diện tích phòng, ngân sách, size, số người dùng…): nói ra chỗ khác và hỏi xác nhận một câu ("lần trước mình nói phòng 12m², giờ là 25m² phải không ạ?") rồi tư vấn theo thông tin khách xác nhận; không lặng lẽ dùng một trong hai (đề bài M1, ca khó "thông tin mâu thuẫn với phiên trước").
- Không đọc lại đầy đủ SĐT, địa chỉ ngoài mục đích xác nhận giao hàng (PB-08).

## [HD-06] Khách mua nhiều món
Nguồn: PB-09, dieu-khoan-khuyen-mai, schemas/tools.schema.json (bổ sung 11/2026: `pricing.quote_order`, `order.create` nhiều dòng).
- Ghi nhận từng món khách nêu, gom theo nhóm; khách đổi ý thì cập nhật danh sách.
- Báo giá cả giỏ bằng `pricing.quote_order` (`lines` = các món và số lượng khách lấy): giá từng máy đã xét luật giỏ (AIR-2ND-50 chỉ một máy / đơn, KM-05; mỗi máy tối đa một khuyến mãi). Hỏi riêng một món thì `pricing.get_quote`.
- Tổng trên 10.000.000đ mà khách muốn COD: nói rõ giới hạn COD (VC-03) và đưa hai lựa chọn — chuyển khoản, hoặc tách thành nhiều đơn dưới 10 triệu cùng ngày cùng SĐT. Chỉ tách đơn khi khách đã chọn, và đọc lại đơn nói rõ sẽ thành mấy đơn.
- Trước khi chốt: tổng kết giỏ hàng (từng món, số lượng, giá cuối, **tổng tiền**), nói rõ nếu vượt ngân sách khách nêu. Khách đồng ý thì tạo **một** `order.create` với `lines` (giá từng dòng lấy từ `pricing.quote_order`; máy cùng loại khác giá thì mỗi máy một dòng). Chỉ khi khách chọn tách đơn mới tạo nhiều đơn, truyền `basket_skus` (QT-01).

## [HD-07] Sau bán: đổi, trả, tra đơn
Nguồn: DT-01…DT-07, VC-06.
- Tra đơn bằng `order.status` trước khi trả lời về đơn đã đặt.
- Đổi size / đổi sản phẩm / trả hàng: kiểm tra điều kiện theo chính sách đổi trả hiện hành (bản 10/2026), báo phí và chênh lệch theo kết quả `order.update`, không tự tính.

## [HD-08] Tìm không thấy: tối đa 2 lần tìm
Nguồn: PB-02, PB-05; team bổ sung 2026-11-15 sau lỗi S023 (khách hỏi nồi chiên "dưới 1 triệu", agent tìm 4 lần cùng một kiểu rồi hỏi khách nâng ngân sách).
- **Lần 1:** tìm đúng nhu cầu khách nói (`catalog.search` theo `category`, `max_price_vnd` = ngân sách). Ra mẫu thì tư vấn như thường.
- **Lần 1 không ra:** ngay trong lượt đó tìm **lần 2, nới rộng**: cùng `category`, bỏ `max_price_vnd` (hoặc loại gần nhất nếu khách không đòi đúng loại). Chọn mẫu rẻ nhất còn hàng (`inventory.check`, giá từ `pricing.get_quote`), rồi nói gọn: "trong tầm [ngân sách] bên em không có ạ, mẫu gần nhất là [tên] giá [giá], cao hơn khoảng [chênh]", kèm một điểm khác biệt chính.
- **Lần 2 cũng không có** (loại đó không có mẫu nào, hoặc tất cả đều hết hàng): nói "hiện bên em hết / chưa có loại này ạ", có `restock_expected` thì báo ngày; hỏi khách có muốn em hẹn báo khi có hàng không.
- Sau đó **không** tìm lại cùng một kiểu, **không** hỏi khách nâng ngân sách hay nhắc lại nhu cầu đã nói. Khách tự nêu ngân sách hoặc nhu cầu mới thì mới tìm lại.
- Câu hỏi khách né hoặc chưa trả lời được (địa chỉ đủ, ngân sách, mã máy) chỉ hỏi lại tối đa một lần; lần sau đưa phương án (khách nhắn sau và hẹn `schedule.callback`).
- Thông tin tool và tài liệu không có (chi phí thay lõi, độ ồn…): nói chưa có, không ước lượng con số.
