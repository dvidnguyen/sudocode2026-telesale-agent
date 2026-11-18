from __future__ import annotations

import logging
import re
import unicodedata
from typing import List, Optional

from core.normalization.entity_matching.config import PhoneticMatchingConfig
from core.normalization.entity_matching.phonetic_adapter import (
    analyze_English_word,
    analyze_Vietnamese_word,
    analyze_abbreviation,
    normalize_telex,
)
from core.normalization.entity_matching.schemas import PhoneticRepresentation, PhoneticToken

_LOGGER = logging.getLogger(__name__)


class PhoneticEncoder:
    """Encoder chuyển đổi văn bản (Raw ASR hoặc Catalog Name) thành biểu diễn âm vị thống nhất."""

    def __init__(self, config: Optional[PhoneticMatchingConfig] = None) -> None:
        self.config = config or PhoneticMatchingConfig.from_env()
        self.ipa_db_path = str(self.config.resources_dir / "IPA-database.json") if self.config.resources_dir else None
        self._token_cache: dict[str, PhoneticToken] = {}
        self._phrase_cache: dict[str, PhoneticRepresentation] = {}

    def encode_token(self, token_str: str) -> PhoneticToken:
        if token_str in self._token_cache:
            return self._token_cache[token_str]

        token_clean = unicodedata.normalize("NFC", token_str.strip())
        if not token_clean:
            res = PhoneticToken(original=token_str, token_type="unknown", phonemes=None, is_analyzable=False)
            self._token_cache[token_str] = res
            return res

        # 1. Thử phân tích như từ tiếng Việt chuẩn
        ok_vn, vn_ipa = analyze_Vietnamese_word(token_clean)
        if ok_vn and vn_ipa:
            res = PhoneticToken(
                original=token_str,
                token_type="vietnamese",
                phonemes=vn_ipa,
                is_analyzable=True,
            )
            self._token_cache[token_str] = res
            return res

        # 2. Thử sửa telex nếu là lỗi gõ
        telex_word = normalize_telex(token_clean)
        if telex_word != token_clean:
            ok_telex, telex_ipa = analyze_Vietnamese_word(telex_word)
            if ok_telex and telex_ipa:
                res = PhoneticToken(
                    original=token_str,
                    token_type="vietnamese_telex",
                    phonemes=telex_ipa,
                    is_analyzable=True,
                )
                self._token_cache[token_str] = res
                return res

        # 3. Thử phân tích như từ tiếng Anh / Loanword
        ok_en, en_ipas = analyze_English_word(token_clean, self.ipa_db_path)
        if ok_en and en_ipas:
            first_syl = en_ipas[0]
            # tuple: (initial, glide, nucleus, final, tone)
            en_tuple = (first_syl[0], first_syl[1], first_syl[2], first_syl[3], first_syl[4] if len(first_syl) > 4 else None)
            res = PhoneticToken(
                original=token_str,
                token_type="english",
                phonemes=en_tuple,
                is_analyzable=True,
            )
            self._token_cache[token_str] = res
            return res

        # 4. Thử tách abbreviation / ký tự
        abbr_parts = analyze_abbreviation(token_clean)
        if len(abbr_parts) > 1:
            # Lấy âm vị của phần đầu tiên nếu có
            sub_tok = self.encode_token(abbr_parts[0])
            if sub_tok.is_analyzable:
                res = PhoneticToken(
                    original=token_str,
                    token_type="abbreviation",
                    phonemes=sub_tok.phonemes,
                    is_analyzable=True,
                )
                self._token_cache[token_str] = res
                return res

        res = PhoneticToken(
            original=token_str,
            token_type="unknown",
            phonemes=None,
            is_analyzable=False,
            error="cannot_decompose_phonemes"
        )
        self._token_cache[token_str] = res
        return res

    def encode(self, text: str) -> PhoneticRepresentation:
        if not text or not text.strip():
            return PhoneticRepresentation(
                original_text=text,
                normalized_input="",
                tokens=[],
                language_type="unknown",
                is_valid=False,
                error="empty_input"
            )

        if text in self._phrase_cache:
            return self._phrase_cache[text]

        normalized_text = unicodedata.normalize("NFC", text.strip())
        raw_words = re.findall(r"\w+|[^\w\s]", normalized_text)
        tokens: List[PhoneticToken] = []

        types_count = {"vietnamese": 0, "english": 0, "unknown": 0}

        for w in raw_words:
            if not w.isalnum():
                continue
            tok = self.encode_token(w)
            tokens.append(tok)
            if tok.token_type.startswith("vietnamese"):
                types_count["vietnamese"] += 1
            elif tok.token_type == "english":
                types_count["english"] += 1
            else:
                types_count["unknown"] += 1

        # Xác định language type tổng thể
        total = sum(types_count.values()) or 1
        if types_count["vietnamese"] == total:
            lang_type = "vietnamese"
        elif types_count["english"] == total:
            lang_type = "english"
        elif types_count["vietnamese"] > 0 and types_count["english"] > 0:
            lang_type = "mixed"
        else:
            lang_type = "unknown"

        analyzable_count = sum(1 for t in tokens if t.is_analyzable)
        is_valid = analyzable_count > 0

        res = PhoneticRepresentation(
            original_text=text,
            normalized_input=normalized_text,
            tokens=tokens,
            language_type=lang_type,
            is_valid=is_valid,
            error=None if is_valid else "no_analyzable_tokens"
        )
        self._phrase_cache[text] = res
        return res
