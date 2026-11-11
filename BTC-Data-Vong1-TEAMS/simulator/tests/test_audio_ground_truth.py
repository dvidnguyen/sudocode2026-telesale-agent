"""Entities for the team ASR ground truth come from the source text by code."""

from simulator.audio.ground_truth import gt_text, sku_by_term, turn_entities


def test_sku_only_for_unambiguous_names():
    skus = sku_by_term()
    assert skus["AirPure Y"] == "SKU-AP-Y"
    assert skus["Joie Pact"] == "SKU-MB-STR1"
    assert "AirPure" not in skus and "Xiaomi" not in skus


def test_turn_entities_from_agent_confirmation():
    text = ("Dạ em đọc lại đơn AirPure Y: 1 máy giá 5.200.000đ, thanh toán COD, mã OD600001, "
            "giao ngày 20/10/2026, em gọi lại lúc 10 giờ sáng ạ.")
    ents = turn_entities(text, "nam", "2026-10-17", sku_by_term())
    assert ents == {"sku": "SKU-AP-Y", "price_vnd": 5200000, "payment": "COD", "order_id": "OD600001",
                    "date": "2026-10-20", "time": "10:00"}


def test_several_values_become_a_list_and_cod0_is_not_payment():
    ents = turn_entities("Máy 5.490.000đ, quạt 590.000đ, có COD-0, gọi 0929486628", "bac", "2026-10-15", {})
    assert ents == {"price_vnd": [5490000, 590000], "phone": "0929486628"}


def test_date_without_year_takes_call_year():
    assert turn_entities("mai 16/10 nhé", "bac", "2026-10-15", {}) == {"date": "2026-10-16"}


def test_date_range_has_no_single_date_entity():
    assert "date" not in turn_entities("giao 23–27/10 nhé", "bac", "2026-10-15", {})


def test_gt_text_is_lowercase():
    assert gt_text("Dạ E pia Y ạ.") == "dạ e pia y ạ."
