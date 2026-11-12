"""The seq2seq model runs only on text that lacks diacritics, not on normal or ASR text."""

import pytest

from core.normalization.config import NormalizationConfig
from core.normalization.model import ModelNormalizationResult
from core.normalization.normalizer import TextNormalizer, accented_ratio


class Echo:
    model_name = "echo"

    def normalize(self, text):
        return ModelNormalizationResult(text=text, success=True, model_used=True)


@pytest.mark.parametrize("text", ["sp nay co ship cod k a", "chị ơi con mau den k ạ", "sp nay co bh ko shop"])
def test_model_runs_on_teencode(text):
    assert TextNormalizer(NormalizationConfig(), model=Echo())._should_run_model(text)


@pytest.mark.parametrize("text", [
    "dạ em chào anh tuấn nha, e pi y bên em giá năm triệu hai trăm ngàn ạ",
    "Alo em, hôm trước anh có hỏi cái máy lọc không khí FPE đó, giờ bên em tính sao?",
    "shop ơi cho chị hỏi size bốn mươi còn không nha",
])
def test_model_skips_accented_and_asr_text(text):
    assert not TextNormalizer(NormalizationConfig(), model=Echo())._should_run_model(text)


def test_accented_ratio():
    assert accented_ratio("sp nay co ship cod k a") == 0
    assert accented_ratio("dạ em chào anh") == 0.5
