from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo
import pytest

from core.normalization.structured_itn import StructuredITN, parse_spoken_number

VIETNAM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
FIXED_REF = datetime(2026, 11, 12, 10, 0, tzinfo=VIETNAM_TZ)


@pytest.fixture
def itn() -> StructuredITN:
    return StructuredITN(reference_datetime=FIXED_REF)


def test_btc_mandatory_money_cases(itn: StructuredITN) -> None:
    # 1. Bốn triệu tám trăm chín mươi -> 4.890.000
    res1 = itn.normalize("bốn triệu tám trăm chín mươi")
    assert "4.890.000" in res1.text

    # 2. Hai trăm bốn chín k -> 249.000
    res2 = itn.normalize("hai trăm bốn chín k")
    assert "249.000" in res2.text

    # 3. Năm trăm nghìn -> 500.000
    res3 = itn.normalize("năm trăm nghìn")
    assert "500.000" in res3.text

    # 4. Hai triệu rưỡi -> 2.500.000
    res4 = itn.normalize("hai triệu rưỡi")
    assert "2.500.000" in res4.text


def test_phone_normalization(itn: StructuredITN) -> None:
    res = itn.normalize("số điện thoại không chín tám một hai ba bốn năm sáu bảy")
    assert "0981234567" in res.text
    # Must preserve leading 0
    assert not res.text.startswith("981234567")


def test_callback_and_date_with_reference_datetime(itn: StructuredITN) -> None:
    # Ref is 2026-11-12 (Thursday)
    # ngày mai -> 13/11/2026
    res_rel = itn.normalize("ngày mai gọi lại giúp em")
    assert "13/11/2026" in res_rel.text

    # explicit date: mười hai tháng mười một -> 12/11
    res_exp = itn.normalize("mười hai tháng mười một")
    assert "12/11" in res_exp.text

    # time: 9 giờ sáng -> 09:00
    res_time = itn.normalize("hẹn 9 giờ sáng")
    assert "09:00" in res_time.text


def test_quantity_normalization(itn: StructuredITN) -> None:
    res1 = itn.normalize("mua hai sản phẩm")
    assert "mua 2 sản phẩm" in res1.text

    res2 = itn.normalize("lấy ba cái")
    assert "lấy 3 cái" in res2.text


def test_safety_ambiguity_no_blind_transform(itn: StructuredITN) -> None:
    # Normal conversation should not be blindly converted to money
    normal_sentence = "em thấy không có vấn đề gì"
    res = itn.normalize(normal_sentence)
    assert res.text == normal_sentence

    # SKU like SKU-AP-X must not be turned into money
    sku_sentence = "mã đơn OD600001 mã SKU-AP-X"
    res_sku = itn.normalize(sku_sentence)
    assert "OD600001" in res_sku.text
    assert "SKU-AP-X" in res_sku.text
