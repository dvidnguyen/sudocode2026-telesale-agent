from __future__ import annotations

import pytest
from core.normalization.domain import DomainCorrector, DomainLexicon


@pytest.fixture
def corrector() -> DomainCorrector:
    return DomainCorrector()


def test_size_context_preservation(corrector: DomainCorrector) -> None:
    # Must not turn size m into 'mình'
    res_m = corrector.correct("shop còn size m không")
    assert "size M" in res_m.text
    assert "mình" not in res_m.text

    # Must not turn size s into 'sao'
    res_s = corrector.correct("tư vấn size s giúp em")
    assert "size S" in res_s.text
    assert "sao" not in res_s.text


def test_color_context_correction(corrector: DomainCorrector) -> None:
    # Must turn 'con mau den' into 'màu đen', not 'mau đến'
    res = corrector.correct("chị ơi con mau den k ạ")
    assert "màu đen" in res.text
    assert "mau đến" not in res.text


def test_asr_phonetic_error_correction(corrector: DomainCorrector) -> None:
    res = corrector.correct("mua máy Xiao Mi và e pia x")
    assert "Xiaomi" in res.text
    assert "AirPure X" in res.text or "AirPure x" in res.text


def test_ecommerce_code_switching_and_teencode(corrector: DomainCorrector) -> None:
    res = corrector.correct("sp nay co ship cod k a")
    assert "sản phẩm" in res.text
    assert "COD" in res.text
    assert "không" in res.text
    # English terms must be preserved
    assert "ship" in res.text

    # Bảo hành context
    res_bh = corrector.correct("sp nay co bh ko shop")
    assert "bảo hành" in res_bh.text
    assert "bao giờ" not in res_bh.text
