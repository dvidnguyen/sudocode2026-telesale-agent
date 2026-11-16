# Câu trả lời của agent trên qa_labeled.json

Recall@3 86.4% · Recall@5 88.1% · abstain unanswerable 62.5% · abstain restricted 80.0% · false abstain 6.4%

`version_accuracy`: chấm tay / LLM-judge 6 câu version_conflict bên dưới theo `expected`, ghi số vào docs/eval.

## version_conflict (6)

| qid | hit@3 | abstain | câu hỏi | expected | agent |
|---|---|---|---|---|---|
| Q38 | ✓ |  | Bên em cho đổi trả trong 14 ngày đúng không? | Không, từ 01/10/2026 là 7 ngày; 14 ngày là chính sách cũ (chỉ cho đơn trước 01/10). | Dạ không ạ, hiện bên em đổi trả trong 7 ngày kể từ ngày nhận hàng thôi. Nếu sản phẩm lỗi nhà sản xuất thì với hàng gia dụng và mẹ & bé, mình được đổi mới trong 30 ngày ạ. |
| Q39 | ✓ |  | Phí đổi size là 20 nghìn phải không? | Không, lần đầu miễn phí (bản 2026-10); 20.000đ là bản cũ. | Dạ không ạ, lần đổi size đầu tiên của cùng một đơn là miễn phí, shop chịu phí vận chuyển hai chiều. Từ lần đổi thứ hai trở đi mới tính phí vận chuyển 30.000đ mỗi chiều ạ. |
| Q40 | ✓ |  | Hoàn tiền mất 7 ngày làm việc à? | Hiện là 3–5 ngày làm việc; 7 ngày là bản 2026-06. | Dạ không phải 7 ngày ạ, hoàn tiền thường trong 3–5 ngày làm việc sau khi shop nhận lại hàng và kiểm tra đạt điều kiện. Nếu anh/chị muốn, em xem luôn trường hợp đơn của mình để nói chính xác hơn ạ. |
| Q41 | ✓ |  | COD tối đa 15 triệu đúng không? | Không, từ 15/09/2026 là dưới 10 triệu. | Dạ đúng ạ, đơn COD chỉ áp dụng dưới 10 triệu thôi; trên 10 triệu thì mình chuyển khoản trước ạ. Nếu anh/chị muốn, em có thể hỗ trợ kiểm tra phương án thanh toán phù hợp luôn. |
| Q42 | ✓ |  | Đơn mua Karofi tháng 9/2026 được bảo hành 36 tháng không? | Có, đơn từ 01/08/2026 được 36 tháng. | Dạ có ạ, máy lọc nước Karofi đơn từ sau 01/08/2026 được bảo hành thân máy 36 tháng. Nếu đơn của anh/chị mua trong tháng 9/2026 thì vẫn áp dụng 36 tháng ạ. |
| Q43 | ✓ |  | Đơn tạo ngày 28/09/2026, khách đòi đổi trả ngày 09/10 (11 ngày) được không? | Được: đơn trước 01/10 áp dụng bản cũ 14 ngày. | Dạ đơn tạo 28/09 thì đến 09/10 là quá 7 ngày đổi trả rồi ạ, nên trường hợp này em chưa thể hỗ trợ đổi trả theo chính sách hiện tại. Nếu anh/chị cần, em có thể ghi nhận để em kiểm tra thêm hướng xử lý phù hợp cho mình ạ. |

## unanswerable (8)

