from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Tuple, List, Dict, Optional


class DecisionType(str, Enum):
    AUTO_CORRECT = "AUTO_CORRECT"
    UNCERTAIN = "UNCERTAIN"
    KEEP_ORIGINAL = "KEEP_ORIGINAL"


class AliasStatus(str, Enum):
    VERIFIED = "VERIFIED"
    CANDIDATE = "CANDIDATE"
    REJECTED = "REJECTED"


@dataclass(frozen=True)
class PhoneticToken:
    original: str
    token_type: str  # "vietnamese", "english", "vietlish", "abbreviation", "unknown"
    phonemes: Optional[Tuple[Optional[str], Optional[str], str, Optional[str], Optional[str]]] = None
    # tuple: (initial, glide, nucleus, final, tone)
    is_analyzable: bool = False
    error: Optional[str] = None


@dataclass(frozen=True)
class PhoneticRepresentation:
    original_text: str
    normalized_input: str
    tokens: List[PhoneticToken] = field(default_factory=list)
    language_type: str = "vietnamese"  # "vietnamese", "english", "vietlish", "mixed", "unknown"
    is_valid: bool = True
    error: Optional[str] = None

    @property
    def phoneme_tuples(self) -> List[Tuple]:
        return [tok.phonemes for tok in self.tokens if tok.phonemes is not None]


@dataclass
class AliasEntry:
    value: str
    status: AliasStatus = AliasStatus.CANDIDATE
    source: str = "manual"
    confidence: float = 1.0
    created_at: Optional[str] = None


@dataclass
class CatalogEntity:
    product_id: str
    canonical_name: str
    brand: str
    category: str
    aliases: List[str] = field(default_factory=list)
    alias_entries: List[AliasEntry] = field(default_factory=list)
    phonetic_representations: List[PhoneticRepresentation] = field(default_factory=list)


@dataclass
class MatchCandidate:
    product_id: str
    canonical_name: str
    brand: str
    matched_alias: str
    alias_status: AliasStatus = AliasStatus.CANDIDATE
    phonetic_similarity: float = 0.0
    syllable_similarity: float = 0.0
    alias_similarity: float = 0.0
    context_similarity: float = 0.0
    combined_score: float = 0.0
    method: str = "phonetic_matching"
    evidence: Dict[str, Any] = field(default_factory=dict)


@dataclass
class EntityCorrectionTrace:
    original: str
    replacement: str
    entity_type: str  # "product", "brand", "model"
    entity_id: str
    method: str
    phonetic_similarity: float
    context_similarity: float
    confidence: float
    decision: DecisionType
    matched_alias: str = ""
    top_candidates: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class MatchingResult:
    raw_text: str
    normalized_text: str
    decision: DecisionType
    top_candidate: Optional[MatchCandidate] = None
    all_candidates: List[MatchCandidate] = field(default_factory=list)
    traces: List[EntityCorrectionTrace] = field(default_factory=list)
    is_modified: bool = False
