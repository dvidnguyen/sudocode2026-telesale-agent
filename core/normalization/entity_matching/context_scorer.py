from __future__ import annotations

import re
from typing import Any, Dict, Optional

from core.normalization.entity_matching.config import PhoneticMatchingConfig
from core.normalization.entity_matching.schemas import MatchCandidate

CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "air_purifier": [
        "máy lọc không khí", "máy lọc", "lọc không khí", "màng lọc", "phòng ngủ", "bụi mịn", "pm2.5", "m2", "mét vuông"
    ],
    "fan": [
        "quạt", "quạt đứng", "quạt cây", "quạt tháp", "inverter", "mát", "gió"
    ],
    "water_purifier": [
        "máy lọc nước", "lọc nước", "lõi lọc", "ro", "nước máy", "karofi"
    ],
    "air_fryer": [
        "nồi chiên", "không dầu", "nồi chiên không dầu", "lít", "dung tích"
    ],
    "mother_baby": [
        "bình sữa", "máy hút sữa", "xe đẩy", "trẻ em", "bé", "hâm sữa", "sữa"
    ]
}

INTENT_KEYWORDS: list[str] = [
    "hỏi giá", "bao nhiêu", "giá", "còn hàng", "tồn kho", "mua", "chốt", "đặt", "lấy", "tư vấn", "xem"
]


class ContextScorer:
    """Đánh giá mức độ phù hợp của candidate với ngữ cảnh hội thoại."""

    def __init__(self, config: Optional[PhoneticMatchingConfig] = None) -> None:
        self.config = config or PhoneticMatchingConfig.from_env()

    def score(
        self,
        candidate: MatchCandidate,
        context_text: str,
        additional_context: Optional[Dict[str, Any]] = None,
    ) -> float:
        if not context_text:
            return 0.50  # Neutral prior if no context is provided

        ctx_lower = context_text.lower()
        score = 0.0

        # 1. Category Score (0.45)
        cat_match = 0.0
        # Suy luận category từ candidate canonical name / brand
        cand_cat = ""
        c_name = candidate.canonical_name.lower()
        b_name = (candidate.brand or "").lower()
        if "lọc không khí" in c_name or "airpure" in c_name or "ax40" in c_name or "smart 4" in c_name or b_name in ("xiaomi", "airpure", "samsung"):
            cand_cat = "air_purifier"
        elif "quạt" in c_name or "fan" in c_name or b_name in ("panasonic", "senko"):
            cand_cat = "fan"
        elif "lọc nước" in c_name or "karofi" in c_name or b_name in ("karofi", "kangaroo"):
            cand_cat = "water_purifier"
        elif "nồi chiên" in c_name:
            cand_cat = "air_fryer"

        if cand_cat and cand_cat in CATEGORY_KEYWORDS:
            keywords = CATEGORY_KEYWORDS[cand_cat]
            matched_kws = [kw for kw in keywords if kw in ctx_lower]
            if matched_kws:
                cat_match = min(1.0, 0.40 + 0.20 * len(matched_kws))

        # 2. Intent Score (0.25)
        intent_match = 0.0
        matched_intents = [kw for kw in INTENT_KEYWORDS if kw in ctx_lower]
        if matched_intents:
            intent_match = min(1.0, 0.50 + 0.15 * len(matched_intents))

        # 3. Brand Score (0.30)
        brand_match = 0.0
        if candidate.brand and candidate.brand.lower() in ctx_lower:
            brand_match = 1.0
        elif candidate.product_id.startswith("BRAND-"):
            brand_match = 0.80

        # Kết hợp theo trọng số
        w_cat = self.config.context_weight_category
        w_intent = self.config.context_weight_intent
        w_kw = self.config.context_weight_keywords

        total_context_score = w_cat * cat_match + w_intent * intent_match + w_kw * brand_match
        return round(max(0.0, min(1.0, total_context_score)), 4)

