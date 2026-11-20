from __future__ import annotations

import logging
from typing import List, Optional, Tuple

from core.normalization.entity_matching.config import PhoneticMatchingConfig
from core.normalization.entity_matching.schemas import (
    AliasStatus,
    DecisionType,
    MatchCandidate,
)

_LOGGER = logging.getLogger(__name__)


class DecisionEngine:
    """Quyết định chuẩn hóa tự động (AUTO_CORRECT), nghi vấn (UNCERTAIN) hoặc giữ nguyên (KEEP_ORIGINAL)."""

    def __init__(self, config: Optional[PhoneticMatchingConfig] = None) -> None:
        self.config = config or PhoneticMatchingConfig.from_env()

    def decide(
        self,
        candidates: List[MatchCandidate],
    ) -> Tuple[DecisionType, Optional[MatchCandidate]]:
        if not candidates:
            return DecisionType.KEEP_ORIGINAL, None

        # Sắp xếp lại candidates theo combined_score
        candidates.sort(key=lambda c: c.combined_score, reverse=True)
        top1 = candidates[0]
        # Tìm đối thủ cạnh tranh thực sự (khác họ sản phẩm / canonical base)
        top2 = None
        for c in candidates[1:]:
            base1 = top1.canonical_name.split("(")[0].replace("Máy lọc không khí ", "").strip()
            base_c = c.canonical_name.split("(")[0].replace("Máy lọc không khí ", "").strip()
            if not (base1 in base_c or base_c in base1):
                top2 = c
                break

        margin = (top1.combined_score - top2.combined_score) if top2 else 1.0

        # Nếu alias bị REJECTED -> Không bao giờ tự động sửa
        if top1.alias_status == AliasStatus.REJECTED:
            return DecisionType.KEEP_ORIGINAL, top1

        # Nếu alias là CANDIDATE chưa verified -> Bắt buộc giữ mức UNCERTAIN (cần xác minh)
        if top1.alias_status == AliasStatus.CANDIDATE:
            if top1.combined_score >= self.config.uncertain_threshold:
                return DecisionType.UNCERTAIN, top1
            return DecisionType.KEEP_ORIGINAL, top1

        # Điều kiện AUTO_CORRECT:
        # 1. Combined score >= auto_correct_threshold
        # 2. Phonetic similarity >= 0.70 (ngăn chặn context override hoàn toàn chứng cứ âm vị)
        # 3. Khoảng cách với Top-2 (margin) >= min_margin_top2
        is_auto_correct = (
            top1.combined_score >= self.config.auto_correct_threshold
            and top1.phonetic_similarity >= 0.70
            and margin >= self.config.min_margin_top2
        )

        if is_auto_correct:
            return DecisionType.AUTO_CORRECT, top1

        # Điều kiện UNCERTAIN:
        # Có candidate tiềm năng nhưng chưa đủ điều kiện tự động sửa an toàn
        if top1.combined_score >= self.config.uncertain_threshold:
            return DecisionType.UNCERTAIN, top1

        # Không đủ độ tin cậy
        return DecisionType.KEEP_ORIGINAL, top1

