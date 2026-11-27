"""Dedicated Text Normalizer for OpenAI Whisper-Large-v3-Turbo Transcripts.

Handles distinct acoustic-to-text phenomena specific to Whisper Turbo:
1. Hallucinated YouTube subtitle credits and outro phrases.
2. Formatted phone numbers (hyphenated, dotted, or spaced, e.g. 092-9486-628).
3. Mixed numerical scales (e.g. 5 triệu 490 ngàn -> 5.490.000đ, 16.590 ngàn -> 16.590.000đ).
4. Order ID variations (OD 600001, OD-600001, mã OD 600001 -> OD600001).
5. Catalog product code and brand variations (EPX -> AirPure X, FPE -> AirPure Y, Senco TS16 -> Senko TS16).
6. Communication channel misnomers (gia lô OA -> Zalo OA, phây búc -> Facebook).
7. Unit standards (55m2, 4.5L).
"""

from __future__ import annotations

import re
import unicodedata

# 1. Hallucinations produced by Whisper models on Vietnamese silence/noise
_HALLUCINATION_PATTERNS = re.compile(
    r"(?:hãy\s+(?:subscribe|đăng\s*ký)\s+(?:cho\s+)?kênh[^\n.!?]*|"
    r"(?:hãy\s+)?(?:like\s+và\s+subscribe|subscribe|đăng\s*ký)[^\n.!?]*|"
    r"(?:cho\s+kênh\s+|kênh\s+)?ghiền\s+mì\s+gõ[^\n.!?]*|"
    r"cảm\s+ơn\s+các\s+bạn\s+đã\s+(?:theo\s+dõi|xem)[^\n.!?]*|"
    r"phụ\s+đề\s+(?:được\s+thực\s+hiện|bởi)[^\n.!?]*|"
    r"hẹn\s+gặp\s+lại\s+các\s+bạn[^\n.!?]*|"
    r"để\s+không\s+bỏ\s+lỡ\s+những\s+video\s+hấp\s+dẫn[^\n.!?]*)"
    r"(?:[.!?…]+|\s*$)",
    re.IGNORECASE,
)

# 2. Phone patterns with hyphens, dots, spaces: 092-9486-628, 0929 486 628, 092.948.6628
_PHONE_PATTERN = re.compile(
    r"(?<![\w.,/])(?:\+84[\s.-]?|84[\s.-]?|0)[35789](?:[\s.-]?\d){8}(?![\w/]|[.,]\d)"
)

# 3. Order ID patterns: OD 600001, OD-600001, OD.600001, mã D600001
_ORDER_ID_PATTERN = re.compile(
    r"(?<![\w])(?:OD|OD-|OD\.)\s?(\d{6,8})(?![\w])",
    re.IGNORECASE,
)
_D_ORDER_PATTERN = re.compile(
    r"\b(mã|đơn|mã đơn)\s+D(\d{6,8})(?![\w])",
    re.IGNORECASE,
)

# 4. Mixed monetary scales: 5 triệu 490 ngàn, 1 triệu 590 ngàn, 4 triệu 8, 500k
_MILLION_THOUSAND_PATTERN = re.compile(
    r"(?<![\w.,])(\d+)\s*(?:triệu|tr)\s*(?:(\d{1,3})\s*(?:nghìn|ngàn|k)|(\d{2,3}))\b",
    re.IGNORECASE,
)
_MILLION_SHORT_TAIL = re.compile(
    r"(?<![\w.,])(\d+)\s*(?:triệu|tr)\s*([1-9])(?!\d|[.,]\d|\s*(?:%|m2|m²|lít|lit|kg|cái|món|bộ))\b",
    re.IGNORECASE,
)
_MILLION_BARE = re.compile(
    r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(?:triệu|tr)\b(?!\s*\d)",
    re.IGNORECASE,
)
_THOUSAND_BARE = re.compile(
    r"(?<![\w.,])(\d+)\s*(?:nghìn|ngàn|k)\b",
    re.IGNORECASE,
)
_GROUPED_THOUSAND = re.compile(
    r"(?<![\w.,])(\d{1,3}(?:\.\d{3})+)\s*(?:nghìn|ngàn)\b",
    re.IGNORECASE,
)

