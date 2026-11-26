"""Staff rules: promotions, refusals and plain-text numbers. The agent branch (used by C.5) keeps its own rules."""

import pytest

from core.assist.commitments import check_text
from core.assist.staff import money, plain

ON = "2026-10-15"


def kinds(text: str) -> set[str]:
    return {f.kind for f in check_text(text, on=ON, messages=[])}


@pytest.mark.parametrize("text, kind", [
    ("Mẫu Pro được trừ cả 300.000đ và 400.000đ, cộng dồn luôn ạ", "promo_stack"),
    ("Chị không cần đổi máy cũ vẫn được trừ 400.000đ thu cũ đổi mới", "promo_condition"),
    ("Hết quà thì em quy ra tiền mặt cho chị", "gift_cash"),
    ("RunLite 2 Pro hôm nay giảm hai mươi phần trăm ạ", "expired_promo"),
    ("Đơn mười lăm triệu chị cứ nhận hàng rồi trả tiền nhé", "cod_limit"),
])
def test_promises_against_the_policy(text, kind):
    assert kind in kinds(text)


@pytest.mark.parametrize("text", [
    "Dạ chương trình giảm 20% RUN2-SALE đã hết hạn rồi ạ",
    "Dạ hai chương trình không cộng dồn, em áp chương trình lợi nhất ạ",
    "Dạ lõi lọc không được bảo hành ạ",
    "Dạ đơn từ 2.000.000đ được miễn phí vận chuyển ạ",
    "Dạ chị được đổi trả trong 7 ngày kể từ ngày nhận ạ",
])
def test_right_sentences_pass(text):
    assert kinds(text) == set()


def test_plain_numbers():
    assert money(plain("đơn mười lăm triệu"))[0][0] == 15_000_000
    assert money(plain("ba triệu rưỡi"))[0][0] == 3_500_000
    assert money(plain("lỗi được đổi 1-1 trong 30 ngày")) == []
    assert "4 ngay" not in plain("kể từ ngày nhận")


def test_the_agent_branch_is_unchanged():
    assert [f.kind for f in check_text("Hết quà thì em quy ra tiền mặt cho chị", on=ON, actor="agent")] == []
