from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Mapping

from core.asr.schemas import ASRResult
from core.normalization.schemas import NormalizationEvent


InputType = Literal["audio", "text"]
InputStatus = Literal["success", "needs_review", "error"]


@dataclass(frozen=True)
class InputErrorInfo:
    source: Literal["asr", "normalization"]
    code: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"source": self.source, "code": self.code, "message": self.message}


@dataclass(frozen=True)
class InputProcessingResult:
    input_type: InputType
    raw_text: str | None
    normalized_text: str | None
    status: InputStatus
    language: str | None = None
    metadata: Mapping[str, object] = field(default_factory=dict)
    normalization_events: tuple[NormalizationEvent, ...] = ()
    warnings: tuple[str, ...] = ()
    error: InputErrorInfo | None = None
    transcription: ASRResult | None = None

    def to_dict(self) -> dict[str, object]:
        metadata = dict(self.metadata)
        metadata.setdefault(
            "asr",
            dict(self.transcription.metadata) if self.transcription else None,
        )
        return {
            "input_type": self.input_type,
            "raw_text": self.raw_text,
            "normalized_text": self.normalized_text,
            "status": self.status,
            "language": self.language,
            "metadata": metadata,
            "normalization_events": [
                event.to_dict() for event in self.normalization_events
            ],
            "warnings": list(self.warnings),
            "error": self.error.to_dict() if self.error else None,
            "transcription": self.transcription.to_dict() if self.transcription else None,
        }
