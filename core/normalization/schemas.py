from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Mapping


NormalizationStatus = Literal["success", "needs_review", "error"]


@dataclass(frozen=True)
class NormalizationEvent:
    type: str
    original: str
    normalized: str

    def to_dict(self) -> dict[str, str]:
        return {
            "type": self.type,
            "original": self.original,
            "normalized": self.normalized,
        }


@dataclass(frozen=True)
class NormalizationResult:
    raw_text: str | None
    normalized_text: str | None
    status: NormalizationStatus
    normalization_events: tuple[NormalizationEvent, ...] = ()
    warnings: tuple[str, ...] = ()
    metadata: Mapping[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "raw_text": self.raw_text,
            "normalized_text": self.normalized_text,
            "status": self.status,
            "normalization_events": [
                event.to_dict() for event in self.normalization_events
            ],
            "changes": [
                {"original": event.original, "normalized": event.normalized}
                for event in self.normalization_events
            ],
            "needs_review": self.status == "needs_review",
            "model_inference_success": bool(
                self.metadata.get("model_inference_success", False)
            ),
            "fallback_used": bool(self.metadata.get("fallback_used", False)),
            "warnings": list(self.warnings),
            "metadata": dict(self.metadata),
        }
