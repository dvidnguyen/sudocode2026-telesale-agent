from core.agent.tools import _mixed_types_note


def test_note_only_when_sized_and_unsized_goods_come_together():
    shoes, socks = {"name": "Giày RunLite 1", "variants": [{"size": 38}]}, {"name": "Tất RunLite (3 đôi)", "variants": []}
    assert "Tất RunLite (3 đôi)" in _mixed_types_note([shoes, socks])
    assert _mixed_types_note([shoes]) == "" and _mixed_types_note([{"name": "AirPure X"}, {"name": "AirPure Pro"}]) == ""
