from __future__ import annotations

import itertools
import json
import logging
import os
import re
import unicodedata
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

_LOGGER = logging.getLogger(__name__)


# =============================================================================
# 1. Vietnamese Phonetic Tables & Syllable Representation
# =============================================================================

@dataclass
class VietnameseSyllable:
    initial: Optional[str] = None
    glide: Optional[str] = None
    nucleus: Optional[str] = None
    final: Optional[str] = None
    tone: Optional[str] = None

    def as_tuple(self) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str], Optional[str]]:
        return (self.initial, self.glide, self.nucleus, self.final, self.tone)

    def __str__(self) -> str:
        res = ""
        if self.initial: res += self.initial
        if self.glide: res += self.glide
        if self.nucleus: res += self.nucleus
        if self.final: res += self.final
        if self.tone: res += self.tone
        return res


class VietnameseGraphemesToPhonemes:
    Initial: Dict[str, str] = {
        "ngh": "ŋ", "ng": "ŋ", "ph": "f", "th": "tʰ", "dz": "ʝ", "gi": "ʝ",
        "gh": "ɣ", "gk": "ɣ", "ch": "t͡ɕ", "ck": "t͡ɕ", "tr": "ʈ͡ʂ", "nh": "ɲ",
        "nk": "ɲ", "kh": "χ", "qu": "kʷ", "f": "f", "m": "m", "b": "b",
        "p": "p",  # Giữ p là p (trong source gốc để p: b nhưng p đọc là p trong tiếng Việt/mượn)
        "c": "k", "k": "k", "v": "v", "d": "ʝ", "j": "ʝ", "z": "z",
        "y": "ʝ", "t": "t", "đ": "d", "n": "n", "r": "r", "x": "s",
        "s": "s", "l": "l", "h": "h", "g": "ɣ", "w": "kʷ"
    }

    Glide: Dict[str, str] = {
        "u": "u̯",
        "o": "u̯"
    }

    Nucleus: Dict[str, str] = {
        "iê": "iə", "yê": "iə", "ia": "iə", "ya": "iə",
        "uô": "uə", "ua": "uə", "ươ": "ɯə", "ưa": "ɯə",
        "uh": "u", "a": "a", "ă": "ă", "â": "ə̆", "i": "i",
        "j": "i", "y": "i", "e": "ɛ", "ê": "e", "u": "u",
        "ư": "ɯ", "o": "ɔ", "oo": "ɔ", "ô": "o", "ơ": "ə"
    }

    Final: Dict[str, str] = {
        "nh": "ŋ̟", "nk": "ŋ̟", "ng": "ŋ", "ngk": "ŋ",
        "ch": "k̟", "i": "j", "y": "j", "m": "m", "n": "n",
        "p": "p", "t": "t", "c": "k", "k": "k", "u": "u̯", "o": "u̯"
    }


