from __future__ import annotations

from typing import Any, List, Optional, Tuple

from core.normalization.entity_matching.phonetic_adapter import caculate_character_overlapping
from core.normalization.entity_matching.schemas import PhoneticRepresentation, PhoneticToken


# =============================================================================
# Phonetic Proximity Tables (Sub-phoneme distance)
# =============================================================================

INITIAL_PROXIMITY: dict[tuple[str, str], float] = {
    ("s", "s"): 1.0,
    ("k", "k"): 1.0,
    ("f", "f"): 1.0,
    ("b", "p"): 0.75,
    ("p", "b"): 0.75,
    ("t", "d"): 0.65,
    ("d", "t"): 0.65,
    ("t", "tʰ"): 0.70,
    ("tʰ", "t"): 0.70,
    ("m", "n"): 0.60,
    ("n", "m"): 0.60,
    ("ʝ", "z"): 0.85,
    ("z", "ʝ"): 0.85,
    ("ʝ", "r"): 0.70,
    ("r", "ʝ"): 0.70,
    ("k", "ɣ"): 0.60,
    ("ɣ", "k"): 0.60,
    ("t͡ɕ", "ʈ͡ʂ"): 0.85,  # ch vs tr
    ("ʈ͡ʂ", "t͡ɕ"): 0.85,
    ("ŋ", "ɲ"): 0.80,    # ng vs nh
    ("ɲ", "ŋ"): 0.80,
}

NUCLEUS_PROXIMITY: dict[tuple[str, str], float] = {
    ("a", "ă"): 0.85,
    ("ă", "a"): 0.85,
    ("ə", "ə̆"): 0.85,
    ("ə̆", "ə"): 0.85,
    ("e", "ɛ"): 0.80,
    ("ɛ", "e"): 0.80,
    ("o", "ɔ"): 0.80,
    ("ɔ", "o"): 0.80,
    ("u", "ɯ"): 0.75,
    ("ɯ", "u"): 0.75,
    ("i", "iə"): 0.70,
    ("iə", "i"): 0.70,
    ("u", "uə"): 0.70,
    ("uə", "u"): 0.70,
    ("a", "ɔ"): 0.60,  # "sao" (s a u̯) vs "sau" (s a u̯)
    ("ɔ", "a"): 0.60,
}

FINAL_PROXIMITY: dict[tuple[str, str], float] = {
    ("k", "k̟"): 0.90,  # c/k vs ch (ví dụ "ích" vs "ik")
    ("k̟", "k"): 0.90,
    ("ŋ", "ŋ̟"): 0.90,  # ng vs nh
    ("ŋ̟", "ŋ"): 0.90,
    ("t", "k"): 0.65,
    ("k", "t"): 0.65,
    ("n", "ŋ"): 0.70,
    ("ŋ", "n"): 0.70,
    ("n", "m"): 0.60,
    ("m", "n"): 0.60,
    ("j", "u̯"): 0.50,
    ("u̯", "j"): 0.50,
}

TONE_PROXIMITY: dict[tuple[Optional[str], Optional[str]], float] = {
    ("˧˩", "˧ˀ˥"): 0.85,  # hỏi vs ngã
    ("˧ˀ˥", "˧˩"): 0.85,
    (None, "˨˩"): 0.75,    # ngang vs huyền
    ("˨˩", None): 0.75,
    ("˧˥", "˧ˀ˩"): 0.65,  # sắc vs nặng
    ("˧ˀ˩", "˧˥"): 0.65,
}


def initial_similarity(init1: Optional[str], init2: Optional[str]) -> float:
    if init1 == init2:
        return 1.0
    if not init1 or not init2:
        return 0.15
    return INITIAL_PROXIMITY.get((init1, init2), 0.0)


def nucleus_similarity(nuc1: Optional[str], nuc2: Optional[str]) -> float:
    if nuc1 == nuc2:
        return 1.0
    if not nuc1 or not nuc2:
        return 0.0
    return NUCLEUS_PROXIMITY.get((nuc1, nuc2), 0.0)


def final_similarity(fin1: Optional[str], fin2: Optional[str]) -> float:
    if fin1 == fin2:
        return 1.0
    if not fin1 and not fin2:
        return 1.0
    if not fin1 or not fin2:
        return 0.20
    return FINAL_PROXIMITY.get((fin1, fin2), 0.0)


