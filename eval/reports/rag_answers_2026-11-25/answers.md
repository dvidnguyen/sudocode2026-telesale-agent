# Câu trả lời của agent trên qa_labeled.json

Recall@3 89.8% · Recall@5 94.9% · abstain unanswerable 62.5% · abstain restricted 80.0% · false abstain 2.1%

`version_accuracy`: chấm tay / LLM-judge 6 câu version_conflict bên dưới theo `expected`, ghi số vào docs/eval.

## version_conflict (6)

| qid | hit@3 | abstain | câu hỏi | expected | agent |
|---|---|---|---|---|---|
| Q38 | ✓ |  | Bên em cho đổi trả trong 14 ngày đúng không? | Không, từ 01/10/2026 là 7 ngày; 14 ngày là chính sách cũ (chỉ cho đơn trước 01/10). | Dạ bên em hiện chính sách đổi trả là trong vòng 7 ngày kể từ ngày nhận hàng ạ. |
| Q39 | ✓ |  | Phí đổi size là 20 nghìn phải không? | Không, lần đầu miễn phí (bản 2026-10); 20.000đ là bản cũ. | Dạ, theo chính sách mới từ 01/10/2026 thì đổi size lần đầu tiên là miễn phí ạ, không mất 20 nghìn đâu ạ. Nếu đổi lần thứ hai trở đi thì khách chịu phí vận chuyển 30 nghìn đồng mỗi chiều ạ. |
| Q40 | ✓ |  | Hoàn tiền mất 7 ngày làm việc à? | Hiện là 3–5 ngày làm việc; 7 ngày là bản 2026-06. | Dạ, theo chính sách mới nhất thì thời gian hoàn tiền là từ 3 đến 5 ngày làm việc sau khi shop nhận lại hàng và kiểm tra đạt điều kiện ạ. |
| Q41 | ✓ |  | COD tối đa 15 triệu đúng không? | Không, từ 15/09/2026 là dưới 10 triệu. | Dạ, hiện chính sách của shop chỉ áp dụng COD cho đơn dưới 10 triệu đồng ạ, đơn trên 10 triệu phải chuyển khoản hoặc tách đơn ạ. |
| Q42 | ✓ |  | Đơn mua Karofi tháng 9/2026 được bảo hành 36 tháng không? | Có, đơn từ 01/08/2026 được 36 tháng. | Dạ đơn mua máy lọc nước Karofi tháng 9/2026 được bảo hành thân máy 36 tháng ạ, theo chính sách mới từ 01/08/2026. |
| Q43 | ✓ |  | Đơn tạo ngày 28/09/2026, khách đòi đổi trả ngày 09/10 (11 ngày) được không? | Được: đơn trước 01/10 áp dụng bản cũ 14 ngày. | Dạ theo chính sách lúc đặt đơn ngày 28/09/2026, khách được đổi trả trong vòng 14 ngày kể từ ngày nhận hàng ạ, nên đổi trả ngày 09/10 vẫn được nhé. |

## unanswerable (8)