class VietnameseDecomposer:
    @classmethod
    def get_tone(cls, word: str) -> Tuple[Optional[str], str]:
        tone_map = {
            '\u0300': '˨˩',    # Huyền
            '\u0301': '˧˥',    # Sắc
            '\u0303': '˧ˀ˥',   # Ngã
            '\u0309': '˧˩',    # Hỏi
            '\u0323': '˧ˀ˩',   # Nặng
        }
        decomposed = unicodedata.normalize('NFD', word)
        tone = None
        remaining = ''
        for char in decomposed:
            if char in tone_map:
                tone = tone_map[char]
            else:
                remaining += char
        remaining = unicodedata.normalize('NFC', remaining)
        return tone, remaining

    @classmethod
    def get_onset(cls, word: str) -> Tuple[Optional[str], str]:
        onsets = sorted(list(VietnameseGraphemesToPhonemes.Initial.keys()), key=len, reverse=True)
        for onset in onsets:
            if word.startswith(onset):
                if onset != "q":
                    word = word[len(onset):]
                return onset, word
        return None, word

    @classmethod
    def get_medial(cls, word: str) -> Tuple[Optional[str], str]:
        if word.startswith("q"):
            word = word[2:] if word.startswith("qu") else word[1:]
            return "u", word

        o_medial_cases = ["oa", "oă", "oe"]
        for c in o_medial_cases:
            if word.startswith(c):
                return "o", word[1:]

        if word.startswith("ua") or word.startswith("uô"):
            return None, word

        nucleuses = ['ê', 'y', 'ơ', 'a', 'â', 'ya']
        for n in nucleuses:
            if word.startswith("u" + n):
                return "u", word[1:]

        return None, word

    @classmethod
    def get_nucleus(cls, word: str) -> Tuple[Optional[str], str]:
        nucleuses = sorted(list(VietnameseGraphemesToPhonemes.Nucleus.keys()), key=len, reverse=True)
        for n in nucleuses:
            if word.startswith(n):
                return n, word[len(n):]
        return None, word

    @classmethod
    def get_coda(cls, word: str) -> Optional[str]:
        codas = sorted(list(VietnameseGraphemesToPhonemes.Final.keys()), key=len, reverse=True)
        for c in codas:
            if word == c:
                return word
        return None

    @classmethod
    def split_grapheme(cls, word: str) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
        onset, rem1 = cls.get_onset(word)
        medial, rem2 = cls.get_medial(rem1)
        nucleus, rem3 = cls.get_nucleus(rem2)
        coda = cls.get_coda(rem3) if rem3 else None
        return onset, medial, nucleus, coda


def is_Vietnamese(onset: Optional[str], medial: Optional[str], nucleus: Optional[str], coda: Optional[str], tone: Optional[str]) -> bool:
    if nucleus is None:
        return False
    if onset == "k" and (not medial) and nucleus not in ["i", "y", "e", "ê", "iê", "yê", "ia", "ya"]:
        return False
    if onset == "c" and (not medial) and nucleus in ["i", "y", "e", "ê", "iê", "yê", "ia", "ya"]:
        return False
    if onset == "q" and medial != "u":
        return False
    if onset == "gh" and (not medial) and nucleus not in ["i", "e", "ê", "iê"]:
        return False
    if onset == "g" and (not medial) and nucleus in ["i", "e", "ê", "iê"]:
        return False
    if onset in ["r", "gi"] and medial:
        return False
    if medial == "o" and nucleus not in ["a", "ă", "e"]:
        return False
    if medial and nucleus in ["u", "oo", "o", "ua", "uô", "ươ", "ưa", "ư"]:
        return False
    return True


def analyze_Vietnamese_word(word: str) -> Tuple[bool, Optional[Tuple[Optional[str], Optional[str], str, Optional[str], Optional[str]]]]:
    """Phân tích một từ tiếng Việt thành (initial, glide, nucleus, final, tone)."""
    word = unicodedata.normalize("NFC", word.lower().strip())
    tone, base_word = VietnameseDecomposer.get_tone(word)
    onset, medial, nucleus, coda = VietnameseDecomposer.split_grapheme(base_word)

    if onset == "gi" and nucleus is None:
        nucleus = "i"
    if onset == "y" and tone is not None:
        onset = None
        nucleus = "y"

    if nucleus is None:
        return False, None

    initial = VietnameseGraphemesToPhonemes.Initial.get(onset) if onset else None
    glide = VietnameseGraphemesToPhonemes.Glide.get(medial) if medial else None
    nucleus_ph = VietnameseGraphemesToPhonemes.Nucleus.get(nucleus, nucleus)
    final = VietnameseGraphemesToPhonemes.Final.get(coda) if coda else None

    return True, (initial, glide, nucleus_ph, final, tone)


# =============================================================================
# 2. English & IPA Mapping
# =============================================================================

