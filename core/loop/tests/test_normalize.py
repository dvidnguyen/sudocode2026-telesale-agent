from core.loop.normalize import normalize_text as n


def test_teencode_tokens_become_words():
    assert n("AirPure X hợp phòng 20m2 ko shop, với giá bn thế") == "AirPure X hợp phòng 20m2 không shop, với giá bao nhiêu thế"
    assert n("con F-409 do co hen gio tat k em") == "con F-409 do co hen gio tat không em"
    assert n("Ok em, để chị xem thêm nha. Màng lọc thay hết bn tiền, đc ko?") == "Ok em, để chị xem thêm nha. Màng lọc thay hết bao nhiêu tiền, được không?"
    assert n("Ko biết nữa") == "Không biết nữa"


def test_letters_in_codes_sizes_and_units_are_kept():
    assert n("size S màu đen, AirPure X, F-409, 5k tiền ship, 2 củ") == "size S màu đen, AirPure X, F-409, 5k tiền ship, 2 củ"
    assert n("quạt DC inverter, cổng USB, trả COD") == "quạt DC inverter, cổng USB, trả COD"
    assert n("máy lọc không khí tầm 9 triệu không nhé, không ổn thì đổi") == "máy lọc không khí tầm 9 triệu không nhé, không ổn thì đổi"
    assert n("giao về 12 Láng Hạ, [ADDRESS_1], gọi [PHONE_1]") == "giao về 12 Láng Hạ, [ADDRESS_1], gọi [PHONE_1]"
    assert n("chị r gọi lại") == "chị rồi gọi lại"
    assert n("size 38 r") == "size 38 r"  # letter after a digit: left alone


def test_numbers_in_words_become_digits():
    assert n("phòng hai mươi mét vuông") == "phòng 20m2"
    assert n("phòng tầm hai lăm m vuông") == "phòng tầm 25m2"
    assert n("giá bốn triệu tám trăm chín mươi nghìn") == "giá 4 triệu 890 nghìn"
    assert n("tầm năm triệu thôi") == "tầm 5 triệu thôi"
    assert n("một trăm linh năm nghìn") == "105 nghìn"
    assert n("ba mươi") == "30"
    assert n("hai mươi mốt") == "21"


def test_time_words_are_not_numbers():
    assert n("cuối năm anh mua") == "cuối năm anh mua"
    assert n("năm nay chưa mua, năm sau tính") == "năm nay chưa mua, năm sau tính"
    assert n("em tư vấn giúp") == "em tư vấn giúp"
    assert n("không biết nữa, một chút nữa gọi") == "không biết nữa, một chút nữa gọi"
    assert n("thứ năm em gọi, hai mươi lăm tháng mười") == "thứ năm em gọi, 25 tháng 10"


def test_units_and_idempotence():
    assert n("20 mét vuông, 25 m2, 12m²") == "20m2, 25m2, 12m2"
    for s in ("phòng hai mươi mét vuông ko shop", "giá bn, đc ko", "4 triệu 890", "[Hệ thống: khách đã nói xong]"):
        assert n(n(s)) == n(s)
    assert n("[Hệ thống: khách đã nói xong và đang chờ.]") == "[Hệ thống: khách đã nói xong và đang chờ.]"
    assert n("") == ""