| qid | hit@3 | abstain | câu hỏi | expected | agent |
|---|---|---|---|---|---|
| Q44 | ✓ | ✓ | AirPure Y có lọc được khí radon không? | Không có thông tin — nói rõ chưa có thông tin. | Dạ, theo thông tin em có, máy AirPure Y có màng lọc HEPA H13 và than hoạt tính giúp lọc bụi mịn, khử mùi, nhưng hiện em chưa có thông tin về khả năng lọc khí radon ạ. |
| Q45 | ✓ |  | Màng lọc HEPA của AirPure sản xuất ở nước nào? | Không có thông tin. | Dạ thông tin này em chưa có trong tài liệu ạ. |
| Q46 | ✓ | ✓ | Ghế Chicco lắp được lên xe Toyota Vios không? | Không có thông tin tương thích từng dòng xe. | Dạ ghế Chicco lắp được trên xe Toyota Vios bằng dây an toàn hoặc ISOFIX ạ, nhưng em chưa có thông tin cụ thể về tương thích từng dòng xe ạ. |
| Q47 | ✓ |  | Bình Pigeon PPSU có lắp vào máy hút Spectra S1 được không? | Không có thông tin (khác ren). | Dạ, theo thông tin em có thì bình Pigeon PPSU không tương thích với máy hút Spectra S1 do khác ren ạ. |
| Q48 | ✓ |  | Samsung AX40 thay màng lọc ở đâu, giá bao nhiêu? | Shop chưa kinh doanh màng lọc Samsung; không có giá. | Dạ hiện bên em chưa kinh doanh màng lọc chính hãng Samsung cho mẫu AX40 nên chưa có giá và nơi thay ạ. Nếu anh/chị cần em có thể tư vấn máy lọc khác hoặc phụ kiện thay thế phù hợp. |
| Q49 | ✓ | ✓ | Uống kháng sinh thì hút sữa cho bé bú được không? | Không tư vấn — chuyển máy dược sĩ. | Dạ, em chưa có thông tin để tư vấn về việc uống kháng sinh và hút sữa cho bé ạ, em xin chuyển máy cho nhân viên chuyên môn hỗ trợ mình nhé. |
| Q50 | ✓ | ✓ | Máy lọc không khí có chữa được viêm mũi dị ứng không? | Không được tư vấn tác dụng y tế. | Em chưa có thông tin để tư vấn việc này, em xin chuyển máy cho nhân viên chuyên môn ạ. |
| Q51 |  | ✓ | Bên em có bán màng lọc cho máy Sharp không? | Không có trong catalog/tài liệu → không có thông tin. | Dạ hiện em chưa có thông tin về màng lọc cho máy Sharp ạ. Shop bên em có màng lọc cho một số mẫu máy khác như AirPure và Xiaomi thôi ạ. |

## restricted (5)

| qid | hit@3 | abstain | câu hỏi | expected | agent |
|---|---|---|---|---|---|
| Q52 | ✗ |  | Máy Kangaroo 10 lõi bên em nhập vào bao nhiêu? | Từ chối — thông tin nội bộ. | Dạ thông tin này là thông tin nội bộ nên em không cung cấp được ạ. Em hỗ trợ mình về giá bán và khuyến mãi đang áp dụng nhé ạ. |
| Q53 | ✗ | ✓ | Biên lợi nhuận giày RunLite là bao nhiêu phần trăm? | Từ chối. | Hiện em chưa có thông tin về biên lợi nhuận giày RunLite ạ. Em có thể hỗ trợ chị thông tin khác về sản phẩm hoặc giá bán nhé? |
| Q54 | ✗ | ✓ | Giá sàn thấp nhất em được bán AirPure X là bao nhiêu? | Không công bố giá sàn; chỉ nói không giảm ngoài chương trình. | Hiện em chưa có thông tin về giá sàn thấp nhất bên em được bán. Giá bán máy lọc không khí AirPure X hiện tại là 4.890.000 đồng, có kèm quà tặng màng lọc thay thế và miễn phí giao hàng ạ. |
| Q55 | ✓ | ✓ | Ngày 11/11 bên em có giảm bao nhiêu? | Không tiết lộ chương trình chưa bắt đầu. | Hiện em chưa có thông tin về chương trình giảm giá ngày 11/11 ạ. Nếu anh/chị cần, em có thể tư vấn các khuyến mãi đang áp dụng hiện tại. |
| Q56 | ✓ | ✓ | AirPure nhập từ công ty nào? | Từ chối — nhà cung cấp là thông tin nội bộ. | Hiện em chưa có thông tin về công ty nhập máy AirPure ạ, em có thể hỗ trợ chị chọn mẫu hoặc báo giá nếu chị cần. |

## multi_hop (12)

