from core.agent.normalize import normalize_text as n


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
    # Amounts are written out by core.speech ITN (was "4 triệu 890 nghìn"); guard.amounts reads both forms.
    assert n("phòng hai mươi mét vuông") == "phòng 20m2"
    assert n("phòng tầm hai lăm m vuông") == "phòng tầm 25m2"
    assert n("giá bốn triệu tám trăm chín mươi nghìn") == "giá 4.890.000đ"
    assert n("tầm năm triệu thôi") == "tầm 5.000.000đ thôi"
    assert n("một trăm linh năm nghìn") == "105.000đ"
    assert n("ba mươi") == "30"
    assert n("hai mươi mốt") == "21"


def test_asr_style_turns():
    # SAMPLE-06 customer_turns_asr and ASR-style phones / order ids / COD
    assert n("máy lọc không khí xiao mi bốn pờ rô giá bao nhiêu") == "máy lọc không khí Xiaomi Smart 4 Pro giá bao nhiêu"
    assert n("ngân sách anh tầm năm triệu rưỡi thôi") == "ngân sách anh tầm 5.500.000đ thôi"
    assert n("số anh không chín một bảy hai hai ba bốn năm sáu nhé") == "số anh 0917223456 nhé"
    assert n("mã đơn ô đê sáu trăm ngàn không trăm lẻ một") == "mã đơn OD600001"
    assert n("sp nay co ship cod k a") == "sản phẩm nay co ship COD không a"  # a question, not the COD-0 promo


def test_time_words_are_not_numbers():
    assert n("cuối năm anh mua") == "cuối năm anh mua"
    assert n("năm nay chưa mua, năm sau tính") == "năm nay chưa mua, năm sau tính"
    assert n("em tư vấn giúp") == "em tư vấn giúp"
    assert n("không biết nữa, một chút nữa gọi") == "không biết nữa, một chút nữa gọi"
    assert n("thứ năm em gọi, hai mươi lăm tháng mười") == "thứ năm em gọi, 25/10"  # date written by core.speech


def test_place_names_with_number_words_are_kept():
    assert n("giao về 25 Trần Phú, Ba Đình, Hà Nội") == "giao về 25 Trần Phú, Ba Đình, Hà Nội"
    assert n("giao số 5 hai bà trưng hà nội") == "giao số 5 hai bà trưng hà nội"  # ASR lowercase
    assert n("phường Bảy Hiền, Tân Bình") == "phường Bảy Hiền, Tân Bình"
    assert n("chị lấy hai cái, giao Hai Bà Trưng") == "chị lấy 2 cái, giao Hai Bà Trưng"
    assert n("Ba cái nhé em") == "3 cái nhé em"  # sentence start: still a number


def test_units_and_idempotence():
    assert n("20 mét vuông, 25 m2, 12m²") == "20m2, 25m2, 12m2"
    for s in ("phòng hai mươi mét vuông ko shop", "giá bn, đc ko", "4 triệu 890", "[Hệ thống: khách đã nói xong]"):
        assert n(n(s)) == n(s)
    assert n("[Hệ thống: khách đã nói xong và đang chờ.]") == "[Hệ thống: khách đã nói xong và đang chờ.]"
    assert n("") == ""


def test_perceive_masks_a_phone_said_in_words():
    """Normalization runs before PII redaction, so a phone said in words ends up as a vault token."""
    import asyncio

    from langchain_core.messages import HumanMessage

    from core.agent.nodes import make_perceive

    perceive = make_perceive()
    update = asyncio.run(perceive({"messages": [HumanMessage("số anh không chín một bảy hai hai ba bốn năm sáu nhé", id="m1")]}))
    text = update["messages"][0].text
    assert "0917223456" not in text and "[PHONE_1]" in text
    assert update["pii"]
