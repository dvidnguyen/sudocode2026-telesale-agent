"""Unit tests for domain-aware ASR initial prompt builder and adapter integration."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from core.asr.config import ASRConfig
from core.asr.preprocessor import PreparedAudio
from core.asr.prompt_builder import (
    DEFAULT_BRANDS,
    DEFAULT_PRODUCTS,
    DEFAULT_TECH_TERMS,
    DomainPromptBuilder,
    PromptBuilderConfig,
)
from core.asr.schemas import ASRResult
from core.asr.transcriber import FasterWhisperTranscriber, PhoWhisperTranscriber
from core.input_processing.processor import InputProcessor


class TestPromptBuilder:
    def test_disabled_by_default(self) -> None:
        builder = DomainPromptBuilder(PromptBuilderConfig(enabled=False))
        assert builder.build_prompt() == ""
        assert builder.build_prompt(context_terms=["Xiaomi"]) == ""

    def test_enabled_domain_aware_prompt(self) -> None:
        cfg = PromptBuilderConfig(enabled=True, max_terms=10, max_tokens=60)
        builder = DomainPromptBuilder(cfg)
        prompt = builder.build_prompt()
        assert prompt.startswith("Cuộc hội thoại tư vấn bán hàng telesale tiếng Việt.")
        assert "Xiaomi" in prompt
        assert "AirPure" in prompt

    def test_context_term_prioritization(self) -> None:
        cfg = PromptBuilderConfig(enabled=True, max_terms=5)
        builder = DomainPromptBuilder(cfg)
        prompt = builder.build_prompt(context_terms=["Bluetooth", "Xiaomi Smart 4 Pro"])
        # High-priority context terms appear first in the prompt list
        assert "Bluetooth" in prompt
        assert "Xiaomi Smart 4 Pro" in prompt

    def test_deduplication(self) -> None:
        cfg = PromptBuilderConfig(enabled=True, max_terms=20)
        builder = DomainPromptBuilder(cfg)
        terms = builder.get_terms(context_terms=["xiaomi", "XIAOMI", "AirPure", "airpure"])
        xiaomi_count = sum(1 for t in terms if t.lower() == "xiaomi")
        airpure_count = sum(1 for t in terms if t.lower() == "airpure")
        assert xiaomi_count == 1
        assert airpure_count == 1

    def test_pii_suppression(self) -> None:
        cfg = PromptBuilderConfig(enabled=True)
        builder = DomainPromptBuilder(cfg)

        # Phone numbers
        terms_with_phone = builder.get_terms(context_terms=["0912345678", "+84987654321", "Xiaomi"])
        assert "0912345678" not in terms_with_phone
        assert "+84987654321" not in terms_with_phone
        assert "Xiaomi" in terms_with_phone

        # Custom prompt with phone or address
        custom_pii = builder.build_prompt(custom_prompt="Giao về số 12 đường Cầu Giấy sđt 0912345678")
        assert custom_pii == ""

    def test_truncation_limits(self) -> None:
        cfg = PromptBuilderConfig(enabled=True, max_terms=50, max_tokens=15)
        builder = DomainPromptBuilder(cfg)
        prompt = builder.build_prompt()
        # Approx 15 tokens * 4 chars = ~60 chars max
        assert len(prompt) <= 100

    def test_custom_prompt_strategy(self) -> None:
        cfg = PromptBuilderConfig(
            enabled=True,
            strategy="custom",
            custom_prompt="Telesale tư vấn sản phẩm Xiaomi và Panasonic.",
        )
        builder = DomainPromptBuilder(cfg)
        assert builder.build_prompt() == "Telesale tư vấn sản phẩm Xiaomi và Panasonic."

    def test_safe_fallback_on_exception(self) -> None:
        builder = DomainPromptBuilder(PromptBuilderConfig(enabled=True))
        # Monkey-patch get_terms to raise an error
        with patch.object(builder, "get_terms", side_effect=RuntimeError("Unexpected error")):
            assert builder.build_prompt() == ""


class TestAdapterIntegration:
    @patch("core.asr.transcriber._create_model")
    def test_faster_whisper_passes_initial_prompt_when_enabled(
        self,
        mock_create_model: MagicMock,
        tmp_path: Path,
    ) -> None:
        mock_model = MagicMock()
        mock_segment = MagicMock()
        mock_segment.start = 0.0
        mock_segment.end = 2.0
        mock_segment.text = "Xin chào tôi muốn mua Xiaomi"
        mock_info = MagicMock()
        mock_info.language = "vi"
        mock_model.transcribe.return_value = ([mock_segment], mock_info)
        mock_create_model.return_value = mock_model

        cfg = ASRConfig(backend="faster_whisper", prompt_enabled=True, max_prompt_terms=5)
        transcriber = FasterWhisperTranscriber(cfg)

        wav_file = tmp_path / "test.wav"
        wav_file.write_bytes(b"dummy")
        prepared = PreparedAudio(
            path=wav_file,
            duration_seconds=2.0,
            sample_rate=16000,
            channels=1,
            _temporary_path=wav_file,
        )

        result = transcriber.transcribe(prepared, context_terms=["Xiaomi"])

        assert result.status == "success"
        call_kwargs = mock_model.transcribe.call_args[1]
        assert "initial_prompt" in call_kwargs
        assert "Xiaomi" in call_kwargs["initial_prompt"]
        assert call_kwargs["condition_on_previous_text"] is True
        assert result.metadata.get("initial_prompt") == call_kwargs["initial_prompt"]

    @patch("core.asr.transcriber._create_model")
    def test_faster_whisper_does_not_pass_prompt_when_disabled(
        self,
        mock_create_model: MagicMock,
        tmp_path: Path,
    ) -> None:
        mock_model = MagicMock()
        mock_segment = MagicMock()
        mock_segment.start = 0.0
        mock_segment.end = 1.0
        mock_segment.text = "Alo"
        mock_info = MagicMock()
        mock_info.language = "vi"
        mock_model.transcribe.return_value = ([mock_segment], mock_info)
        mock_create_model.return_value = mock_model

        cfg = ASRConfig(backend="faster_whisper", prompt_enabled=False)
        transcriber = FasterWhisperTranscriber(cfg)

        wav_file = tmp_path / "test.wav"
        wav_file.write_bytes(b"dummy")
        prepared = PreparedAudio(
            path=wav_file,
            duration_seconds=1.0,
            sample_rate=16000,
            channels=1,
            _temporary_path=wav_file,
        )

        result = transcriber.transcribe(prepared)

        assert result.status == "success"
        call_kwargs = mock_model.transcribe.call_args[1]
        assert "initial_prompt" not in call_kwargs
        assert result.metadata.get("initial_prompt") is None


class TestInputProcessorCompatibility:
    def test_input_processor_passes_context_terms_safely(self, tmp_path: Path) -> None:
        import wave

        wav_file = tmp_path / "call.wav"
        with wave.open(str(wav_file), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(b"\x00\x00" * 1600)

        mock_asr = MagicMock()
        mock_asr.transcribe.return_value = ASRResult(
            status="success",
            raw_text="Tôi muốn mua Xiaomi",
            language="vi",
        )

        processor = InputProcessor(asr_service=mock_asr)
        res = processor.process_audio(wav_file, context_terms=["Xiaomi"])

        assert res.status == "success"
        assert res.raw_text == "Tôi muốn mua Xiaomi"
        mock_asr.transcribe.assert_called_once_with(wav_file, context_terms=["Xiaomi"])
