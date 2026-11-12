from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Mapping


ASRStatus = Literal["success", "error"]


@dataclass(frozen=True)
class TranscriptSegment:
    start: float
    end: float
    text: str
    avg_logprob: float | None = None
    no_speech_prob: float | None = None

    def to_dict(self) -> dict[str, object]:
        data: dict[str, object] = {"start": self.start, "end": self.end, "text": self.text}
        if self.avg_logprob is not None:
            data["avg_logprob"] = self.avg_logprob
        if self.no_speech_prob is not None:
            data["no_speech_prob"] = self.no_speech_prob
        return data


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
