from __future__ import annotations

import logging
from typing import Dict, List, Optional, Tuple

from core.normalization.entity_matching.catalog_aliases import CatalogAliasManager
from core.normalization.entity_matching.config import PhoneticMatchingConfig
from core.normalization.entity_matching.phonetic_encoder import PhoneticEncoder
from core.normalization.entity_matching.phonetic_similarity import compute_phonetic_similarity
from core.normalization.entity_matching.schemas import (
    AliasEntry,
    AliasStatus,
    CatalogEntity,
    MatchCandidate,
    PhoneticRepresentation,
)

_LOGGER = logging.getLogger(__name__)


class CandidateRetriever:
    """Truy vấn và xếp hạng các ứng viên Catalog dựa trên biểu diễn âm vị và alias."""

    def __init__(
        self,
        alias_manager: Optional[CatalogAliasManager] = None,
        encoder: Optional[PhoneticEncoder] = None,
        config: Optional[PhoneticMatchingConfig] = None,
    ) -> None:
        self.config = config or PhoneticMatchingConfig.from_env()
        self.alias_manager = alias_manager or CatalogAliasManager(self.config)
        self.encoder = encoder or PhoneticEncoder(self.config)
        self._index: List[Tuple[CatalogEntity, AliasEntry, PhoneticRepresentation]] = []
        self._build_index()

    def _build_index(self) -> None:
        """Precompute phonetic representation cho tất cả các aliases của Catalog."""
        self._index.clear()
        entities = self.alias_manager.get_all_entities()
        for ent in entities:
            for alias_entry in ent.alias_entries:
                if alias_entry.status == AliasStatus.REJECTED:
                    continue
                rep = self.encoder.encode(alias_entry.value)
                self._index.append((ent, alias_entry, rep))

    def retrieve(
        self,
        query: str,
        query_rep: Optional[PhoneticRepresentation] = None,
        top_k: int = 5,
    ) -> List[MatchCandidate]:
        if query_rep is None:
            query_rep = self.encoder.encode(query)

        candidates: List[MatchCandidate] = []

        q_len = len(query_rep.tokens)
        for ent, alias_entry, alias_rep in self._index:
            # So khớp chính xác chuỗi (Exact match)
            if query.lower().strip() == alias_entry.value.lower().strip():
                cand = MatchCandidate(
                    product_id=ent.product_id,
                    canonical_name=ent.canonical_name,
                    brand=ent.brand,
                    matched_alias=alias_entry.value,
                    alias_status=alias_entry.status,
                    phonetic_similarity=1.0,
                    syllable_similarity=1.0,
                    alias_similarity=1.0,
                    combined_score=1.0,
                    method="exact_alias_match",
                    evidence={"exact": True}
                )
                candidates.append(cand)
                continue

            # Lọc nhanh độ dài âm tiết: bỏ qua nếu chênh lệch độ dài lớn hơn 1 âm tiết
            a_len = len(alias_rep.tokens)
            if abs(q_len - a_len) > 1:
                continue

            # Tính điểm tương đồng âm vị (Phonetic & Syllable similarity)
            phoneme_sim, syl_sim, char_sim = compute_phonetic_similarity(
                query_rep,
                alias_rep,
                tone_weight=self.config.tone_weight
            )

            # Heuristic alias boost cho Verified Alias
            alias_sim = char_sim
            if alias_entry.status == AliasStatus.VERIFIED:
                alias_sim = min(1.0, alias_sim + 0.10)

            # Điểm sơ bộ cho retrieval stage
            initial_score = 0.50 * phoneme_sim + 0.35 * syl_sim + 0.15 * alias_sim

            if initial_score >= 0.40:
                cand = MatchCandidate(
                    product_id=ent.product_id,
                    canonical_name=ent.canonical_name,
                    brand=ent.brand,
                    matched_alias=alias_entry.value,
                    alias_status=alias_entry.status,
                    phonetic_similarity=round(phoneme_sim, 4),
                    syllable_similarity=round(syl_sim, 4),
                    alias_similarity=round(alias_sim, 4),
                    combined_score=round(initial_score, 4),
                    method="phonetic_retrieval",
                    evidence={
                        "char_overlap": round(char_sim, 4),
                        "query_lang": query_rep.language_type,
                        "alias_lang": alias_rep.language_type
                    }
                )
                candidates.append(cand)

        # Sắp xếp và loại trùng theo product_id (giữ điểm cao nhất cho mỗi product_id)
        candidates.sort(key=lambda c: c.combined_score, reverse=True)
        unique_map: Dict[str, MatchCandidate] = {}
        for c in candidates:
            if c.product_id not in unique_map or c.combined_score > unique_map[c.product_id].combined_score:
                unique_map[c.product_id] = c

        results = list(unique_map.values())
        results.sort(key=lambda c: c.combined_score, reverse=True)
        return results[:top_k]