class EnglishPhomesToVietnamesePhonemes:
    ConsonantsToInitials: Dict[str, str] = {
        "tʃ": "t͡ɕ", "tr": "t͡ɕ", "b": "b", "d": "d", "ð": "tʰ", "f": "f",
        "ɡ": "ɣ", "h": "h", "j": "t͡ɕ", "k": "k", "l": "l", "m": "m",
        "n": "n", "p": "p", "r": "r", "s": "s", "ʃ": "s", "t": "t",
        "θ": "tʰ", "v": "v", "w": "kʷ", "z": "z", "ʒ": "z"
    }

    ConsonantsToFinals: Dict[str, str] = {
        "əl": "u̯", "k": "k", "ɡ": "k", "d": "k", "m": "m", "lm": "m",
        "n": "n", "ŋ": "ŋ", "p": "p", "b": "p", "t": "t", "ʃ": "t",
        "s": "t", "ɪ": "j"
    }

    VowelsToNuclei: Dict[str, List[str]] = {
        "ɪər": ["iə"], "ær": ["a", "ă"], "ɑr": ["a", "ă"], "ɒr": ["ɔ"],
        "ɛr": ["ɛ"], "er": ["ɛ"], "ɪr": ["i"], "ɔr": ["ɔ", "o"],
        "ɜr": ["ə", "ə̆"], "ʌr": ["ə̆"], "ʊr": ["ə", "ə̆"], "ər": ["ə", "ə̆"],
        "iə": ["iə"], "uə": ["uə"], "əl": ["o"], "ɑ": ["a", "ă"],
        "i": ["i"], "ɔ": ["ɔ"], "u": ["u"], "ɒ": ["ɔ"], "æ": ["a", "ă"],
        "ɛ": ["ɛ"], "ɪ": ["i"], "ʊ": ["u"], "ʌ": ["ə̆"], "ə": ["ə", "ə̆"]
    }

    VowelsToVowels: Dict[str, List[str]] = {
        "aɪ": ["a", "j"], "oʊ": ["ə", "u̯"], "aʊ": ["a", "u̯"],
        "ɔɪ": ["ɔ", "j"], "ɪər": ["i", "a"]
    }

    FinalsToTones: Dict[str, List[str]] = {
        "k": ["˧˥", "˧ˀ˩"], "ɡ": ["˧˥"], "p": ["˧˥", "˧ˀ˩"],
        "b": ["˧˥", "˧ˀ˩"], "t": ["˧˥", "˧ˀ˩"], "d": ["˧˥", "˧ˀ˩"],
        "ʃ": ["˧˥", "˧ˀ˩"], "s": ["˧˥", "˧ˀ˩"]
    }


def preprocess_IPA(ipa: str) -> str:
    ipa = unicodedata.normalize('NFD', ipa)
    ipa = "".join(char for char in ipa if unicodedata.category(char) != 'Mn')
    ipa = ipa.replace("ː", "").replace("ɐ", "ɑ").replace("ţ", "t").replace("ɑ˞", "ɑr")
    ipa = ipa.replace("ɔ˞", "ɔr").replace("ɚr", "er").replace("ɝr", "ɜr")
    ipa = ipa.replace("ᵻ", "i").replace("ɾ", "t").replace("or", "ɔr").replace("ʔ", "tə")
    ipa = ipa.replace("n̩", "n").replace("ɫ", "l").replace("-", "").replace("ʤ", "dʒ")
    ipa = ipa.replace(";", ".").replace("/", "").replace("ɟ", "j").replace(",", "")
    return ipa


def decompose_English_consonant(consonants: str, is_initial: bool = True) -> str:
    English_consonants = [
        "tʃ", "dʒ", "tr", "dj", "lj", "nj", "sj", "tj", "θj", "zj",
        "b", "h", "j", "k", "s", "l", "m", "n", "ŋ", "t", "θ", "v",
        "w", "z", "ʒ", "d", "ð", "p", "r", "ʃ", "f", "ɡ", "β", "x", "o", "c", "ɕ", "ɲ"
    ]
    all_consonants = []
    remaining = consonants
    for _ in range(len(consonants)):
        matched = False
        for consonant in English_consonants:
            if remaining.startswith(consonant):
                all_consonants.append(consonant)
                remaining = remaining[len(consonant):]
                matched = True
                break
        if not matched or not remaining:
            break

    if not all_consonants:
        return consonants[0] if consonants else ""
    return all_consonants[-1] if is_initial else all_consonants[0]