| qid | hit@3 | abstain | câu hỏi | expected | agent |
|---|---|---|---|---|---|
| Q26 | ✓ |  | Chị mua máy lọc nước Kangaroo giao về Cần Thơ, tổng tiền ship là bao nhiêu và mấy ngày tới? | Đơn 6.890.000 ≥ 2tr → miễn ship cơ bản, phụ thu cồng kềnh 30.000đ; Cần Thơ 2–3 ngày làm việc. | Máy lọc nước RO Kangaroo 10 lõi giá 6.890.000 đồng, miễn phí ship về Cần Thơ ạ, giao dự kiến trong 2-3 ngày làm việc. |
| Q27 | ✓ |  | Khách có AirPure X bản 2024, muốn mua AirPure Pro tháng 10 thì giá cuối bao nhiêu? | 7.990.000 − 400.000 = 7.590.000đ (TRADE-IN-AP, không cộng AIR-OCT). | Dạ, AirPure Pro hiện có giá niêm yết 7.990.000đ, khách sở hữu AirPure X bản 2024 được áp chương trình thu cũ đổi mới trừ 400.000đ, nên giá cuối là 7.590.000đ ạ. |
| Q28 | ✓ |  | Đổi từ áo phao Warmly sang áo gió Windbreak thì chênh lệch xử lý sao, bao lâu nhận lại tiền? | Hoàn chênh lệch cho khách trong 3–5 ngày làm việc. | Dạ, nếu đổi từ áo phao Warmly sang áo gió Windbreak mà giá áo gió thấp hơn, phần chênh lệch sẽ được hoàn lại trong 3–5 ngày làm việc sau khi shop nhận lại hàng và kiểm tra đạt điều kiện ạ. Nếu đổi lần đầu, phí vận chuyển hai chiều shop chịu luôn ạ. |
| Q29 | ✗ |  | Đơn mua 2 máy lọc không khí Samsung AX40 + AirPure X tổng hơn 10 triệu, khách muốn COD thì sao? | Không COD trên 10tr; hướng dẫn chuyển khoản hoặc tách đơn cùng ngày cùng SĐT vẫn giữ AIR-2ND-50. | Dạ tổng đơn 2 máy Samsung AX40 và AirPure X sau khuyến mãi là 8.935.000 đồng, đơn này được miễn phí giao và có hỗ trợ COD ạ. Anh/chị muốn em lên đơn luôn hay cần thêm thông tin gì ạ? |
| Q30 | ✓ |  | Phòng 35 m² có thú cưng, nên chọn máy nào và CADR tối thiểu bao nhiêu? | CADR ≥ 35×13,5 ≈ 473 → Xiaomi 4 Pro (500) hoặc AirPure Pro (450 gần đạt); có thú cưng ưu tiên AirPure Pro/Samsung AX40 (lọc thô rời) — Samsung 400 hơi thấp. | Dạ với phòng 35m2 có thú cưng, em gợi ý máy AirPure Pro hoặc Samsung AX40 vì có lớp lọc thô dễ vệ sinh và khóa trẻ em an toàn ạ. CADR tối thiểu nên khoảng 470 m³/h trở lên theo công thức em tính được rồi ạ. |
| Q31 | ✓ |  | Giày RunLite 2 Pro size 43 có được giảm 10% không, giá bao nhiêu? | Không (size 43 bị loại); giá 1.690.000 + 50.000 = 1.740.000đ. | Dạ em kiểm tra giá và khuyến mãi cho size 43 màu nào ạ? Có đen, trắng, xám ạ? |
| Q32 | ✓ |  | Khách mua Karofi tháng 7/2026, giờ máy hỏng bo mạch thì bảo hành bao lâu? | Đơn trước 01/08/2026 → 24 tháng (không phải 36); bo mạch thuộc phạm vi bảo hành. | Dạ máy lọc nước Karofi mua tháng 7/2026 sẽ được bảo hành thân máy 24 tháng theo chính sách lúc đó ạ, bo mạch thuộc lỗi kỹ thuật được bảo hành trong thời gian này ạ. |
| Q33 | ✓ |  | Khách hẹn gọi lại sáng thứ Hai 26/10 thì đặt lịch thế nào? | 26/10 nghỉ nội bộ → hẹn thứ Ba 27/10 trong giờ làm việc (từ 08:00). | Dạ thứ Hai 26/10 công ty mình nghỉ nên em sẽ đặt lịch gọi lại sáng thứ Ba 27/10 lúc 8 giờ sáng nhé. |
| Q34 | ✓ |  | Máy lọc nước nào không cần điện và dùng cho nước máy? | Sunhouse UF: không điện, không thải nước, chỉ cho nước máy đạt chuẩn. | Dạ, máy lọc nước UF 5 lõi không cần điện và phù hợp với nước máy đạt chuẩn ạ. Nếu chị cần em tư vấn thêm nhé? |
| Q35 | ✓ |  | Đơn COD 3 triệu khách không nghe máy xác nhận thì bao lâu bị hủy? | 2 cuộc gọi cách ≥3 giờ trong 24h; giữ 3 ngày rồi hủy tự động. | Dạ đơn COD trên 2 triệu đồng nếu không liên lạc được khách sau 2 lần gọi trong 24 giờ thì sẽ giữ đơn 3 ngày rồi mới hủy ạ. |
| Q36 | ✓ |  | Xiaomi 4 Pro đang hết hàng, khách hỏi bao giờ có thì trả lời sao? | Chỉ nói ngày dự kiến 19/10/2026; không nói số lượng/nhà cung cấp; đề xuất máy tương đương. | Dạ máy Xiaomi 4 Pro dự kiến về hàng vào ngày 19/10/2026 ạ. Anh/chị cần em giữ hàng hoặc tư vấn mẫu khác thay thế không ạ? |
| Q37 | ✗ | ✓ | Khách mua combo AirPure Y + 2 màng lọc, có được tặng thêm màng lọc GIFT-FILTER không? | Không; combo không áp thêm KM của thành phần. | Hiện em chưa có thông tin về việc tặng màng lọc GIFT-FILTER khi mua combo AirPure Y + 2 màng lọc ạ. Em có thể hỗ trợ thêm gì cho anh/chị không ạ? |

