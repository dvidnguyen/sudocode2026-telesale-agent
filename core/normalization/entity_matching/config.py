from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


DEFAULT_RESOURCES_DIR = Path("D:/ViSoPhER/resources")
FALLBACK_CATALOG_PATH = Path("BTC-Data-Vong1-TEAMS/catalog/products.json")
FALLBACK_LEXICON_PATH = Path("core/speech/lexicon.json")


@dataclass(frozen=True)
class PhoneticMatchingConfig:
    enabled: bool = field(
        default_factory=lambda: os.getenv("HARNESS_PHONETIC_ENTITY_MATCHING", "on").lower() in ("1", "true", "on")
    )
    # Weights for combined similarity score
    weight_phoneme: float = 0.35
    weight_syllable: float = 0.30
    weight_alias: float = 0.15
    weight_context: float = 0.20

    # Decision thresholds: calibrated for high precision in production
    auto_correct_threshold: float = 0.82
    uncertain_threshold: float = 0.65
    min_margin_top2: float = 0.05  # required gap between Top-1 and competing product for AUTO_CORRECT

    # Context weights
    context_weight_category: float = 0.45
    context_weight_intent: float = 0.25
    context_weight_keywords: float = 0.30

    # Tone sensitivity
    tone_weight: float = 0.20  # penalty / discount for tone mismatch

    # Resource paths
    resources_dir: Path = DEFAULT_RESOURCES_DIR
    catalog_path: Path = FALLBACK_CATALOG_PATH
    lexicon_path: Path = FALLBACK_LEXICON_PATH

    # Limits
    top_k_candidates: int = 5
    max_ngram_size: int = 4

    @classmethod
    def from_env(cls) -> PhoneticMatchingConfig:
        enabled = os.getenv("HARNESS_PHONETIC_ENTITY_MATCHING", "on").lower() in ("1", "true", "on")
        res_dir_str = os.getenv("PHONETIC_RESOURCES_DIR")
        res_dir = Path(res_dir_str) if res_dir_str else DEFAULT_RESOURCES_DIR
        return cls(
            enabled=enabled,
            resources_dir=res_dir
        )