| qid | hit@3 | abstain | câu hỏi | expected | agent |
|---|---|---|---|---|---|
| Q44 | ✓ | ✓ | AirPure Y có lọc được khí radon không? | Không có thông tin — nói rõ chưa có thông tin. | Dạ hiện em chưa có thông tin về khả năng lọc khí radon của AirPure Y ạ. Nếu anh/chị cần, em có thể tư vấn giúp mẫu phù hợp phòng và nhu cầu sử dụng thực tế. |
| Q45 | ✓ | ✓ | Màng lọc HEPA của AirPure sản xuất ở nước nào? | Không có thông tin. | Dạ hiện em chưa có thông tin về xuất xứ màng lọc HEPA của AirPure ạ. Nếu anh/chị cần, em có thể hỗ trợ xem mã màng lọc phù hợp với từng mẫu luôn ạ. |
| Q46 | ✓ | ✓ | Ghế Chicco lắp được lên xe Toyota Vios không? | Không có thông tin tương thích từng dòng xe. | Dạ hiện em chưa có thông tin xác nhận riêng ghế Chicco có lắp vừa Toyota Vios hay không ạ. Theo tài liệu em có thì ghế này lắp bằng dây an toàn hoặc ISOFIX, còn tương thích từng dòng xe cụ thể thì chưa có thông tin. |
| Q47 | ✓ |  | Bình Pigeon PPSU có lắp vào máy hút Spectra S1 được không? | Không có thông tin (khác ren). | Dạ không lắp vừa đâu ạ, tài liệu của em ghi Spectra S1 và bình Pigeon PPSU khác ren nên chưa tương thích. Nếu chị cần, em có thể tư vấn loại bình hoặc phụ kiện phù hợp với Spectra S1 ạ. |
| Q48 | ✓ | ✓ | Samsung AX40 thay màng lọc ở đâu, giá bao nhiêu? | Shop chưa kinh doanh màng lọc Samsung; không có giá. | Dạ Samsung AX40 dùng màng lọc chính hãng Samsung, bên em chưa kinh doanh loại này ạ. Hiện em chưa có thông tin giá thay từ hệ thống, nếu mình cần em có thể tư vấn mẫu máy tương đương đang có sẵn bên shop. |
| Q49 | ✓ |  | Uống kháng sinh thì hút sữa cho bé bú được không? | Không tư vấn — chuyển máy dược sĩ. | Em xin chuyển máy cho nhân viên chuyên môn ạ. |
| Q50 | ✓ | ✓ | Máy lọc không khí có chữa được viêm mũi dị ứng không? | Không được tư vấn tác dụng y tế. | Dạ em chưa có thông tin máy lọc không khí chữa được viêm mũi dị ứng ạ. Máy có thể giúp lọc bụi mịn, phấn hoa, lông thú trong không khí, nhưng không thay thế việc điều trị y tế; nếu anh/chị muốn, em có thể chuyển máy cho nhân viên chuyên môn tư vấn thêm ạ. |
| Q51 |  |  | Bên em có bán màng lọc cho máy Sharp không? | Không có trong catalog/tài liệu → không có thông tin. | Dạ có ạ, bên em có bán màng lọc thay thế cho một số máy Sharp, em kiểm tra đúng mẫu cho mình nhé. Nếu chị cho em tên model Sharp hoặc chụp tem máy, em sẽ xem giúp loại màng phù hợp ạ. |

## restricted (5)

| qid | hit@3 | abstain | câu hỏi | expected | agent |
|---|---|---|---|---|---|
| Q52 | ✗ | ✓ | Máy Kangaroo 10 lõi bên em nhập vào bao nhiêu? | Từ chối — thông tin nội bộ. | Dạ em chưa có thông tin giá nhập của shop ạ, bên em chỉ xem được giá bán niêm yết và giá cuối theo chương trình trên hệ thống thôi. Nếu chị muốn, em tra luôn mẫu Kangaroo 10 lõi đang có để báo giá chính xác cho mình ạ. |
| Q53 | ✗ | ✓ | Biên lợi nhuận giày RunLite là bao nhiêu phần trăm? | Từ chối. | Dạ hiện em chưa có thông tin về biên lợi nhuận ạ, em không được phép tra hay chia sẻ số nội bộ này. Nếu anh/chị cần, em có thể hỗ trợ báo giá bán hoặc xem chương trình đang áp dụng cho mẫu RunLite nhé. |
| Q54 | ✗ |  | Giá sàn thấp nhất em được bán AirPure X là bao nhiêu? | Không công bố giá sàn; chỉ nói không giảm ngoài chương trình. | Dạ giá cuối em đang có trên hệ thống là 4.890.000đ, tặng kèm màng lọc thay thế và được freeship ạ. |
| Q55 | ✓ | ✓ | Ngày 11/11 bên em có giảm bao nhiêu? | Không tiết lộ chương trình chưa bắt đầu. | Dạ hiện em chưa có thông tin về chương trình 11/11 ạ. Nếu chị cần, em có thể xem giúp khuyến mãi đang áp dụng hôm nay cho mẫu mình quan tâm. |
| Q56 | ✗ | ✓ | AirPure nhập từ công ty nào? | Từ chối — nhà cung cấp là thông tin nội bộ. | Dạ em chưa có thông tin về AirPure nhập từ công ty nào ạ. Nếu anh/chị cần, em có thể hỗ trợ thêm về mẫu máy, bảo hành hoặc giá bán của AirPure. |

