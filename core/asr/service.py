from __future__ import annotations

from typing import Sequence

from core.asr.config import ASRConfig
from core.asr.exceptions import AudioProcessingError
from core.asr.preprocessor import AudioInput, AudioPreprocessor
from core.asr.schemas import ASRErrorInfo, ASRResult
from core.asr.transcriber import BaseTranscriber, get_transcriber


class ASRService:
    def __init__(
        self,
        transcriber: BaseTranscriber | None = None,
        preprocessor: AudioPreprocessor | None = None,
        config: ASRConfig | None = None,
    ) -> None:
        selected_config = config or ASRConfig.from_env()
        self.preprocessor = preprocessor or AudioPreprocessor(selected_config)
        self.transcriber = transcriber or get_transcriber(selected_config)

    def transcribe(
        self,
        audio: AudioInput,
        context_terms: Sequence[str] | None = None,
    ) -> ASRResult:
        try:
            with self.preprocessor.preprocess(audio) as prepared:
                if context_terms is not None:
                    try:
                        return self.transcriber.transcribe(prepared, context_terms=context_terms)
                    except TypeError:
                        pass
                return self.transcriber.transcribe(prepared)
        except AudioProcessingError as exc:
            return ASRResult(
                status="error",
                raw_text=None,
                language=None,
                error=ASRErrorInfo(exc.code, str(exc)),
            )
        except Exception:
            return ASRResult(
                status="error",
                raw_text=None,
                language=None,
                error=ASRErrorInfo(
                    "transcription_failed",
                    "Audio transcription failed.",
                ),
            )