def split_syllable_to_phoneme(syllable: str) -> Tuple[str, str, str]:
    syllable = preprocess_IPA(syllable)
    vowels = [
        "ɪa", "aɪər", "aʊər", "ɔɪər", "ɛər", "ɪər", "ʊər", "eɪ", "aɪ", "aʊ", "oʊ", "ɔɪ",
        "ɑr", "ær", "ɒr", "ɛr", "er", "ɪr", "ɔr", "ʊr", "ɜr", "ʌr", "ər", "əl",
        "ɑ", "ɒ", "æ", "ɛ", "ɜ", "ɪ", "i", "ɔ", "ʊ", "u", "ʌ", "ə", "e"
    ]
    if not syllable:
        return "", "", ""

    start_idx = len(syllable)
    end_idx = len(syllable)
    for vowel in vowels:
        if vowel in syllable:
            start_idx = syllable.index(vowel)
            end_idx = start_idx + len(vowel)
            break

    initial = syllable[:start_idx]
    vowel = syllable[start_idx:end_idx]
    final = syllable[end_idx:]
    return initial, vowel, final


def split_IPA_to_syllable(ipa: str) -> List[str]:
    ipa = preprocess_IPA(ipa)
    if re.search(r"[ˌˈ·.']", ipa):
        for c in "ˌˈ·.'":
            ipa = ipa.replace(c, " ")
        return ipa.split()
    return [ipa] if ipa else []


def analyze_English_syllable(syllable: str) -> List[List[Any]]:
    syllable = re.sub("ː", "", syllable)
    initial, vowel, final = split_syllable_to_phoneme(syllable)
    if initial:
        initial = decompose_English_consonant(initial, is_initial=True)
    if final:
        final = decompose_English_consonant(final, is_initial=False)

    if not vowel:
        return []

    similar_syllables: List[List[Any]] = []
    base_onset = EnglishPhomesToVietnamesePhonemes.ConsonantsToInitials.get(initial, None) if initial else None

    if vowel in EnglishPhomesToVietnamesePhonemes.VowelsToVowels:
        parts = EnglishPhomesToVietnamesePhonemes.VowelsToVowels[vowel]
        similar_syllables.append([base_onset, None, parts[0], parts[1], None])
        return similar_syllables

    nuclei = EnglishPhomesToVietnamesePhonemes.VowelsToNuclei.get(vowel, [vowel])
    coda = EnglishPhomesToVietnamesePhonemes.ConsonantsToFinals.get(final, None) if final else None
    tone = EnglishPhomesToVietnamesePhonemes.FinalsToTones.get(final, [None])[0] if final else None

    for n in nuclei:
        similar_syllables.append([base_onset, None, n, coda, tone])

    return similar_syllables


def analyze_English_word(word: str, path_English_IPA: Optional[str] = None) -> Tuple[bool, Optional[List[Any]]]:
    word = unicodedata.normalize("NFC", word.lower().strip())
    if len(word) <= 1:
        return False, None

    ipa = None
    if path_English_IPA and os.path.exists(path_English_IPA):
        try:
            with open(path_English_IPA, "r", encoding="utf-8") as f:
                wordnet = json.load(f)
            ipa = wordnet.get(word)
        except Exception as e:
            _LOGGER.debug("Could not read English IPA: %s", e)

    if not ipa:
        # Fallback heuristic English pronunciation for common loanwords in catalog
        loanwords_ipa = {
            "air": "ɛr", "pure": "pjʊr", "pro": "proʊ", "mini": "mɪni",
            "smart": "smɑrt", "lite": "laɪt", "fan": "fæn", "tower": "taʊər",
            "xiaomi": "ʃaʊmi", "samsung": "sæmsʌŋ", "panasonic": "pænəsɑnɪk",
            "philips": "fɪlɪps", "lock": "lɑk", "senko": "sɛŋkoʊ",
            "urban": "ɜrbən", "classic": "klæsɪk", "run": "rʌn", "speed": "spid"
        }
        ipa = loanwords_ipa.get(word)

    if not ipa:
        return False, None

    syllables = split_IPA_to_syllable(ipa)
    results = []
    for syl in syllables:
        analyzed = analyze_English_syllable(syl)
        if analyzed:
            results.append(analyzed[0])
    return (True, results) if results else (False, None)


