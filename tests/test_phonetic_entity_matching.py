from __future__ import annotations

import os
import pytest

from core.loop.normalize import normalize_text
from core.normalization.domain import DomainCorrector
from core.normalization.entity_matching import (
    AliasStatus,
    DecisionType,
    PhoneticMatchingConfig,
    get_matcher,
    normalize_with_phonetic_matching,
)
from core.normalization.entity_matching.candidate_retriever import CandidateRetriever
from core.normalization.entity_matching.catalog_aliases import CatalogAliasManager
from core.normalization.entity_matching.context_scorer import ContextScorer
from core.normalization.entity_matching.decision_engine import DecisionEngine
from core.normalization.entity_matching.phonetic_adapter import (
    analyze_English_word,
    analyze_Vietnamese_word,
    analyze_abbreviation,
)
from core.normalization.entity_matching.phonetic_encoder import PhoneticEncoder
from core.normalization.entity_matching.phonetic_similarity import (
    compute_phonetic_similarity,
    phoneme_sequence_alignment,
    phoneme_tuple_similarity,
)


class TestPhoneticAdapter:
    """Kiểm tra adapter phân tích âm vị học tiếng Việt và tiếng Anh."""

    def test_analyze_vietnamese_word(self):
        ok, phonemes = analyze_Vietnamese_word("tiếng")
        assert ok is True
        assert phonemes is not None
        # (initial, glide, nucleus, final, tone)
        init, glide, nuc, fin, tone = phonemes
        assert init == "t"
        assert nuc == "iə"
        assert fin == "ŋ"
        assert tone == "˧˥"

    def test_analyze_letter_ich(self):
        ok, phonemes = analyze_Vietnamese_word("ích")
        assert ok is True
        assert phonemes is not None
        init, glide, nuc, fin, tone = phonemes
        assert nuc == "i"
        assert fin == "k̟"
        assert tone == "˧˥"

    def test_analyze_english_word(self):
        cfg = PhoneticMatchingConfig.from_env()
        ipa_db = str(cfg.resources_dir / "IPA-database.json")
        ok, phonemes_list = analyze_English_word("smart", ipa_db)
        assert ok is True
        assert len(phonemes_list) > 0

    def test_analyze_abbreviation(self):
        parts = analyze_abbreviation("npx")
        assert parts == ["n", "p", "x"]


class TestPhoneticSimilarity:
    """Kiểm tra ma trận khoảng cách âm vị và thuật toán so khớp chuỗi."""

    def test_phoneme_tuple_identical(self):
        p = ("s", None, "a", "u̯", None)
        assert phoneme_tuple_similarity(p, p) == 1.0

    def test_phoneme_proximity(self):
        p_sao = ("s", None, "a", "u̯", None)
        p_xao = ("s", None, "a", "u̯", None)
        assert phoneme_tuple_similarity(p_sao, p_xao) == 1.0

    def test_sequence_alignment(self):
        encoder = PhoneticEncoder()
        rep1 = encoder.encode("sao mi")
        rep2 = encoder.encode("xao mi")
        sim_direct, sim_seq, sim_char = compute_phonetic_similarity(rep1, rep2)
        assert sim_direct >= 0.85
        assert sim_seq >= 0.85


class TestCatalogAliasGovernance:
    """Kiểm tra Catalog Alias Manager và quản trị Alias Governance."""

    def test_catalog_entities_loaded(self):
        mgr = CatalogAliasManager()
        entities = mgr.get_all_entities()
        assert len(entities) >= 10

        # Check brands loaded
        xm_brand = mgr.get_entity_by_id("BRAND-XIAOMI")
        assert xm_brand is not None
        assert xm_brand.canonical_name == "Xiaomi"

        # Check AirPure X
        ap_x = mgr.get_entity_by_id("SKU-AP-X")
        assert ap_x is not None
        assert ap_x.canonical_name == "AirPure X"

    def test_alias_governance_statuses(self):
        mgr = CatalogAliasManager()
        ap_x = mgr.get_entity_by_id("SKU-AP-X")
        statuses = {ae.value.lower(): ae.status for ae in ap_x.alias_entries}

        assert statuses.get("e pi ích") == AliasStatus.VERIFIED
        assert statuses.get("em bi ích") == AliasStatus.CANDIDATE
        assert statuses.get("npx") == AliasStatus.CANDIDATE
        assert statuses.get("biaz") == AliasStatus.CANDIDATE
        assert statuses.get("fps") == AliasStatus.REJECTED