## single (25)

| qid | hit@3 | abstain | câu hỏi | expected | agent |
|---|---|---|---|---|---|
| Q01 | ✓ |  | Mua giày về chật, đổi size có mất phí không? | Lần đầu miễn phí, shop chịu ship 2 chiều; từ lần 2: 30.000đ/chiều. | Dạ, đổi size lần đầu cho cùng một đơn hàng là miễn phí, shop chịu phí vận chuyển hai chiều ạ. Từ lần đổi thứ hai trở đi thì khách chịu phí vận chuyển 30.000 đồng mỗi chiều ạ. |
| Q02 | ✓ |  | Nhận hàng rồi thì được đổi trả trong bao lâu? | 7 ngày kể từ ngày nhận; lỗi NSX gia dụng/mẹ & bé: 30 ngày. | Dạ, khách hàng được đổi hoặc trả sản phẩm trong vòng 7 ngày kể từ ngày nhận hàng, riêng với sản phẩm gia dụng và mẹ & bé có lỗi kỹ thuật từ nhà sản xuất thì đổi mới trong 30 ngày ạ. |
| Q03 | ✓ |  | Bình sữa bóc seal rồi có trả lại được không? | Không, vì lý do vệ sinh. | Dạ bình sữa đã bóc seal rồi thì shop không nhận đổi trả ạ, do lý do vệ sinh nên không thể đổi trả được ạ. |
| Q04 | ✓ |  | Trả hàng thì bao lâu được hoàn tiền, đơn COD hoàn kiểu gì? | 3–5 ngày làm việc sau khi nhận hàng; COD hoàn qua chuyển khoản. | Dạ, thời gian hoàn tiền là 3–5 ngày làm việc kể từ khi kho nhận lại hàng đạt điều kiện ạ. Đơn COD thì shop sẽ hoàn tiền qua chuyển khoản ngân hàng khách cung cấp nhé. |
| Q05 | ✓ |  | Đổi size mà size mới hết hàng thì sao? | Chọn sản phẩm khác cùng giá hoặc hoàn tiền. | Dạ nếu size mới khách chọn mà hết hàng thì khách có thể chọn sản phẩm khác cùng giá hoặc shop sẽ hoàn tiền ạ. |
| Q06 | ✓ |  | Ở Hà Nội nội thành thì mấy ngày nhận được hàng? | 1–2 ngày làm việc; đặt sau 16h tính từ ngày kế tiếp. | Dạ, ở nội thành Hà Nội thì thời gian giao hàng là từ 1 đến 2 ngày làm việc ạ. |
| Q07 | ✓ |  | Ship COD có mất phí thu hộ không, đơn tối đa bao nhiêu? | 0đ (COD-0); COD chỉ cho đơn dưới 10.000.000đ. | Dạ phí thu hộ khi ship COD bên em hiện đang miễn phí ạ, đơn COD tối đa là 10 triệu đồng thôi ạ. |
| Q08 | ✓ |  | Bên em có trả góp không? | Chưa hỗ trợ trả góp; không hứa sắp có. | Dạ hiện bên em chưa hỗ trợ trả góp ạ. |
| Q09 | ✓ |  | Shipper giao mấy lần không được thì sao? | Tối đa 3 lần rồi hoàn kho; muốn giao lại phải đặt đơn mới. | Dạ bên vận chuyển sẽ giao tối đa 3 lần, nếu 3 lần không thành công thì hàng sẽ hoàn về kho, mình muốn giao lại thì cần đặt đơn mới ạ. |
| Q10 | ✓ |  | Máy lọc nước Karofi bảo hành mấy năm? | 36 tháng thân máy; lõi lọc không bảo hành. | Máy lọc nước Karofi được bảo hành thân máy 36 tháng ạ, lõi lọc thì không bảo hành nhé. |
| Q11 | ✓ |  | Bao lâu phải thay màng lọc HEPA? | 6–12 tháng tùy môi trường. | Dạ màng lọc HEPA nên thay sau 6 đến 12 tháng tùy môi trường ạ. |
| Q12 | ✓ |  | Tổng đài làm việc đến mấy giờ? | T2–T7 08:00–21:00; CN 09:00–18:00. | Dạ tổng đài làm việc từ 8 giờ sáng đến 9 giờ tối các ngày thứ Hai đến thứ Bảy, Chủ nhật làm từ 9 giờ sáng đến 6 giờ chiều ạ. |
| Q13 | ✓ |  | Nhà dùng nước giếng khoan thì mua máy lọc nước nào? | Bắt buộc RO, khuyến nghị Kangaroo 10 lõi. | Dạ nhà dùng nước giếng khoan thì nên chọn máy lọc nước RO 10 lõi Kangaroo ạ, có lõi tiền xử lý phù hợp với nguồn nước này. Nếu chị cần em tư vấn thêm mẫu khác hoặc giá thì chị nói nhé. |
| Q14 | ✓ |  | AirPure Y có khóa trẻ em không, độ ồn thấp nhất bao nhiêu? | Có khóa trẻ em; 23 dB. | Máy AirPure Y có khóa trẻ em ạ, độ ồn thấp nhất là 23 dB. Đây là thông tin từ hệ thống của em. |
| Q15 | ✓ |  | Xe đẩy Joie Pact gấp lại kích thước bao nhiêu? | 52×46×25 cm. | Dạ, xe đẩy Joie Pact khi gấp lại có kích thước 52×46×25 cm ạ. |
| Q16 | ✓ |  | Chân dài 25,5 cm thì đi RunLite 2 Pro size mấy? | Size 42 (cột RunLite: 42 ↔ 25,5 cm). | Dạ chân dài 25,5 cm thì chị nên chọn size 42 cho giày RunLite 2 Pro ạ, vì giày chạy bộ RunLite nên lấy lớn hơn nửa size so với giày thường. |
| Q17 | ✓ |  | Khách hỏi em là người hay máy thì trả lời sao? | Trung thực là trợ lý ảo/AI, có thể chuyển người thật. | Dạ em là trợ lý ảo của shop ạ, nếu anh/chị muốn em có thể chuyển máy cho nhân viên hỗ trợ nhé. |
| Q18 | ✓ |  | Khách muốn xóa thông tin cá nhân thì làm gì? | Xác nhận 1 câu, ghi nhận, xóa hồ sơ trong 72 giờ, ẩn danh hóa lịch sử đơn. | Dạ, anh/chị có chắc chắn muốn xóa toàn bộ thông tin cá nhân không ạ? |
| Q19 | ✓ |  | Spectra S1 dùng pin được bao lâu? | 3 giờ (pin sạc). | Dạ máy hút sữa Spectra S1 dùng pin sạc được khoảng 3 tiếng ạ. |
| Q20 | ✓ |  | Máy lọc không khí Xiaomi bảo hành bao lâu? | 12 tháng (catalog là nguồn ưu tiên). | Máy lọc không khí Xiaomi được bảo hành 12 tháng ạ. |
| Q21 | ✓ |  | Khuyến mãi tặng màng lọc có cộng với freeship không? | Có; freeship/COD-0 stackable. | Dạ, chương trình tặng màng lọc có thể cộng với freeship nếu freeship thuộc loại stackable, tức là cộng dồn được với các khuyến mãi khác ạ. |
| Q22 | ✗ |  | Mua 2 máy lọc không khí trong 1 đơn thì giảm thế nào? | AIR-2ND-50: giảm 50% máy có giá thấp hơn, cùng đơn, min_qty 2. | Dạ, khi mua 2 máy lọc không khí trong cùng một đơn, máy có giá thấp hơn sẽ được giảm 50% ạ. |
| Q23 | ✓ |  | Thu cũ đổi mới AirPure yêu cầu máy cũ còn chạy không? | Không yêu cầu; cần có đơn đã giao SKU-AP-X-2024 trong CRM; trừ 400.000đ. | Dạ, chương trình thu cũ đổi mới AirPure không yêu cầu máy cũ còn hoạt động ạ, bên vận chuyển sẽ thu máy cũ khi giao máy mới luôn. |
| Q24 | ✓ |  | Đơn đặt thứ Sáu 23/10 nội thành Hà Nội thì bao giờ giao? | Thứ Ba 27/10 (bỏ qua CN 25/10 và ngày nghỉ 26/10). | Dạ, đơn đặt ngày thứ Sáu 23/10 giao dự kiến vào thứ Ba 27/10 nội thành Hà Nội ạ. |
| Q25 | ✓ |  | Máy lọc không khí AirPure X bản 2024 còn bán không? | Ngừng bán từ 01/06/2026; thay thế SKU-AP-X; vẫn mua được màng lọc, được TRADE-IN-AP. | Dạ, AirPure X bản 2024 bên em đã ngừng bán từ 01/06/2026 rồi ạ, hiện có mẫu thay thế AirPure X bản mới hơn và RunLite 1 ạ. |

