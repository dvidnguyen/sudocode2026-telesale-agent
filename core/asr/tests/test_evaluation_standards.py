"""Unit tests for ASR evaluation standards (WER, CER, Normalization, Entity Accuracy)."""

import pytest

pytest.importorskip("jiwer", reason="needs the asr extra: pip install -e '.[asr]'")

from core.asr.evaluation_standards import (
    calculate_cer_details,
    calculate_wer_details,
    canon_dialect,
    evaluate_entity_slot,
    normalize_full,
    normalize_money_amount,
    normalize_phone_number,
    normalize_raw,
)


class TestTextNormalization:
    """Tests for Raw and Full text normalization."""

    def test_normalize_raw_nfc_and_whitespace(self):
        # Combining accents vs precomposed
        combining = "hoa\u0300ng"  # hoa + combining grave
        precomposed = "hoàng"
        assert normalize_raw(combining) == normalize_raw(precomposed)
        assert normalize_raw("  Hôm   Nay  Trời  Đẹp!  ") == "hôm nay trời đẹp!"

    def test_normalize_raw_preserves_punctuation_and_numbers(self):
        text = "Giá: 4.890.000đ, ngày 20/10/2026?"
        # Raw preserves punctuation and numbers, only NFC + lower + whitespace
        assert normalize_raw(text) == "giá: 4.890.000đ, ngày 20/10/2026?"

    def test_canon_dialect_conversion(self):
        assert canon_dialect("năm triệu bốn trăm ngàn") == "năm triệu bốn trăm nghìn"
        assert canon_dialect("hai triệu một trăm lẻ năm ngàn") == "hai triệu một trăm linh năm nghìn"
        assert canon_dialect("ngàn hoa khoe sắc") == "nghìn hoa khoe sắc"

    def test_normalize_full_strips_punctuation_and_canonicalizes(self):
        ref = "Alo em, hôm trước anh có hỏi cái máy lọc không khí E Pia Y đó."
        norm = normalize_full(ref)
        assert "," not in norm
        assert "." not in norm
        assert "alo em hôm trước anh có hỏi cái máy lọc không khí e pia y đó" in norm

    def test_normalize_full_numbers_to_words(self):
        # 20m2 and 4.890.000đ are verbalized by TN
        text = "phòng 20m2 giá 4.890.000đ"
        norm = normalize_full(text)
        assert "hai mươi mét vuông" in norm
        assert "bốn triệu tám trăm chín mươi nghìn" in norm


class TestWerCerCalculation:
    """Tests for WER and CER calculation with S, D, I breakdowns."""

    def test_wer_exact_match(self):
        ref = "hôm nay tôi đi làm"
        hyp = "hôm nay tôi đi làm"
        res = calculate_wer_details(ref, hyp)
        assert res["wer"] == 0.0
        assert res["substitutions"] == 0
        assert res["deletions"] == 0
        assert res["insertions"] == 0
        assert res["hits"] == 5
        assert res["total_words"] == 5

    def test_wer_substitutions_deletions_insertions(self):
        ref = "hôm nay tôi đi làm vui vẻ"  # 7 words: hôm, nay, tôi, đi, làm, vui, vẻ
        hyp = "hôm nay em đi vui vẻ quá"     # "tôi" -> "em" (S), "làm" deleted (D), "quá" inserted (I)
        res = calculate_wer_details(ref, hyp)
        assert res["substitutions"] == 1
        assert res["deletions"] == 1
        assert res["insertions"] == 1
        assert res["hits"] == 5
        assert res["total_words"] == 7
        # WER = (1 + 1 + 1) / 7 = 42.86%
        assert res["wer"] == 42.86

    def test_wer_empty_cases(self):
        assert calculate_wer_details("", "")["wer"] == 0.0
        assert calculate_wer_details("a b c", "")["wer"] == 100.0
        assert calculate_wer_details("a b c", "")["deletions"] == 3
        assert calculate_wer_details("", "a b c")["wer"] == 100.0
        assert calculate_wer_details("", "a b c")["insertions"] == 3

    def test_cer_calculation(self):
        ref = "hôm nay"
        hyp = "hôm qua"
        res = calculate_cer_details(ref, hyp, remove_spaces=True)
        # ref without spaces: "hômnay" (6 chars)
        # hyp without spaces: "hômqua" (6 chars)
        # 'a' matches (4 hits: 'h', 'ô', 'm', 'a')
        # S=1 ('n' -> 'q'), D=1 ('y'), I=1 ('u')
        assert res["substitutions"] == 1
        assert res["deletions"] == 1
        assert res["insertions"] == 1
        assert res["hits"] == 4
        assert res["total_chars"] == 6
        assert res["cer"] == 50.0

    def test_cer_empty_cases(self):
        assert calculate_cer_details("", "")["cer"] == 0.0
        assert calculate_cer_details("abc", "")["cer"] == 100.0
        assert calculate_cer_details("", "abc")["cer"] == 100.0