# 5. Units: 55m2, 4,5 lit -> 4.5L
_AREA_PATTERN = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(?:m2|m²|mét vuông|met vuong|m vuông)\b",
    re.IGNORECASE,
)
_VOLUME_PATTERN = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(?:lit|lít)\b",
    re.IGNORECASE,
)

# 6. Whisper Turbo Brand & Product mappings
_WHISPER_BRAND_REWRITES: list[tuple[re.Pattern, str]] = [
    # AirPure models
    (re.compile(r"\bEPX\b", re.IGNORECASE), "AirPure X"),
    (re.compile(r"\bFPE\b|\bEPE\b", re.IGNORECASE), "AirPure Y"),
    (re.compile(r"\bFPMini\b|\bFP\s+Mini\b|\bFPE\s+Mini\b", re.IGNORECASE), "AirPure Mini"),
    (re.compile(r"\bAirpure\s+X\b", re.IGNORECASE), "AirPure X"),
    (re.compile(r"\bAirpure\s+Y\b", re.IGNORECASE), "AirPure Y"),
    (re.compile(r"\bAirpure\s+Mini\b", re.IGNORECASE), "AirPure Mini"),
    (re.compile(r"\bAirpure\s+Pro\b", re.IGNORECASE), "AirPure Pro"),

    # Senko models
    (re.compile(r"\bSenco\s+TS[\s-]?16\b|\bSenko\s+TS[\s-]?16\b", re.IGNORECASE), "Senko TS16"),
    (re.compile(r"\bSenco\b", re.IGNORECASE), "Senko"),

    # Karofi models
    (re.compile(r"\b(?:Zocarofi|Roka\s*Rofi|Rokarofi|Rukarofi|Procarofi)\s+9\s+lõi\b", re.IGNORECASE), "RO Karofi 9 lõi"),
    (re.compile(r"\b(?:Zocarofi|Roka\s*Rofi|Rokarofi|Rukarofi|Procarofi)\b", re.IGNORECASE), "Karofi"),

    # Panasonic models
    (re.compile(r"\bPanasonic\s+F[\s-]?409\b|\bquạt\s+F409\b", re.IGNORECASE), "Panasonic F-409"),
    (re.compile(r"\bDC\s+Invector\b|\bDC\s+Investor\b", re.IGNORECASE), "DC inverter"),

    # Philips models
    (re.compile(r"\bPhilips\s+6[,.]2\s*(?:lit|lít)\b", re.IGNORECASE), "Philips 6.2L"),

    # Channels
    (re.compile(r"\b(?:gia\s*lô|giao\s*lô)\s+OA\b", re.IGNORECASE), "Zalo OA"),
    (re.compile(r"\b(?:gia\s*lô|gia\s*lo)\s+A\b", re.IGNORECASE), "Zalo OA"),
    (re.compile(r"\b(?:gia\s*lô|gia\s*lo)\b", re.IGNORECASE), "Zalo"),
    (re.compile(r"\bphây\s*búc\b|\bphây\b", re.IGNORECASE), "Facebook"),
]


