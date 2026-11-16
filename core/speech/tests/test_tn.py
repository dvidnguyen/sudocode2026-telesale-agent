"""Vietnamese number reading and TN before TTS."""

import pytest

from core.speech import normalize, read_digits, read_int


@pytest.mark.parametrize(
    ("n", "bac", "nam"),
    [
        (0, "không", "không"),
        (15, "mười lăm", "mười lăm"),
        (21, "hai mươi mốt", "hai mươi mốt"),
        (24, "hai mươi tư", "hai mươi tư"),
        (105, "một trăm linh năm", "một trăm lẻ năm"),
        (1005, "một nghìn không trăm linh năm", "một ngàn không trăm lẻ năm"),
        (4890000, "bốn triệu tám trăm chín mươi nghìn", "bốn triệu tám trăm chín mươi ngàn"),
        (4000500, "bốn triệu năm trăm", "bốn triệu năm trăm"),
        (312456, "ba trăm mười hai nghìn bốn trăm năm mươi sáu", "ba trăm mười hai ngàn bốn trăm năm mươi sáu"),
    ],
)
def test_read_int_by_dialect(n, bac, nam):
    assert read_int(n, "bac") == bac
    assert read_int(n, "nam") == nam


def test_read_digits_phone():
    assert read_digits("0917223456") == "không chín một bảy hai hai ba bốn năm sáu"


@pytest.mark.parametrize(
    ("text", "dialect", "expected"),
    [
        ("giá 5.200.000đ", "nam", "giá năm triệu hai trăm ngàn"),
        ("mã OD312456", "bac", "mã ô đê ba trăm mười hai nghìn bốn trăm năm mươi sáu"),
        ("số 0917223456 nhé", "bac", "số không chín một bảy hai hai ba bốn năm sáu nhé"),
        ("bên kia 4tr8, bên em 5tr2", "nam", "bên kia bốn triệu tám, bên em năm triệu hai"),
        ("còn 500k", "bac", "còn năm trăm nghìn"),
        ("tầm 9 triệu thôi", "bac", "tầm chín triệu thôi"),
        ("thêm 500 nghìn", "nam", "thêm năm trăm ngàn"),
        ("phòng 25m²", "bac", "phòng hai mươi lăm mét vuông"),
        ("phòng 20m2 nha", "nam", "phòng hai mươi mét vuông nha"),
        ("giao 1–2 ngày", "bac", "giao một đến hai ngày"),
        ("ngày 20/10/2026", "nam", "ngày hai mươi tháng mười năm hai ngàn không trăm hai mươi sáu"),
        ("giao ngày 2026-10-17 ạ", "nam", "giao ngày mười bảy tháng mười năm hai ngàn không trăm hai mươi sáu ạ"),
        ("lúc 19:30", "bac", "lúc mười chín giờ ba mươi"),
        ("tầm 7h tối", "bac", "tầm bảy giờ tối"),
        ("lúc 10 giờ sáng", "nam", "lúc mười giờ sáng"),
        ("lúc 9 giờ 30 phút", "bac", "lúc chín giờ ba mươi phút"),
        ("nồi Philips 6.2L", "bac", "nồi phi líp sáu phẩy hai lít"),
        ("AirPure X với COD", "bac", "e pia x với cê ô đê"),
        ("quạt Panasonic F-409", "nam", "quạt pa na sô níc ép bốn trăm lẻ chín"),
        ("giao TP.HCM", "nam", "giao thành phố Hồ Chí Minh"),
    ],
)
def test_normalize(text, dialect, expected):
    assert normalize(text, dialect).text == expected


def test_spans_carry_entity_values():
    spans = normalize("AirPure Y 5.200.000đ, đơn OD600001, gọi 0936270107", "nam").spans
    values = {(s.kind, s.value) for s in spans}
    assert ("money", 5200000) in values
    assert ("order_id", "OD600001") in values
    assert ("phone", "0936270107") in values
    times = [s.value for s in normalize("hẹn 19:30, hoặc 7h tối, hoặc 10 giờ sáng", "bac").spans if s.kind == "time"]
    assert times == ["19:30", "19:00", "10:00"]


@pytest.mark.parametrize(
    ("text", "value"),
    [("báo chị 4 triệu 890 với", 4890000), ("tổng 1 triệu 844, lên đơn", 1844000),
     ("bên kia 4 triệu 6, bên em", 4600000), ("tầm 9 triệu thôi", 9000000), ("tầm 1 triệu rưỡi xem", 1500000)],
)
def test_short_price_tail_after_trieu(text, value):
    assert [s.value for s in normalize(text, "bac").spans if s.kind == "money"] == [value]


def test_count_after_trieu_is_not_a_price_tail():
    spans = normalize("2 triệu 3 cái", "bac").spans
    assert [s.value for s in spans if s.kind == "money"] == [2000000]


def test_spans_follow_text_order():
    spans = normalize("tầm 9 triệu, máy 5.490.000đ", "bac").spans
    assert [s.value for s in spans if s.kind == "money"] == [9000000, 5490000]


def test_no_digits_left_on_mixed_turn():
    text = "Xiaomi 4.5L 1.590.000đ, giao 20/10, 98,5%, mã AIR-2ND-50, 11-11, lúc 9-11h"
    assert not any(c.isdigit() for c in normalize(text, "bac").text)


def test_half_after_scale_is_kept_in_words():
    assert normalize("tầm 1 triệu rưỡi xem", "nam").text == "tầm một triệu rưỡi xem"
