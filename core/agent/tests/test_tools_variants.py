"""Test calls of 2026-11-28: a size / colour inside the catalog query, an old product inside a new basket."""
from __future__ import annotations

import pytest

from core.agent.tools import VARIANT_QUERY_RX


@pytest.mark.parametrize("query, kept", [
    ("giày thể thao trắng size 43", "giày thể thao"),
    ("RunLite 2 Pro màu đen cỡ 41", "RunLite 2 Pro"),
    ("máy lọc không khí AirPure X", "máy lọc không khí AirPure X"),
    ("quạt tháp Xiaomi", "quạt tháp Xiaomi"),
    ("sữa bình Pigeon 240ml", "sữa bình Pigeon 240ml"),
])
def test_size_and_colour_words_are_dropped_from_a_catalog_query(query, kept):
    assert " ".join(VARIANT_QUERY_RX.sub(" ", query).split()) == kept
