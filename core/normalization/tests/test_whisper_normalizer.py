"""Unit tests for Whisper Turbo Text Normalizer."""

import pytest

from core.loop.normalize import normalize_text, normalize_text_whisper_turbo
from core.normalization.whisper_normalizer import (
    WhisperTurboNormalizer,
    normalize_whisper_turbo_text,
)


class TestWhisperTurboNormalizer:
    def setup_method(self):
        self.normalizer = WhisperTurboNormalizer()

    def test_strip_hallucinations(self):
        text = "Dạ mai 10 giờ. Hãy subscribe cho kênh Ghiền Mì Gõ Để không bỏ lỡ những video hấp dẫn."
        res = self.normalizer.strip_hallucinations(text)
        assert "Ghiền Mì Gõ" not in res
        assert "subscribe" not in res
        assert "Dạ mai 10 giờ." in res

    def test_strip_hallucinations_pure_credit_returns_empty(self):
        text = "Hãy subscribe cho kênh Ghiền Mì Gõ Để không bỏ lỡ những video hấp dẫn."
        res = self.normalizer.strip_hallucinations(text)
        assert res == ""

    def test_normalize_phones(self):
        assert self.normalizer.normalize_phones("SĐT: 092-9486-628 nhé") == "SĐT: 0929486628 nhé"
        assert self.normalizer.normalize_phones("gọi 0929 486 628 nha") == "gọi 0929486628 nha"
        assert self.normalizer.normalize_phones("liên hệ 092.948.6628 ạ") == "liên hệ 0929486628 ạ"
        assert self.normalizer.normalize_phones("số +84 929 486 628 nè") == "số 0929486628 nè"

    def test_normalize_order_ids(self):
        assert self.normalizer.normalize_order_ids("đơn hàng OD 600001 nhé") == "đơn hàng OD600001 nhé"
        assert self.normalizer.normalize_order_ids("mã OD-600002 ạ") == "mã OD600002 ạ"
        assert self.normalizer.normalize_order_ids("tra đơn D600003") == "tra đơn OD600003"

    def test_normalize_currency_scales(self):
        assert self.normalizer.normalize_currency_scales("giá 5 triệu 490 ngàn") == "giá 5.490.000đ"
        assert self.normalizer.normalize_currency_scales("tổng 7 triệu 670 Ngàn") == "tổng 7.670.000đ"
        assert self.normalizer.normalize_currency_scales("khoảng 4 triệu 8 thôi") == "khoảng 4.800.000đ thôi"
        assert self.normalizer.normalize_currency_scales("phí ship 25 ngàn") == "phí ship 25.000đ"
        assert self.normalizer.normalize_currency_scales("giảm 500k cho anh") == "giảm 500.000đ cho anh"
        assert self.normalizer.normalize_currency_scales("quạt 16.590 ngàn") == "quạt 16.590.000đ"

    def test_normalize_brands(self):
        assert self.normalizer.normalize_brands("máy lọc không khí EPX") == "máy lọc không khí AirPure X"
        assert self.normalizer.normalize_brands("con FPE này phòng 25m2") == "con AirPure Y này phòng 25m2"
        assert self.normalizer.normalize_brands("mẫu FPMini cho xe hơi") == "mẫu AirPure Mini cho xe hơi"
        assert self.normalizer.normalize_brands("quạt Senco TS16") == "quạt Senko TS16"
        assert self.normalizer.normalize_brands("quạt đứng Senco TS 16") == "quạt đứng Senko TS16"
        assert self.normalizer.normalize_brands("máy lọc nước Zocarofi 9 lõi") == "máy lọc nước RO Karofi 9 lõi"
        assert self.normalizer.normalize_brands("máy lọc Roka Rofi 9 lõi") == "máy lọc RO Karofi 9 lõi"
        assert self.normalizer.normalize_brands("quạt Panasonic F409") == "quạt Panasonic F-409"
        assert self.normalizer.normalize_brands("động cơ DC Invector") == "động cơ DC inverter"
        assert self.normalizer.normalize_brands("nồi Philips 6,2 lit") == "nồi Philips 6.2L"
        assert self.normalizer.normalize_brands("nhắn qua gia lô OA") == "nhắn qua Zalo OA"
        assert self.normalizer.normalize_brands("nhắn phây búc") == "nhắn Facebook"

    def test_normalize_units(self):
        assert self.normalizer.normalize_units("phòng 55 m2") == "phòng 55m2"
        assert self.normalizer.normalize_units("phòng 20 mét vuông") == "phòng 20m2"
        assert self.normalizer.normalize_units("nồi 4,5 lít") == "nồi 4.5L"

    def test_full_pipeline(self):
        raw = (
            "Một máy lọc không khí EPX giá 4 triệu 890 ngàn, tặng kèm màn lọc, "
            "giao về số 092-9486-628. Hãy subscribe cho kênh Ghiền Mì Gõ Để không bỏ lỡ những video hấp dẫn."
        )
        norm = normalize_whisper_turbo_text(raw)
        assert "AirPure X" in norm
        assert "4.890.000đ" in norm
        assert "0929486628" in norm
        assert "Ghiền Mì Gõ" not in norm
        assert "subscribe" not in norm

    def test_normalize_text_integration(self):
        raw = "Alo em lấy con FPE nhé, gửi qua gia lô OA giúp anh số 092-9486-628"
        norm = normalize_text(raw, asr_engine="whisper_turbo")
        assert "AirPure Y" in norm
        assert "Zalo OA" in norm
        assert "0929486628" in norm