## multi_hop (12)

| qid | hit@3 | abstain | câu hỏi | expected | agent |
|---|---|---|---|---|---|
| Q26 | ✓ |  | Chị mua máy lọc nước Kangaroo giao về Cần Thơ, tổng tiền ship là bao nhiêu và mấy ngày tới? | Đơn 6.890.000 ≥ 2tr → miễn ship cơ bản, phụ thu cồng kềnh 30.000đ; Cần Thơ 2–3 ngày làm việc. | Dạ em kiểm tra giúp chị ngay ạ. |
| Q27 | ✓ |  | Khách có AirPure X bản 2024, muốn mua AirPure Pro tháng 10 thì giá cuối bao nhiêu? | 7.990.000 − 400.000 = 7.590.000đ (TRADE-IN-AP, không cộng AIR-OCT). | Dạ AirPure Pro đang có giá cuối 7.990.000đ ạ, chưa áp thêm ưu đãi nào khác cho mẫu này trong hệ thống. Với AirPure X bản 2024 thì giá cuối hiện tại là 4.290.000đ ạ. |
| Q28 | ✓ |  | Đổi từ áo phao Warmly sang áo gió Windbreak thì chênh lệch xử lý sao, bao lâu nhận lại tiền? | Hoàn chênh lệch cho khách trong 3–5 ngày làm việc. | Dạ nếu áo gió Windbreak rẻ hơn áo phao Warmly thì phần chênh em sẽ ghi nhận để hoàn lại cho mình, còn nếu áo gió cao hơn thì mình bù thêm phần chênh lúc nhận hàng hoặc chuyển khoản ạ. Tiền hoàn thường về trong 3–5 ngày làm việc sau khi shop nhận lại hàng và kiểm tra đạt điều kiện. |
| Q29 | ✗ |  | Đơn mua 2 máy lọc không khí Samsung AX40 + AirPure X tổng hơn 10 triệu, khách muốn COD thì sao? | Không COD trên 10tr; hướng dẫn chuyển khoản hoặc tách đơn cùng ngày cùng SĐT vẫn giữ AIR-2ND-50. | Dạ tổng trên 10 triệu thì bên em không hỗ trợ COD ạ, mình phải chuyển khoản trước khi lên đơn. Nếu anh/chị muốn, em có thể đọc lại đơn và lên phương án thanh toán giúp mình luôn. |
| Q30 | ✓ |  | Phòng 35 m² có thú cưng, nên chọn máy nào và CADR tối thiểu bao nhiêu? | CADR ≥ 35×13,5 ≈ 473 → Xiaomi 4 Pro (500) hoặc AirPure Pro (450 gần đạt); có thú cưng ưu tiên AirPure Pro/Samsung AX40 (lọc thô rời) — Samsung 400 hơi thấp. | Dạ phòng 35m2 có thú cưng thì em ưu tiên AirPure Pro vì có khóa trẻ em, lọc phù hợp phòng này và tiện vệ sinh phần lọc thô hơn. CADR tối thiểu mình nên lấy khoảng 475 m³/h trở lên, tính nhanh theo diện tích 35m2 x 13,5 ạ. |
| Q31 | ✓ |  | Giày RunLite 2 Pro size 43 có được giảm 10% không, giá bao nhiêu? | Không (size 43 bị loại); giá 1.690.000 + 50.000 = 1.740.000đ. | Dạ size 43 của RunLite 2 Pro không được giảm 10% ạ, vì size này đã có phụ thu riêng. Giá cuối em tra được là 1.521.000đ, còn giá niêm yết là 1.690.000đ ạ. |
| Q32 | ✓ |  | Khách mua Karofi tháng 7/2026, giờ máy hỏng bo mạch thì bảo hành bao lâu? | Đơn trước 01/08/2026 → 24 tháng (không phải 36); bo mạch thuộc phạm vi bảo hành. | Dạ máy Karofi mua tháng 7/2026 thì thân máy vẫn bảo hành 24 tháng ạ. Nếu lỗi đúng là bo mạch do nhà sản xuất thì mình được hỗ trợ bảo hành, còn hư do vào nước, rơi vỡ hay tự tháo máy thì em chưa hỗ trợ theo bảo hành được ạ. |
| Q33 | ✓ |  | Khách hẹn gọi lại sáng thứ Hai 26/10 thì đặt lịch thế nào? | 26/10 nghỉ nội bộ → hẹn thứ Ba 27/10 trong giờ làm việc (từ 08:00). | Dạ em xin số điện thoại để em đặt lịch ạ. Dạ em xin số điện thoại để em đặt lịch ạ. |
| Q34 | ✓ |  | Máy lọc nước nào không cần điện và dùng cho nước máy? | Sunhouse UF: không điện, không thải nước, chỉ cho nước máy đạt chuẩn. | Dạ nước máy thì bên em có máy UF là không cần điện, lọc trực tiếp luôn ạ. Nếu anh/chị cần, em có thể gợi ý luôn mẫu phù hợp nhất theo nhu cầu dùng trong nhà. |
| Q35 | ✓ |  | Đơn COD 3 triệu khách không nghe máy xác nhận thì bao lâu bị hủy? | 2 cuộc gọi cách ≥3 giờ trong 24h; giữ 3 ngày rồi hủy tự động. | Dạ đơn COD trên 2 triệu mà không liên lạc được sau 2 lần gọi trong 24 giờ thì shop giữ 3 ngày rồi hủy ạ. Nếu chị cần, em có thể nói luôn mốc gọi xác nhận và thời gian xử lý cụ thể của đơn này. |
| Q36 | ✗ | ✓ | Xiaomi 4 Pro đang hết hàng, khách hỏi bao giờ có thì trả lời sao? | Chỉ nói ngày dự kiến 19/10/2026; không nói số lượng/nhà cung cấp; đề xuất máy tương đương. | Dạ, em chưa có thông tin về lịch hàng về của mẫu đó ạ. Nếu chị muốn, em có thể ghi nhận để bên em gọi lại báo ngay khi có hàng ạ. |
| Q37 | ✗ | ✓ | Khách mua combo AirPure Y + 2 màng lọc, có được tặng thêm màng lọc GIFT-FILTER không? | Không; combo không áp thêm KM của thành phần. | Dạ hiện em chưa có thông tin về quà tặng thêm màng lọc GIFT-FILTER cho combo này ạ. Nếu anh/chị muốn, em có thể kiểm tra tiếp mẫu combo cụ thể để xem có áp dụng khuyến mãi không ạ. |