class WhisperTurboNormalizer:
    """Normalizer fine-tuned for Whisper-Large-v3-Turbo ASR transcripts."""

    def __init__(self) -> None:
        pass

    def strip_hallucinations(self, text: str) -> str:
        """Strip YouTube credits and subscription appeals while preserving valid dialogue."""
        if not text:
            return ""
        cleaned = _HALLUCINATION_PATTERNS.sub(" ", text)
        cleaned = re.sub(r"([.,!?…])\1{2,}", r"\1", cleaned)
        return re.sub(r"\s+", " ", cleaned).strip()

    def normalize_phones(self, text: str) -> str:
        """Convert hyphenated, dotted, or spaced mobile phone numbers into 10-digit format."""
        def _rep(m: re.Match) -> str:
            raw = m.group(0)
            digits = re.sub(r"\D", "", raw)
            if digits.startswith("84"):
                digits = "0" + digits[2:]
            elif not digits.startswith("0"):
                digits = "0" + digits
            return digits

        return _PHONE_PATTERN.sub(_rep, text)

    def normalize_order_ids(self, text: str) -> str:
        """Canonicalize OD codes (OD 600001 -> OD600001)."""
        text = _ORDER_ID_PATTERN.sub(lambda m: f"OD{m.group(1)}", text)
        return _D_ORDER_PATTERN.sub(lambda m: f"{m.group(1)} OD{m.group(2)}", text)

    def normalize_currency_scales(self, text: str) -> str:
        """Normalize mixed digits and spoken scales (5 triệu 490 ngàn -> 5.490.000đ)."""
        def _rep_m_k(m: re.Match) -> str:
            millions = int(m.group(1))
            # With a unit the tail is a count of thousands ("20 nghìn" = 20.000); without it, the leading digits
            # ("5 triệu 49" = 5.490.000đ).
            thousands = int(m.group(2)) if m.group(2) else int(m.group(3).ljust(3, "0"))
            amount = millions * 1_000_000 + thousands * 1_000
            return f"{amount:,}".replace(",", ".") + "đ"

        text = _MILLION_THOUSAND_PATTERN.sub(_rep_m_k, text)

        def _rep_m_short(m: re.Match) -> str:
            millions = int(m.group(1))
            tail_digit = int(m.group(2))
            amount = millions * 1_000_000 + tail_digit * 100_000
            return f"{amount:,}".replace(",", ".") + "đ"

        text = _MILLION_SHORT_TAIL.sub(_rep_m_short, text)

        def _rep_m_bare(m: re.Match) -> str:
            val_f = float(m.group(1).replace(",", "."))
            amount = int(round(val_f * 1_000_000))
            return f"{amount:,}".replace(",", ".") + "đ"

        text = _MILLION_BARE.sub(_rep_m_bare, text)

        def _rep_grouped_th(m: re.Match) -> str:
            # 16.590 ngàn -> 16.590.000đ
            n = int(m.group(1).replace(".", ""))
            amount = n * 1_000
            return f"{amount:,}".replace(",", ".") + "đ"

        text = _GROUPED_THOUSAND.sub(_rep_grouped_th, text)

        def _rep_k_bare(m: re.Match) -> str:
            amount = int(m.group(1)) * 1_000
            return f"{amount:,}".replace(",", ".") + "đ"

        text = _THOUSAND_BARE.sub(_rep_k_bare, text)
        return text

    def normalize_brands(self, text: str) -> str:
        """Apply brand and SKU rewrites specific to Whisper Turbo output."""
        for pattern, replacement in _WHISPER_BRAND_REWRITES:
            text = pattern.sub(replacement, text)
        return text

    def normalize_units(self, text: str) -> str:
        """Standardize room areas and volumes."""
        text = _AREA_PATTERN.sub(lambda m: f"{m.group(1).replace(',', '.')}m2", text)
        text = _VOLUME_PATTERN.sub(lambda m: f"{m.group(1).replace(',', '.')}L", text)
        return text

    def normalize(self, text: str) -> str:
        """Full Whisper Turbo normalization pipeline."""
        if not text:
            return ""
        current = unicodedata.normalize("NFC", text)
        # 1. Strip hallucination phrases
        current = self.strip_hallucinations(current)
        # 2. Normalize phone numbers
        current = self.normalize_phones(current)
        # 3. Normalize order IDs
        current = self.normalize_order_ids(current)
        # 4. Normalize currencies & mixed scales
        current = self.normalize_currency_scales(current)
        # 5. Normalize brand variations
        current = self.normalize_brands(current)
        # 6. Normalize units
        current = self.normalize_units(current)
        # 7. Whitespace cleanup
        return re.sub(r"[ \t]{2,}", " ", current).strip()


# Singleton instance
_INSTANCE = WhisperTurboNormalizer()


def normalize_whisper_turbo_text(text: str) -> str:
    """Entry point for Whisper Turbo text normalization."""
    return _INSTANCE.normalize(text)
