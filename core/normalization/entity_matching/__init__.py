from __future__ import annotations

from typing import Any, List, Optional, Tuple

from core.normalization.entity_matching.config import PhoneticMatchingConfig
from core.normalization.entity_matching.matcher import PhoneticEntityMatcher
from core.normalization.entity_matching.schemas import (
    AliasStatus,
    DecisionType,
    EntityCorrectionTrace,
    MatchCandidate,
    MatchingResult,
    PhoneticRepresentation,
    PhoneticToken,
)

_GLOBAL_MATCHER: Optional[PhoneticEntityMatcher] = None


def get_matcher(config: Optional[PhoneticMatchingConfig] = None) -> PhoneticEntityMatcher:
    global _GLOBAL_MATCHER
    if _GLOBAL_MATCHER is None or config is not None:
        _GLOBAL_MATCHER = PhoneticEntityMatcher(config)
    return _GLOBAL_MATCHER


def normalize_with_phonetic_matching(
    text: str,
    context: Optional[str] = None,
    catalog: Any = None,
    config: Optional[PhoneticMatchingConfig] = None,
) -> Tuple[str, List[EntityCorrectionTrace]]:
    """Experimental API: Chuẩn hóa thực thể sử dụng phân tích âm vị học tiếng Việt."""
    cfg = config or PhoneticMatchingConfig.from_env()
    matcher = get_matcher(cfg)
    return matcher.normalize(text, context=context)


__all__ = [
    "PhoneticEntityMatcher",
    "PhoneticMatchingConfig",
    "normalize_with_phonetic_matching",
    "get_matcher",
    "DecisionType",
    "AliasStatus",
    "MatchCandidate",
    "MatchingResult",
    "EntityCorrectionTrace",
    "PhoneticToken",
    "PhoneticRepresentation",
]