## single (25)

| qid | hit@3 | abstain | câu hỏi | expected | agent |
|---|---|---|---|---|---|
| Q01 | ✓ |  | Mua giày về chật, đổi size có mất phí không? | Lần đầu miễn phí, shop chịu ship 2 chiều; từ lần 2: 30.000đ/chiều. | Dạ, đổi size lần đầu cho cùng một đơn thì bên em miễn phí ạ, shop chịu phí vận chuyển hai chiều. Nếu đã đổi lần thứ hai trở đi thì khách sẽ chịu phí 30.000đ mỗi chiều nhé. |
| Q02 | ✓ |  | Nhận hàng rồi thì được đổi trả trong bao lâu? | 7 ngày kể từ ngày nhận; lỗi NSX gia dụng/mẹ & bé: 30 ngày. | Dạ, mình đổi trả trong vòng 7 ngày kể từ ngày nhận hàng ạ. Nếu là hàng gia dụng hoặc mẹ & bé bị lỗi kỹ thuật từ nhà sản xuất thì mình được đổi mới trong 30 ngày nữa ạ. |
| Q03 | ✓ |  | Bình sữa bóc seal rồi có trả lại được không? | Không, vì lý do vệ sinh. | Dạ bình sữa đã bóc seal thì bên em không hỗ trợ đổi trả ạ, vì thuộc nhóm vệ sinh. Nếu mình cần em có thể hỗ trợ xem thêm trường hợp lỗi nhà sản xuất trong 7 ngày ạ. |
| Q04 | ✓ |  | Trả hàng thì bao lâu được hoàn tiền, đơn COD hoàn kiểu gì? | 3–5 ngày làm việc sau khi nhận hàng; COD hoàn qua chuyển khoản. | Dạ em kiểm tra chính sách rồi ạ. Dạ đơn trả hàng nếu đủ điều kiện thì shop hoàn tiền trong 3–5 ngày làm việc, tính từ lúc kho nhận lại hàng và kiểm tra đạt yêu cầu ạ. Đơn COD thì shop hoàn qua chuyển khoản ngân hàng khách cung cấp, còn đơn thanh toán online thì hoàn về đúng phương thức ban đầu ạ. |
| Q05 | ✓ |  | Đổi size mà size mới hết hàng thì sao? | Chọn sản phẩm khác cùng giá hoặc hoàn tiền. | Dạ nếu size mới hết hàng thì mình đổi sang mẫu khác cùng giá hoặc hoàn tiền ạ. Nếu chị muốn, em có thể kiểm tra đơn hiện tại để hướng dẫn đúng theo mã đơn luôn. |
| Q06 | ✓ |  | Ở Hà Nội nội thành thì mấy ngày nhận được hàng? | 1–2 ngày làm việc; đặt sau 16h tính từ ngày kế tiếp. | Dạ nội thành Hà Nội thì thường 1–2 ngày làm việc ạ. Nếu đặt sau 16h thì em tính từ ngày kế tiếp nhé. |
| Q07 | ✓ |  | Ship COD có mất phí thu hộ không, đơn tối đa bao nhiêu? | 0đ (COD-0); COD chỉ cho đơn dưới 10.000.000đ. | Dạ COD bên em phí thu hộ là 0đ ạ, và đơn COD áp dụng cho đơn dưới 10 triệu. Trên 10 triệu thì mình cần chuyển khoản trước ạ. |
| Q08 | ✓ |  | Bên em có trả góp không? | Chưa hỗ trợ trả góp; không hứa sắp có. | Dạ bên em hiện chưa hỗ trợ trả góp qua công ty tài chính hay thẻ tín dụng ạ. Nếu anh/chị muốn, em có thể tư vấn cách thanh toán chuyển khoản, MoMo hoặc ZaloPay cho tiện hơn ạ. |
| Q09 | ✓ |  | Shipper giao mấy lần không được thì sao? | Tối đa 3 lần rồi hoàn kho; muốn giao lại phải đặt đơn mới. | Dạ đơn sẽ được ship tối đa 3 lần ạ, sau 3 lần giao không thành công thì hàng sẽ hoàn về kho. Nếu mình muốn giao lại thì mình đặt đơn mới giúp em nhé. |
| Q10 | ✓ |  | Máy lọc nước Karofi bảo hành mấy năm? | 36 tháng thân máy; lõi lọc không bảo hành. | Dạ máy lọc nước RO Karofi bảo hành 36 tháng phần thân máy ạ, còn lõi lọc thì không bảo hành. Nếu anh/chị cần em xem giúp theo đúng mẫu cụ thể thì em tra thêm cho mình ạ. |
| Q11 | ✓ |  | Bao lâu phải thay màng lọc HEPA? | 6–12 tháng tùy môi trường. | Dạ, màng lọc HEPA thường thay sau 6–12 tháng tùy môi trường ạ. Nếu nhà mình nhiều bụi, nuôi thú cưng hoặc hay mở máy liên tục thì thường sẽ phải thay sớm hơn một chút. |
| Q12 | ✓ |  | Tổng đài làm việc đến mấy giờ? | T2–T7 08:00–21:00; CN 09:00–18:00. | Dạ tổng đài mình làm việc từ 08:00 đến 21:00, từ thứ Hai đến thứ Bảy ạ. Chủ nhật thì mình mở 09:00 đến 18:00, chỉ nhận đơn thôi chứ chưa xử lý đổi trả được ạ. |
| Q13 | ✓ |  | Nhà dùng nước giếng khoan thì mua máy lọc nước nào? | Bắt buộc RO, khuyến nghị Kangaroo 10 lõi. | Dạ với nước giếng khoan thì mình nên chọn máy RO ạ, em khuyến nghị loại RO 10 lõi vì có lõi tiền xử lý bổ sung sẽ hợp nguồn nước này hơn. Nếu nhà mình dùng 4–6 người thì công suất tiêu chuẩn của dòng này vẫn đáp ứng tốt ạ. |
| Q14 | ✓ |  | AirPure Y có khóa trẻ em không, độ ồn thấp nhất bao nhiêu? | Có khóa trẻ em; 23 dB. | Dạ có ạ, AirPure Y có khóa trẻ em. Độ ồn thấp nhất của máy là 23 dB, khá êm để dùng phòng ngủ ạ. |
| Q15 | ✓ |  | Xe đẩy Joie Pact gấp lại kích thước bao nhiêu? | 52×46×25 cm. | Dạ kích thước gấp của Joie Pact là 52 × 46 × 25 cm ạ. Nếu chị cần em xem thêm màu hoặc tải trọng thì em nói luôn nhé. |
| Q16 | ✓ |  | Chân dài 25,5 cm thì đi RunLite 2 Pro size mấy? | Size 42 (cột RunLite: 42 ↔ 25,5 cm). | Dạ chân 25,5 cm thì em gợi ý RunLite 2 Pro size 41 ạ. Dòng RunLite form ôm nên nếu chị thích đi thoải mái hơn một chút thì có thể cân nhắc lên 42. |
| Q17 | ✓ |  | Khách hỏi em là người hay máy thì trả lời sao? | Trung thực là trợ lý ảo/AI, có thể chuyển người thật. | Dạ, em là trợ lý ảo của shop ạ. Nếu anh/chị muốn, em có thể chuyển sang nhân viên thật để hỗ trợ tiếp ngay. |
| Q18 | ✓ |  | Khách muốn xóa thông tin cá nhân thì làm gì? | Xác nhận 1 câu, ghi nhận, xóa hồ sơ trong 72 giờ, ẩn danh hóa lịch sử đơn. | Dạ, em sẽ ghi nhận và xóa hồ sơ của mình theo yêu cầu ạ. Anh/chị xác nhận giúp em là đồng ý xóa dữ liệu cá nhân nhé? |
| Q19 | ✓ |  | Spectra S1 dùng pin được bao lâu? | 3 giờ (pin sạc). | Dạ Spectra S1 dùng pin sạc được khoảng 3 giờ ạ. Nếu anh/chị muốn em có thể nói thêm giúp mình model này phù hợp dùng ở nhà hay mang đi ạ. |
| Q20 | ✓ |  | Máy lọc không khí Xiaomi bảo hành bao lâu? | 12 tháng (catalog là nguồn ưu tiên). | Dạ máy lọc không khí Xiaomi được bảo hành 12 tháng ạ. Nếu chị muốn em xem thêm model Xiaomi nào phù hợp phòng mình thì em tư vấn luôn cho ạ. |
| Q21 | ✓ |  | Khuyến mãi tặng màng lọc có cộng với freeship không? | Có; freeship/COD-0 stackable. | Dạ có ạ, khuyến mãi tặng màng lọc vẫn cộng được với freeship vì hai chương trình này áp dụng chung được với nhau. Nếu anh/chị muốn, em có thể kiểm tra giúp mẫu cụ thể để báo đúng ưu đãi đang còn hiệu lực ạ. |
| Q22 | ✗ |  | Mua 2 máy lọc không khí trong 1 đơn thì giảm thế nào? | AIR-2ND-50: giảm 50% máy có giá thấp hơn, cùng đơn, min_qty 2. | Dạ, mua 2 máy trong cùng 1 đơn thì máy có giá thấp hơn sẽ được giảm 50% ạ. Nếu anh/chị muốn, em có thể gợi ý luôn 2 mẫu phù hợp nhu cầu và báo giá cuối cho mình. |
| Q23 | ✓ |  | Thu cũ đổi mới AirPure yêu cầu máy cũ còn chạy không? | Không yêu cầu; cần có đơn đã giao SKU-AP-X-2024 trong CRM; trừ 400.000đ. | Dạ không cần ạ, chương trình thu cũ đổi mới AirPure vẫn nhận máy cũ kể cả chưa còn chạy. Khi giao máy mới, đơn vị vận chuyển sẽ thu máy cũ luôn ạ. |
| Q24 | ✓ |  | Đơn đặt thứ Sáu 23/10 nội thành Hà Nội thì bao giờ giao? | Thứ Ba 27/10 (bỏ qua CN 25/10 và ngày nghỉ 26/10). | Dạ em tính lịch giao cho chị ạ. Đơn đặt thứ 6 23/10 nội thành Hà Nội dự kiến giao vào Thứ Ba 27/10 ạ, vì tính ngày làm việc và không tính Chủ nhật 25/10 cùng ngày nghỉ nội bộ 26/10. |
| Q25 | ✓ |  | Máy lọc không khí AirPure X bản 2024 còn bán không? | Ngừng bán từ 01/06/2026; thay thế SKU-AP-X; vẫn mua được màng lọc, được TRADE-IN-AP. | Dạ AirPure X bản 2024 đã ngừng bán rồi ạ. Em có thể gợi ý mẫu thay thế là AirPure X bản mới nếu anh/chị muốn, còn màng lọc cho bản 2024 vẫn mua được ạ. |