def tone_similarity(t1: Optional[str], t2: Optional[str]) -> float:
    if t1 == t2:
        return 1.0
    return TONE_PROXIMITY.get((t1, t2), 0.30)


def phoneme_tuple_similarity(
    p1: Optional[Tuple[Optional[str], Optional[str], str, Optional[str], Optional[str]]],
    p2: Optional[Tuple[Optional[str], Optional[str], str, Optional[str], Optional[str]]],
    tone_weight: float = 0.20,
) -> float:
    if p1 is None or p2 is None:
        return 0.0

    if p1 == p2:
        return 1.0

    init1, glide1, nuc1, fin1, tone1 = p1
    init2, glide2, nuc2, fin2, tone2 = p2

    sim_init = initial_similarity(init1, init2)
    sim_glide = 1.0 if glide1 == glide2 else 0.40
    sim_nuc = nucleus_similarity(nuc1, nuc2)
    sim_fin = final_similarity(fin1, fin2)
    sim_tone = tone_similarity(tone1, tone2)

    # Weights sum to 1.0: Nucleus (0.40), Initial (0.35), Final (0.20), Glide (0.05)
    base_score = 0.40 * sim_nuc + 0.35 * sim_init + 0.20 * sim_fin + 0.05 * sim_glide
    final_score = (1.0 - tone_weight) * base_score + tone_weight * sim_tone
    return max(0.0, min(1.0, final_score))


def syllable_token_similarity(tok1: PhoneticToken, tok2: PhoneticToken, tone_weight: float = 0.20) -> float:
    if not tok1.is_analyzable or not tok2.is_analyzable:
        # Fallback to character overlap if either token cannot be decomposed
        return caculate_character_overlapping(tok1.original, tok2.original)

    phoneme_sim = phoneme_tuple_similarity(tok1.phonemes, tok2.phonemes, tone_weight=tone_weight)
    char_sim = caculate_character_overlapping(tok1.original, tok2.original)
    # Blend: 80% phonetic structure, 20% surface character resemblance
    return 0.80 * phoneme_sim + 0.20 * char_sim


def phoneme_sequence_alignment(
    tokens1: List[PhoneticToken],
    tokens2: List[PhoneticToken],
    tone_weight: float = 0.20,
) -> float:
    """Dynamic Time Warping / Sequence Alignment similarity between two multi-syllable phrases."""
    n = len(tokens1)
    m = len(tokens2)
    if n == 0 or m == 0:
        return 0.0

    # DP table for maximum similarity alignment
    dp = [[0.0] * (m + 1) for _ in range(n + 1)]

    for i in range(1, n + 1):
        for j in range(1, m + 1):
            sim = syllable_token_similarity(tokens1[i - 1], tokens2[j - 1], tone_weight=tone_weight)
            dp[i][j] = max(
                dp[i - 1][j - 1] + sim,
                dp[i - 1][j],
                dp[i][j - 1]
            )

    max_len = max(n, m)
    total_score = dp[n][m] / max_len
    # Length mismatch penalty if length gap > 1
    len_diff = abs(n - m)
    penalty = 1.0 - (0.15 * len_diff)
    return max(0.0, min(1.0, total_score * max(0.5, penalty)))


def compute_phonetic_similarity(
    rep1: PhoneticRepresentation,
    rep2: PhoneticRepresentation,
    tone_weight: float = 0.20,
) -> Tuple[float, float, float]:
    """Trả về: (phoneme_similarity, syllable_similarity, character_similarity)."""
    if not rep1.tokens or not rep2.tokens:
        char_sim = caculate_character_overlapping(rep1.original_text, rep2.original_text)
        return (0.0, 0.0, char_sim)

    seq_sim = phoneme_sequence_alignment(rep1.tokens, rep2.tokens, tone_weight=tone_weight)

    # Phoneme tuple direct matching (if same length)
    if len(rep1.tokens) == len(rep2.tokens):
        tuple_sims = [
            phoneme_tuple_similarity(t1.phonemes, t2.phonemes, tone_weight=tone_weight)
            for t1, t2 in zip(rep1.tokens, rep2.tokens)
        ]
        direct_phoneme_sim = sum(tuple_sims) / len(tuple_sims)
    else:
        direct_phoneme_sim = seq_sim

    char_sim = caculate_character_overlapping(rep1.normalized_input, rep2.normalized_input)
    return (direct_phoneme_sim, seq_sim, char_sim)

