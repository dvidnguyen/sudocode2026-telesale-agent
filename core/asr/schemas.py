from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Mapping


ASRStatus = Literal["success", "error"]


@dataclass(frozen=True)
class TranscriptSegment:
    start: float
    end: float
    text: str

    def to_dict(self) -> dict[str, float | str]:
        return {"start": self.start, "end": self.end, "text": self.text}


@dataclass(frozen=True)
class ASRErrorInfo:
    code: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message}


@dataclass(frozen=True)
class ASRResult:
    status: ASRStatus
    raw_text: str | None
    language: str | None
    segments: tuple[TranscriptSegment, ...] = ()
    metadata: Mapping[str, object] = field(default_factory=dict)
    error: ASRErrorInfo | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "raw_text": self.raw_text,
            "language": self.language,
            "segments": [segment.to_dict() for segment in self.segments],
            "metadata": dict(self.metadata),
            "error": self.error.to_dict() if self.error else None,
        }