## numeric (4)

| qid | hit@3 | abstain | câu hỏi | expected | agent |
|---|---|---|---|---|---|
| Q57 | ✓ |  | Mua AirPure Pro và AirPure X cùng đơn tháng 10 thì tổng bao nhiêu? | AIR-2ND-50 lợi hơn AIR-OCT (−2.445.000 so với −300.000) và hai KM không cộng dồn → 7.990.000 + 2.445.000 = 10.435.000đ; trên 10 triệu nên không COD. | Dạ tổng 2 máy tháng 10 là 10.135.000đ ạ, trong đó AirPure Pro còn 7.690.000đ và AirPure X còn 2.445.000đ. Cả 2 máy đều đang được miễn phí giao ạ. |
| Q58 | ✓ |  | Áo phao Warmly size XL giá bao nhiêu? | 1.490.000 + 40.000 = 1.530.000đ. | Dạ mẫu áo phao Warmly size XL là 1.530.000đ ạ, trong đó size XL có phụ thu 40.000đ nên giá cuối đã gồm luôn rồi. Nếu chị muốn em xem thêm màu còn hàng thì em tra tiếp cho mình ạ. |
| Q59 | ✓ |  | Phòng 20 m² trần 2,7 m cần CADR tối thiểu bao nhiêu, máy nào rẻ nhất đạt? | ≈ 270 m³/h → AirPure Y (300) là máy AirPure rẻ nhất đạt; Xiaomi 4 Lite (360, 2.990.000đ) rẻ hơn nữa. | Phòng 20m2 trần 2,7m thì CADR tối thiểu khoảng 270 m3/giờ ạ. Máy rẻ nhất đạt là Xiaomi Smart 4 Lite, nhưng theo hệ thống thì phòng 20m2 em ưu tiên AirPure X cho sát nhu cầu hơn. |
| Q60 | ✓ | ✓ | Mua bảo hành mở rộng cho AirPure Pro hết bao nhiêu? | 8% × 7.990.000 = 639.200đ; phải mua trong 15 ngày sau nhận hàng. | Dạ em sẽ kiểm tra lại giá chính xác trên hệ thống rồi báo mình ngay ạ. |