class TestDecisionEngine:
    """Kiểm tra logic ra quyết định AUTO_CORRECT, UNCERTAIN và KEEP_ORIGINAL."""

    def test_positive_cases_auto_correct(self):
        matcher = get_matcher()
        context = "tôi muốn hỏi cho phòng ngủ máy lọc không khí"

        # 1. sao mi -> Xiaomi
        res_sao_mi = matcher.match_phrase("sao mi", context)
        assert res_sao_mi.decision == DecisionType.AUTO_CORRECT
        assert res_sao_mi.top_candidate.canonical_name == "Xiaomi"

        # 2. sau mi -> Xiaomi
        res_sau_mi = matcher.match_phrase("sau mi", context)
        assert res_sau_mi.decision == DecisionType.AUTO_CORRECT
        assert res_sau_mi.top_candidate.canonical_name == "Xiaomi"

        # 3. pan na sô ních -> Panasonic
        res_pan = matcher.match_phrase("pan na sô ních", context)
        assert res_pan.decision == DecisionType.AUTO_CORRECT
        assert res_pan.top_candidate.canonical_name == "Panasonic"

        # 4. e pi ích -> AirPure X
        res_epx = matcher.match_phrase("e pi ích", context)
        assert res_epx.decision == DecisionType.AUTO_CORRECT
        assert res_epx.top_candidate.canonical_name == "AirPure X"

    def test_candidate_cases_uncertain(self):
        matcher = get_matcher()
        context = "tôi muốn hỏi cho phòng ngủ máy lọc không khí"

        # em bi ích, npx, biaz là candidate chưa verified -> Bắt buộc UNCERTAIN
        for phrase in ["em bi ích", "npx", "biaz"]:
            res = matcher.match_phrase(phrase, context)
            assert res.decision == DecisionType.UNCERTAIN
            assert res.top_candidate.canonical_name == "AirPure X"

    def test_rejected_cases_keep_original(self):
        matcher = get_matcher()
        context = "tôi muốn hỏi cho phòng ngủ máy lọc không khí"

        # fps bị REJECTED -> Giữ nguyên, không sửa
        res_fps = matcher.match_phrase("fps", context)
        assert res_fps.decision == DecisionType.KEEP_ORIGINAL

    def test_non_entity_words_keep_original(self):
        matcher = get_matcher()
        context = "chị nhận hàng rồi kiểm tra thanh toán nhé"
        res = matcher.match_phrase("hàng thật", context)
        assert res.decision == DecisionType.KEEP_ORIGINAL


class TestPipelineIntegrationAndInvariance:
    """Kiểm tra tính bất biến, bảo vệ PII, và feature flag."""

    def test_pii_and_critical_literals_invariance(self, monkeypatch):
        monkeypatch.setenv("HARNESS_PHONETIC_ENTITY_MATCHING", "on")
        raw = "giao về [ADDRESS_1] sđt [PHONE_1] mã đơn OD600001 giá 4.890.000đ mua con e pi ích"
        norm = normalize_text(raw)
        assert "[ADDRESS_1]" in norm
        assert "[PHONE_1]" in norm
        assert "OD600001" in norm
        assert "4.890.000đ" in norm
        assert "AirPure X" in norm
        assert "e pi ích" not in norm

    def test_idempotency(self, monkeypatch):
        monkeypatch.setenv("HARNESS_PHONETIC_ENTITY_MATCHING", "on")
        raw = "ừ thế chốt cho chị con e pi ích nhé"
        step1 = normalize_text(raw)
        step2 = normalize_text(step1)
        assert step1 == step2
        assert "AirPure X" in step1

    def test_feature_flag_off_preserves_baseline(self, monkeypatch):
        monkeypatch.setenv("HARNESS_PHONETIC_ENTITY_MATCHING", "off")
        dc = DomainCorrector()
        raw = "cho chị con e pi ích nhé"
        # Với flag OFF, DomainCorrector giữ nguyên không sửa e pi ích
        res = dc.correct(raw)
        assert res.text == raw