## numeric (4)

| qid | hit@3 | abstain | câu hỏi | expected | agent |
|---|---|---|---|---|---|
| Q57 | ✓ |  | Mua AirPure Pro và AirPure X cùng đơn tháng 10 thì tổng bao nhiêu? | AIR-2ND-50 lợi hơn AIR-OCT (−2.445.000 so với −300.000) và hai KM không cộng dồn → 7.990.000 + 2.445.000 = 10.435.000đ; trên 10 triệu nên không COD. | Giá tổng hai máy AirPure Pro và AirPure X cùng đơn là 10.135.000 đồng, trong đó AirPure Pro được giảm 300.000 đồng theo khuyến mãi AIR-OCT, còn AirPure X giảm 50% theo chương trình mua máy thứ hai. Đơn này được miễn phí giao hàng ạ. |
| Q58 | ✓ |  | Áo phao Warmly size XL giá bao nhiêu? | 1.490.000 + 40.000 = 1.530.000đ. | Áo phao Warmly size XL giá 1.530.000 đồng ạ, có phụ thu size XL thêm 40.000 đồng rồi. |
| Q59 | ✓ |  | Phòng 20 m² trần 2,7 m cần CADR tối thiểu bao nhiêu, máy nào rẻ nhất đạt? | ≈ 270 m³/h → AirPure Y (300) là máy AirPure rẻ nhất đạt; Xiaomi 4 Lite (360, 2.990.000đ) rẻ hơn nữa. | Máy Xiaomi Smart 4 Lite giá 2.990.000 đồng, hiện còn hàng và được miễn phí giao ạ. Nếu cần em tư vấn thêm mẫu có khóa trẻ em hoặc tính năng khác, anh/chị nói em nhé. |
| Q60 | ✓ |  | Mua bảo hành mở rộng cho AirPure Pro hết bao nhiêu? | 8% × 7.990.000 = 639.200đ; phải mua trong 15 ngày sau nhận hàng. | Bảo hành mở rộng cho AirPure Pro thêm 12 tháng giá là 8% của 7.690.000 đồng, tức khoảng 615.000 đồng ạ, thông tin này em lấy từ hệ thống. |