class TestPhoneAccuracy:
    """Tests for 100% exact phone number normalization and matching."""

    def test_phone_valid_formats(self):
        assert normalize_phone_number("0929486628") == "0929486628"
        assert normalize_phone_number("+84929486628") == "0929486628"
        assert normalize_phone_number("0929 486 628") == "0929486628"
        assert normalize_phone_number("0929-486-628") == "0929486628"
        assert normalize_phone_number("84929486628") == "0929486628"

    def test_phone_invalid_rejected(self):
        # Missing digits
        assert normalize_phone_number("092948662") is None
        # Too many digits
        assert normalize_phone_number("092948662899") is None
        # Does not start with 0
        assert normalize_phone_number("1929486628") is None
        # Letters inside
        assert normalize_phone_number("092948662a") is None
        # None
        assert normalize_phone_number(None) is None


class TestMoneyAccuracy:
    """Tests for exact money amount normalization and matching."""

    def test_money_valid_formats(self):
        assert normalize_money_amount(4890000) == 4890000
        assert normalize_money_amount("4890000") == 4890000
        assert normalize_money_amount("4.890.000") == 4890000
        assert normalize_money_amount("4,890,000") == 4890000
        assert normalize_money_amount("4.890.000đ") == 4890000
        assert normalize_money_amount("4890000 VND") == 4890000
        assert normalize_money_amount("4890k") == 4890000
        assert normalize_money_amount("5 triệu") == 5000000
        assert normalize_money_amount("500 nghìn") == 500000
        assert normalize_money_amount("500 ngàn") == 500000

    def test_money_mismatch_rejected(self):
        # 1 digit off
        assert normalize_money_amount("4890001") != 4890000
        assert normalize_money_amount("4800000") != 4890000
        # Invalid string
        assert normalize_money_amount("không rõ") is None
        assert normalize_money_amount(None) is None


class TestEntitySlotAndInstanceEvaluation:
    """Tests for entity slot and instance evaluation, including fixing the stringified list bug."""

    def test_evaluate_entity_slot_fixes_s146_order_id_bug(self):
        # Bug case pointed out by user:
        # expected: ["OD600001", "OD600002", "OD600003", "OD600004"]
        # actual: ["OD600001", "OD600002", "OD600003", "OD600004"]
        # Old code did: actual_val = str(extracted_entities.get(k, "")) -> "['OD600001', ...]"
        # which resulted in match = False!
        expected = ["OD600001", "OD600002", "OD600003", "OD600004"]
        actual = ["OD600001", "OD600002", "OD600003", "OD600004"]

        res = evaluate_entity_slot("order_id", expected, actual)
        assert res["slot_match"] is True
        assert res["instance_matches"] == 4
        assert res["instance_total"] == 4
        assert len(res["unmatched_expected"]) == 0
        assert isinstance(res["actual"], list)
        assert res["actual"] == expected

    def test_evaluate_entity_slot_fixes_s146_price_vnd_bug(self):
        expected = [3490000, 11860000, 5990000, 1890000, 490000]
        actual = [3490000, 11860000, 5990000, 1890000, 490000]

        res = evaluate_entity_slot("price_vnd", expected, actual)
        assert res["slot_match"] is True
        assert res["instance_matches"] == 5
        assert res["instance_total"] == 5
        assert len(res["unmatched_expected"]) == 0

    def test_evaluate_entity_partial_instance_match(self):
        expected = ["SKU-MB-PUMP2", "SKU-MB-STER", "SKU-MB-MON"]
        actual = ["SKU-MB-PUMP2", "SKU-MB-MON"]

        res = evaluate_entity_slot("sku", expected, actual)
        assert res["slot_match"] is True  # Contains at least one valid expected SKU
        assert res["instance_matches"] == 2
        assert res["instance_total"] == 3
        assert res["unmatched_expected"] == ["SKU-MB-STER"]

    def test_evaluate_entity_edge_cases(self):
        # Empty actual
        res_empty = evaluate_entity_slot("phone", "0929486628", None)
        assert res_empty["slot_match"] is False
        assert res_empty["instance_matches"] == 0
        assert res_empty["instance_total"] == 1

        # Both empty
        res_both_empty = evaluate_entity_slot("phone", None, None)
        assert res_both_empty["slot_match"] is True
        assert res_both_empty["instance_total"] == 0

        # Actual contains unexpected items
        res_extra = evaluate_entity_slot("order_id", ["OD600001"], ["OD600001", "OD999999"])
        assert res_extra["slot_match"] is True
        assert res_extra["instance_matches"] == 1
        assert res_extra["instance_total"] == 1
