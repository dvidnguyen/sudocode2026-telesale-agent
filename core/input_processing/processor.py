from __future__ import annotations

from typing import Sequence

from core.asr.preprocessor import AudioInput
from core.asr.service import ASRService
from core.input_processing.schemas import InputErrorInfo, InputProcessingResult
from core.normalization.normalizer import TextNormalizerProtocol
from core.normalization.normalizer import TextNormalizer


class InputProcessor:
    """Compose ASR and normalization without reaching into Agent business services."""

    def __init__(
        self,
        normalizer: TextNormalizerProtocol | None = None,
        asr_service: ASRService | None = None,
    ) -> None:
        self.normalizer = normalizer or TextNormalizer()
        self.asr_service = asr_service or ASRService()

    def process_text(self, text_input: str) -> InputProcessingResult:
        normalized = self.normalizer.normalize(text_input)
        error = (
            InputErrorInfo(
                "normalization",
                normalized.warnings[0],
                "Text normalization failed.",
            )
            if normalized.status == "error" and normalized.warnings
            else None
        )
        return InputProcessingResult(
            input_type="text",
            raw_text=normalized.raw_text,
            normalized_text=normalized.normalized_text,
            status=normalized.status,
            metadata={"asr": None, **dict(normalized.metadata)},
            normalization_events=normalized.normalization_events,
            warnings=normalized.warnings,
            error=error,
        )

    def process_audio(
        self,
        audio_input: AudioInput,
        context_terms: Sequence[str] | None = None,
    ) -> InputProcessingResult:
        if context_terms is not None:
            try:
                transcription = self.asr_service.transcribe(audio_input, context_terms=context_terms)
            except TypeError:
                transcription = self.asr_service.transcribe(audio_input)
        else:
            try:
                transcription = self.asr_service.transcribe(audio_input)
            except TypeError:
                transcription = self.asr_service.transcribe(audio_input, context_terms=None)
        if transcription.status == "error" or transcription.raw_text is None:
            return InputProcessingResult(
                input_type="audio",
                raw_text=None,
                normalized_text=None,
                status="error",
                language=transcription.language,
                metadata={"asr": dict(transcription.metadata)},
                warnings=(),
                error=InputErrorInfo(
                    "asr",
                    transcription.error.code if transcription.error else "transcription_failed",
                    transcription.error.message
                    if transcription.error
                    else "Audio transcription failed.",
                ),
                transcription=transcription,
            )

        normalized = self.normalizer.normalize(transcription.raw_text)
        error = (
            InputErrorInfo(
                "normalization",
                normalized.warnings[0],
                "Text normalization failed.",
            )
            if normalized.status == "error" and normalized.warnings
            else None
        )
        return InputProcessingResult(
            input_type="audio",
            raw_text=transcription.raw_text,
            normalized_text=normalized.normalized_text,
            status="error" if error else normalized.status,
            language=transcription.language,
            metadata={"asr": dict(transcription.metadata), **dict(normalized.metadata)},
            normalization_events=normalized.normalization_events,
            warnings=normalized.warnings,
            error=error,
            transcription=transcription,
        )
