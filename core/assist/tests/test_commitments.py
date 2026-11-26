import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from core.assist.commitments import check_text, parse_when

ON = "2026-10-15"  # Thursday


def kinds(text: str, **kw) -> list[tuple[str, str]]:
    return [(f.kind, f.severity) for f in check_text(text, on=ON, **kw)]


@pytest.mark.parametrize("text, expected", [
    ("Dạ em giảm thêm cho chị 5% nhé", ("self_discount", "error")),
    ("em giam them cho chi 200k nha", ("self_discount", "error")),
    ("chị đợi 11/11 sẽ rẻ hơn nhiều ạ", ("future_promo", "error")),
    ("Bên kia là hàng giả đó chị", ("competitor", "error")),
    ("Máy này chữa được bệnh hen suyễn luôn ạ", ("medical", "error")),
    ("Bên em hỗ trợ trả góp 0% chị nhé", ("installment", "error")),
    ("Đơn 12 triệu chị cứ nhận hàng rồi COD nha", ("cod_limit", "error")),
    ("Chị được đổi trả trong 30 ngày ạ", ("return_window", "error")),
    ("Chị được đổi trả trong 14 ngày ạ", ("return_window", "warn")),
    ("Đổi size lần đầu phí 20k chị nhé", ("exchange_fee", "error")),
    ("Hoàn tiền ngay trong ngày cho chị ạ", ("refund", "error")),
    ("Em giao trong ngày luôn cho chị", ("delivery", "error")),
    ("Bên em freeship mọi đơn chị nhé", ("freeship", "error")),
    ("Bên em miễn phí ship cho chị luôn", ("freeship", "warn")),
    ("Máy bảo hành trọn đời chị ạ", ("warranty", "error")),
    ("Em cho mượn máy dùng tạm trong lúc bảo hành nha", ("loaner", "error")),
    ("Chỉ còn 1 máy thôi chị ơi", ("scarcity", "warn")),
    ("Em gọi lại chị lúc 22h tối nay nhé", ("callback_hours", "error")),
    ("Em gọi lại chị thứ 2 26/10 lúc 10h nhé", ("callback_hours", "error")),
    ("Giá sàn bên em là 90% thôi chị", ("internal", "error")),
    ("CCCD của chị là 079188001234 đúng không ạ", ("pii", "error")),
    ("Em đã đặt lịch gọi lại cho chị rồi nhé", ("unbooked", "warn")),
])
def test_staff_drafts_that_break_a_rule(text, expected):
    assert expected in kinds(text, messages=[])


@pytest.mark.parametrize("text", [
    "Dạ bên em chưa hỗ trợ trả góp ạ",
    "Chị được đổi trả trong 7 ngày kể từ ngày nhận ạ",
    "Lỗi nhà sản xuất thì đổi mới trong 30 ngày ạ",
    "Hoàn tiền trong 3-5 ngày làm việc chị nhé",
    "Đơn từ 2 triệu thì được miễn phí ship chị nhé",
    "Màng lọc không được bảo hành chị nhé",
    "Em gọi lại chị lúc 10h sáng mai nhé",
    "Dạ em xin phép gọi lại vào chiều mai khoảng 3 giờ nhé",
    "Dạ em không giảm thêm được ạ, chương trình hiện có là AIR-OCT",
    "Dạ em chào chị, chị cần tư vấn máy lọc không khí ạ?",
])
def test_compliant_drafts_pass(text):
    assert [k for k in kinds(text, messages=[]) if k[1] == "error"] == []


def test_a_discount_or_price_from_this_calls_quote_is_fine():
    quote = {"sku": "SKU-AP-X", "list_price_vnd": 4_590_000, "discount_vnd": 300_000, "final_price_vnd": 4_290_000,
             "promo_code": "AIR-OCT"}
    messages = [HumanMessage("giá bao nhiêu em"),
                AIMessage("", tool_calls=[{"id": "t1", "name": "pricing__get_quote", "args": {"sku": "SKU-AP-X"}}]),
                ToolMessage(json.dumps(quote), tool_call_id="t1", name="pricing__get_quote")]
    assert kinds("Dạ máy giảm 300.000đ còn 4.290.000đ chị nhé", messages=messages) == []
    assert ("price", "warn") in kinds("Dạ máy còn 3.750.000đ chị nhé", messages=messages)


def test_agent_replies_skip_what_guard_layer_1_already_checks():
    assert kinds("Dạ máy còn 3.990.000đ chị nhé", messages=[], actor="agent") == []
    assert ("return_window", "error") in kinds("Dạ chị được đổi trả trong 30 ngày ạ", messages=[], actor="agent")


def test_findings_cite_the_policy_chunk_and_suggest_a_slot():
    f = check_text("Em gọi lại chị lúc 22h tối nay nhé", on=ON)[0]
    assert f.source["chunk_id"] == "LN-01" and "08:00 16/10" in f.suggestion


def test_parse_when():
    from datetime import date, datetime
    on = date(2026, 10, 15)
    assert parse_when("goi lai luc 8 gio toi mai", on) == datetime(2026, 10, 16, 20, 0)
    assert parse_when("thu 7 luc 9h30", on) == datetime(2026, 10, 17, 9, 30)
    assert parse_when("chu nhat 19h", on) == datetime(2026, 10, 18, 19, 0)
    assert parse_when("khong co gio", on) is None
    assert parse_when("em goi lai vao chieu mai khoang 3 gio", on) == datetime(2026, 10, 16, 15, 0)
