"""ITN: spoken Vietnamese back to written numbers, codes and names; round trip with TN."""

import random

import pytest

from core.speech import normalize, read_int
from core.speech.entities import extract_entities
from core.speech.itn import itn


@pytest.mark.parametrize(
    ("spoken", "written"),
    [
        # đề C.1 examples
        ("bốn triệu tám trăm chín mươi", "4.890.000đ"),
        ("hai trăm bốn chín k", "249.000đ"),
        # SAMPLE-06 customer_turns_asr
        ("máy lọc không khí xiao mi bốn pờ rô giá bao nhiêu", "máy lọc không khí Xiaomi Smart 4 Pro giá bao nhiêu"),
        ("phòng anh ba mươi lăm mét vuông có được không", "phòng anh 35m² có được không"),
        ("tầm năm triệu rưỡi thôi", "tầm 5.500.000đ thôi"),
        ("nhỉnh hơn mốc chín triệu một chút ạ", "nhỉnh hơn mốc 9.000.000đ một chút ạ"),
        # colloquial money and codes
        ("bên kia bốn triệu tám, bên em năm triệu hai", "bên kia 4.800.000đ, bên em 5.200.000đ"),
        ("tầm một phẩy năm triệu", "tầm 1.500.000đ"),
        ("khoảng một phẩy bảy mươi lăm triệu mà", "khoảng 1.750.000đ mà"),  # TN reads 1,75 triệu this way
        ("tầm một phẩy không năm triệu", "tầm 1.050.000đ"),
        ("mã ô đê sáu trăm ngàn không trăm lẻ một", "mã OD600001"),
        ("số không chín một bảy hai hai ba bốn năm sáu nhé", "số 0917223456 nhé"),
        # dates and times
        ("hẹn bảy giờ tối mai mười sáu tháng mười", "hẹn 19:00 tối mai 16/10"),
        ("giao ngày hai mươi tháng mười năm hai ngàn không trăm hai mươi sáu", "giao ngày 20/10/2026"),
        ("mười giờ rưỡi sáng", "10:30 sáng"),
        ("chín đến mười một giờ", "9-11h"),
        # COD: payment, question, promo code, 0đ fee
        ("thanh toán cê ô đê, có cê ô đê không?", "thanh toán COD, có COD không?"),
        ("freeship, cê ô đê không và tặng", "freeship, COD-0 và tặng"),
        ("cê ô đê không đồng ạ", "COD 0đ ạ"),
        ("có ship cod không a", "có ship COD không a"),
        ("ship cê ô đê không em", "ship COD không em"),
        ("ưu đãi chỉ còn cê ô đê không thôi ạ", "ưu đãi chỉ còn COD-0 thôi ạ"),
        # names
        ("e pia y bảo hành hai mươi tư tháng", "AirPure Y bảo hành hai mươi tư tháng"),
        ("quạt pa na sô níc ép bốn trăm lẻ chín", "quạt Panasonic F-409"),
        # bare small numbers stay as words
        ("hai người một chút, ba món", "hai người một chút, ba món"),
    ],
)
def test_itn(spoken, written):
    assert itn(spoken) == written


@pytest.mark.parametrize("dialect", ["bac", "nam"])
def test_money_round_trip(dialect):
    rng = random.Random(7)
    for _ in range(500):
        value = rng.randrange(1, 100_000) * 1000
        spoken = normalize(f"giá {value:,}đ".replace(",", "."), dialect).text
        assert itn(spoken) == f"giá {value:,}đ".replace(",", "."), spoken


@pytest.mark.parametrize("dialect", ["bac", "nam"])
def test_order_id_and_phone_round_trip(dialect):
    rng = random.Random(11)
    for _ in range(200):
        order = rng.randrange(100_000, 999_999)
        phone = "0" + "".join(str(rng.randrange(10)) for _ in range(9))
        text = f"đơn OD{order}, số {phone}"
        assert itn(normalize(text, dialect).text) == text


def test_entities_from_asr_style_text():
    ents = extract_entities(itn("chị chốt e pia y năm triệu hai trăm ngàn, cê ô đê, gọi chị lúc ba giờ chiều"),
                            "2026-10-15", {"AirPure Y": "SKU-AP-Y"})
    assert ents == {"sku": "SKU-AP-Y", "price_vnd": 5200000, "payment": "COD", "time": "15:00"}


def test_read_int_large_values_round_trip():
    for n in (1005000, 11860000, 600001):
        assert itn(read_int(n, "nam") + " đồng") == f"{n:,}đ".replace(",", ".")
