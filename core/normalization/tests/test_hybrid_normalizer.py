from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo
import pytest

from core.normalization.config import NormalizationConfig
from core.normalization.model import BaseTextNormalizationModel, ModelNormalizationResult
from core.normalization.normalizer import TextNormalizer

VIETNAM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
REF_TIME = datetime(2026, 11, 12, 10, 0, tzinfo=VIETNAM_TZ)


class EchoModel:
    model_name = "mock/echo"

    def normalize(self, text: str) -> ModelNormalizationResult:
        return ModelNormalizationResult(
            text=text,
            success=True,
            model_used=True,
            latency_ms=5.0,
            device="cpu",
        )


@pytest.fixture
def normalizer() -> TextNormalizer:
    return TextNormalizer(NormalizationConfig(), model=EchoModel())


def test_hybrid_voice_itn_pipeline(normalizer: TextNormalizer) -> None:
    # 1. BTC mandatory test case 1: bốn triệu tám trăm chín mươi -> 4.890.000
    res1 = normalizer.normalize("ừ em báo chị bốn triệu tám trăm chín mươi nhé")
    assert "4.890.000" in res1.normalized_text
    assert res1.status == "success"

    # 2. BTC mandatory test case 2: hai trăm bốn chín k -> 249.000
    res2 = normalizer.normalize("cái này hai trăm bốn chín k đúng không")
    assert "249.000" in res2.normalized_text
    assert res2.status == "success"

    # 3. Phone number
    res3 = normalizer.normalize("số điện thoại không chín tám một hai ba bốn năm sáu bảy")
    assert "0981234567" in res3.normalized_text
    assert res3.status == "success"

    # 4. Size (bare counts stay as words: core.speech ITN only rewrites money, phone, codes,
    #    dates, times, areas and names, so "hai người" / "một chút" are never touched)
    res4 = normalizer.normalize("cho anh mua hai sản phẩm size m")
    assert "mua hai sản phẩm" in res4.normalized_text
    assert "size M" in res4.normalized_text
    assert "mình" not in res4.normalized_text

    # 5. ASR phonetic correction
    res5 = normalizer.normalize("tư vấn máy lọc xao mi và e pia x")
    assert "Xiaomi" in res5.normalized_text
    assert "AirPure" in res5.normalized_text


def test_hybrid_chat_text_pipeline(normalizer: TextNormalizer) -> None:
    # Code-switching preservation
    res1 = normalizer.normalize("sp nay co ship cod k a")
    assert "sản phẩm" in res1.normalized_text
    assert "COD" in res1.normalized_text
    assert "ship" in res1.normalized_text
    assert "không" in res1.normalized_text

    # Color context
    res2 = normalizer.normalize("chị ơi con mau den k ạ")
    assert "màu đen" in res2.normalized_text
    assert "mau đến" not in res2.normalized_text

    # Telesale warranty context
    res3 = normalizer.normalize("sp nay co bh ko shop")
    assert "bảo hành" in res3.normalized_text
    assert "bao giờ" not in res3.normalized_text


def test_span_protection_against_hallucination() -> None:
    class MutatingModel:
        model_name = "mock/hallucinating"

        def normalize(self, text: str) -> ModelNormalizationResult:
            # Model tries to alter price or size
            bad_text = text.replace("4.890.000", "5.000.000").replace("size M", "size L")
            return ModelNormalizationResult(
                text=bad_text,
                success=True,
                model_used=True,
                latency_ms=10.0,
                device="cpu",
            )

    norm = TextNormalizer(NormalizationConfig(), model=MutatingModel())
    res = norm.normalize("giá bốn triệu tám trăm chín mươi size m")
    # Masking or validation must prevent the mutation from corrupting the result
    assert "5.000.000" not in res.normalized_text
