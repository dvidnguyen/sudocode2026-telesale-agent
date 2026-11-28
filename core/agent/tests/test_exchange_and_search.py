"""Test calls of 2026-11-28: no exchange to a model the customer never chose; no policy search for a bare greeting."""
from __future__ import annotations

import pytest

from core.agent.tools import exchange_confirmed
from core.knowledge.retriever import small_talk

AX = "Máy lọc không khí AirPure X"


@pytest.mark.parametrize("said, ok", [
    (["hôm bữa chị có nói chuyện về việc đổi mẫu em nhớ không"], False),
    (["đổi cho chị sang AirPure Y đi"], False),
    (["đổi sang AirPure X nha em"], True),
    (["đúng rồi", "Chị muốn đổi sang AirPure X giá 4.890.000đ đúng không ạ?"], True),
])
def test_product_exchange_needs_the_new_model_from_the_conversation(said, ok):
    assert exchange_confirmed("exchange_product", AX, "SKU-AP-X", said) is ok


def test_size_exchange_needs_the_new_size():
    assert exchange_confirmed("exchange_size", "Giày RunLite 2 Pro", "SKU-SN-RUN2-40-DEN", ["đổi size 40 đi em"])
    assert not exchange_confirmed("exchange_size", "Giày RunLite 2 Pro", "SKU-SN-RUN2-40-DEN", ["chị muốn đổi size"])


@pytest.mark.parametrize("text, skip", [
    ("Alo em ơi", True), ("ok em", True), ("đúng rồi", True), ("oke thanks em", True), ("Dạ vâng ạ", True),
    ("giá bao nhiêu em", False), ("ok chốt đơn đi", False), ("đổi trả mấy ngày", False), ("em ơi đơn chị sao rồi", False),
])
def test_only_bare_small_talk_skips_the_policy_search(text, skip):
    assert small_talk(text) is skip
