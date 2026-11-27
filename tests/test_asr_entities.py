"""eval.runners.asr_entities: type coercion, ITN check and rules/LLM merge (LLM stubbed, no network)."""

from eval.runners import asr_entities as m


def test_coerce_forms_btc_compares_with_str():
    money, phones, orders, skus = {5_000_000}, {"0917223456"}, {"OD312456"}, {"SKU-AP-X"}
    assert m.coerce("budget_vnd", "5.000.000", money, phones, orders, skus) == 5_000_000
    assert m.coerce("budget_vnd", 4_000_000, money, phones, orders, skus) is None  # not found by ITN
    assert m.coerce("exchange_fee_vnd", 0, money, phones, orders, skus) == 0  # "free"
    assert m.coerce("has_children", "true", money, phones, orders, skus) is True
    assert m.coerce("room_area_m2", 25.0, money, phones, orders, skus) == 25
    assert m.coerce("blocker", "Cần hỏi chồng", money, phones, orders, skus) == "can hoi chong"
    assert m.coerce("sku", "SKU-ZZ-1", money, phones, orders, skus) is None


def test_merge_rules_win_and_llm_labels_money(monkeypatch):
    monkeypatch.setattr(m, "ask_llm", lambda written, call_date: {
        "budget_vnd": 5_000_000, "price_vnd": [5_200_000, 9_999_000], "phone": "0900000000", "color": "Đen"})
    text = "phòng hai mươi lăm mét vuông, ngân sách năm triệu, máy giá năm triệu hai trăm nghìn, số không chín một bảy hai hai ba bốn năm sáu"
    out = m.entities(text, "2026-10-15", {})
    assert out["budget_vnd"] == 5_000_000
    assert out["price_vnd"] == 5_200_000  # LLM's label replaces "first amount = price"; 9_999_000 is dropped
    assert out["phone"] == "0917223456"  # rules keep phone
    assert out["room_area_m2"] == 25
    assert out["color"] == "den"
