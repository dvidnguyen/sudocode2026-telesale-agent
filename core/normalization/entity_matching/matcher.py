from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from core.normalization.entity_matching.candidate_retriever import CandidateRetriever
from core.normalization.entity_matching.catalog_aliases import CatalogAliasManager
from core.normalization.entity_matching.config import PhoneticMatchingConfig
from core.normalization.entity_matching.context_scorer import ContextScorer
from core.normalization.entity_matching.decision_engine import DecisionEngine
from core.normalization.entity_matching.phonetic_encoder import PhoneticEncoder
from core.normalization.entity_matching.schemas import (
    DecisionType,
    EntityCorrectionTrace,
    MatchCandidate,
    MatchingResult,
)

_LOGGER = logging.getLogger(__name__)

# Các mẫu được bảo vệ nghiêm ngặt (không bao giờ được thay thế bằng entity matching)
PROTECTED_PATTERNS = [
    re.compile(r"\[PHONE_\d+\]"),
    re.compile(r"\[ADDRESS_\d+\]"),
    re.compile(r"\b0\d{9,10}\b"),
    re.compile(r"\b\d{1,3}(?:\.\d{3})+đ?\b"),
    re.compile(r"\bOD\d+\b", re.IGNORECASE),
    re.compile(r"\bSKU-[A-Z0-9-]+\b"),
    re.compile(r"\[Hệ thống:[^\]]+\]"),
]

# Tập từ hư từ / stop words tiếng Việt thông dụng bỏ qua quét entity đơn lẻ
PURE_FUNCTION_WORDS = frozenset([
    "và", "là", "của", "thì", "ở", "trong", "nhưng", "nếu", "được", "rồi", "nhé", "nha",
    "nhỉ", "hả", "ừ", "dạ", "vâng", "ạ", "với", "đến", "từ", "về", "lại", "ra", "vào",
    "lên", "xuống", "đang", "đã", "sẽ", "chưa", "bị", "do", "bởi", "vì", "nên", "như",
    "khi", "lúc", "nơi", "ngày", "tháng", "năm", "giờ", "phút", "giây", "trước", "sau",
    "hôm", "nay", "mai", "kia", "qua", "chiều", "sáng", "tối"
])


class PhoneticEntityMatcher:
    """Facade orchestrator điều phối việc encode, retrieve, scoring và chuẩn hóa entity."""

    def __init__(self, config: Optional[PhoneticMatchingConfig] = None) -> None:
        self.config = config or PhoneticMatchingConfig.from_env()
        self.alias_manager = CatalogAliasManager(self.config)
        self.encoder = PhoneticEncoder(self.config)
        self.retriever = CandidateRetriever(self.alias_manager, self.encoder, self.config)
        self.context_scorer = ContextScorer(self.config)
        self.decision_engine = DecisionEngine(self.config)
        self._match_cache: dict[tuple[str, str], MatchingResult] = {}

    def match_phrase(
        self,
        phrase: str,
        context_text: str = "",
    ) -> MatchingResult:
        """Đánh giá và so khớp một cụm từ đơn lẻ."""
        cache_key = (phrase, context_text)
        if cache_key in self._match_cache:
            return self._match_cache[cache_key]

        query_rep = self.encoder.encode(phrase)
        candidates = self.retriever.retrieve(phrase, query_rep, top_k=self.config.top_k_candidates)

        # Tính toán điểm ngữ cảnh và combined score cho từng candidate
        for cand in candidates:
            ctx_score = self.context_scorer.score(cand, context_text)
            cand.context_similarity = ctx_score

            w_ph = self.config.weight_phoneme
            w_sy = self.config.weight_syllable
            w_al = self.config.weight_alias
            w_cx = self.config.weight_context

            combined = (
                w_ph * cand.phonetic_similarity
                + w_sy * cand.syllable_similarity
                + w_al * cand.alias_similarity
                + w_cx * cand.context_similarity
            )
            cand.combined_score = round(combined, 4)

        decision, top1 = self.decision_engine.decide(candidates)
        traces = []
        if top1:
            trace = EntityCorrectionTrace(
                original=phrase,
                replacement=top1.canonical_name if decision == DecisionType.AUTO_CORRECT else phrase,
                entity_type="product",
                entity_id=top1.product_id,
                method=top1.method,
                phonetic_similarity=top1.phonetic_similarity,
                context_similarity=top1.context_similarity,
                confidence=top1.combined_score,
                decision=decision,
                matched_alias=top1.matched_alias,
                top_candidates=[
                    {
                        "product_id": c.product_id,
                        "name": c.canonical_name,
                        "alias": c.matched_alias,
                        "score": c.combined_score,
                        "phonetic_sim": c.phonetic_similarity
                    }
                    for c in candidates[:3]
                ]
            )
            traces.append(trace)

        normalized_text = top1.canonical_name if (decision == DecisionType.AUTO_CORRECT and top1) else phrase
        result = MatchingResult(
            raw_text=phrase,
            normalized_text=normalized_text,
            decision=decision,
            top_candidate=top1,
            all_candidates=candidates,
            traces=traces,
            is_modified=(normalized_text != phrase)
        )
        self._match_cache[cache_key] = result
        return result

    def normalize(
        self,
        text: str,
        context: Optional[str] = None,
    ) -> Tuple[str, List[EntityCorrectionTrace]]:
        """Quét và chuẩn hóa các thực thể âm vị trong câu văn bản."""
        if not text or not text.strip():
            return text, []

        full_context = f"{context or ''} {text}".strip()
        words = text.split()
        n = len(words)
        matched_traces: List[EntityCorrectionTrace] = []
        replaced_spans: List[Tuple[int, int, str]] = []

        # Quét n-gram từ lớn đến nhỏ (max_ngram_size -> 1)
        i = 0
        while i < n:
            # Bỏ qua từ hư từ chắc chắn không mở đầu tên thực thể
            if words[i].lower() in PURE_FUNCTION_WORDS:
                i += 1
                continue

            matched = False
            for span_len in range(min(self.config.max_ngram_size, n - i), 0, -1):
                span_words = words[i:i + span_len]
                span_text = " ".join(span_words)

                # Bỏ qua nếu span là ký tự đơn lẻ hoặc nằm trong protected patterns
                if span_len == 1 and len(span_text) <= 1:
                    continue
                if any(p.search(span_text) for p in PROTECTED_PATTERNS):
                    continue

                res = self.match_phrase(span_text, context_text=full_context)
                if res.decision == DecisionType.AUTO_CORRECT and res.top_candidate:
                    replacement = res.top_candidate.canonical_name
                    # Kiểm tra xem thay thế có thực sự khác không
                    if replacement.lower() != span_text.lower():
                        replaced_spans.append((i, i + span_len, replacement))
                        if res.traces:
                            matched_traces.extend(res.traces)
                        i += span_len
                        matched = True
                        break
                elif res.decision == DecisionType.UNCERTAIN and res.traces:
                    matched_traces.extend(res.traces)

            if not matched:
                i += 1

        if not replaced_spans:
            return text, matched_traces

        # Xây dựng lại văn bản sau khi thay thế
        out_words: List[str] = []
        cur_idx = 0
        for start, end, repl in replaced_spans:
            if start > cur_idx:
                out_words.extend(words[cur_idx:start])
            out_words.append(repl)
            cur_idx = end
        if cur_idx < n:
            out_words.extend(words[cur_idx:])

        return " ".join(out_words), matched_traces