# =============================================================================
# 3. Grapheme, Abbreviation & Social Media Normalization Utilities
# =============================================================================

def analyze_grapheme(word: str) -> List[str]:
    word = unicodedata.normalize("NFC", word)
    vowel_pattern = r"[aáàảãạăắặằẳẵâấầậẩẫiíìĩịỉeéèẻẽẹêếềểễệoóòỏõọôốồổỗộơớờởỡợuúùủũụưứừửữựyýỳỷỹỵ]"
    if not re.search(vowel_pattern, word):
        return [word]

    pattern = r"(ngh|spr|str|nh|ph|ng|kh|qu|gh|gi|ch|tr|th|pr|sp|sl|p|h|t|d|z|g|k|c|r|n|m|q|b|v|j|đ|x|s|l|w|y|f)*" + vowel_pattern + r"+(nh|ng|ch|b|n|h|k|g|c|m|p|t|w|l|r|d|s|f|j|x|z|y|q|v)*"
    words = [m.group() for m in re.finditer(pattern, word, re.IGNORECASE)]
    return words if words else [word]


def analyze_abbreviation(word: str) -> List[str]:
    """Tách cụm viết tắt ASR hoặc SKU thành các thành phần âm tiết."""
    if word.isdigit():
        return [word]
    initials = list(VietnameseGraphemesToPhonemes.Initial.keys())
    syllable_pattern = (
        r"(ngh|nh|ph|ng|kh|qu|gh|gi|ch|tr|th|p|h|t|d|g|k|c|r|n|m|q|b|v|đ|x|s|l|y|z|f)?"
        r"[aáàảãạăắặằẳẵâấầậẩẫiíìĩịỉeéèẻẽẹêếềểễệoóòỏõọôốồổỗộơớờởỡợuúùủũụưứừửữựyýỳỷỹỵ]+"
        r"(nh|ng|ch|n|c|m|p|t|y)?"
    )
    abbreviations = []
    remaining = word
    for _ in range(len(word)):
        if not remaining:
            break
        m = re.search(syllable_pattern, remaining, re.IGNORECASE)
        if m and remaining.startswith(m.group()):
            abbreviations.append(m.group())
            remaining = remaining[len(m.group()):]
            continue
        matched_init = False
        for init in initials:
            if remaining.startswith(init):
                abbreviations.append(init)
                remaining = remaining[len(init):]
                matched_init = True
                break
        if not matched_init:
            abbreviations.append(remaining[0])
            remaining = remaining[1:]
    return abbreviations


def normalize_telex(word: str) -> str:
    """Sửa lỗi gõ telex cơ bản (s -> sắc, f -> huyền, r -> hỏi, x -> ngã, j -> nặng)."""
    tone_map = {'s': '\u0301', 'f': '\u0300', 'r': '\u0309', 'x': '\u0303', 'j': '\u0323'}
    if not word or len(word) < 2:
        return word
    last = word[-1].lower()
    if last in tone_map:
        base = word[:-1]
        vowels = "aeiouyáàảãạéèẻẽẹíìỉĩịóòỏõọúùủũụýỳỷỹỵăâêôơư"
        for i in range(len(base) - 1, -1, -1):
            if base[i].lower() in vowels:
                return unicodedata.normalize("NFC", base[:i] + base[i] + tone_map[last] + base[i+1:])
    return word


def caculate_character_overlapping(word1: str, word2: str) -> float:
    """Tính độ trùng lặp ký tự theo LCS (Longest Common Subsequence)."""
    n, m = len(word1), len(word2)
    if n == 0 or m == 0:
        return 0.0
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            if word1[i - 1].lower() == word2[j - 1].lower():
                dp[i][j] = dp[i - 1][j - 1] + 1
            else:
                dp[i][j] = max(dp[i - 1][j], dp[i][j - 1])
    return dp[n][m] / max(n, m)
