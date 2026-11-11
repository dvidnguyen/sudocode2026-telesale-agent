from __future__ import annotations

import asyncio
import logging
import re
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Protocol

from core.normalization.config import NormalizationConfig
from core.normalization.model import (
    BaseTextNormalizationModel,
    get_normalization_model,
)
from core.normalization.schemas import NormalizationEvent, NormalizationResult
from core.normalization.validators import validate_critical_literals


class TextNormalizerProtocol(Protocol):
    def normalize(self, text: str) -> NormalizationResult: ...


_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_LOGGER = logging.getLogger(__name__)


@dataclass
class TextNormalizer:
    config: NormalizationConfig = field(default_factory=NormalizationConfig.from_env)
    model: BaseTextNormalizationModel | None = None

    def __post_init__(self) -> None:
        if self.model is None:
            self.model = get_normalization_model(self.config)

    async def normalize_async(self, text: str) -> NormalizationResult:
        return await asyncio.to_thread(self.normalize, text)

    def normalize(self, text: str) -> NormalizationResult:
        started = time.perf_counter()
        if not isinstance(text, str):
            return self._failure(
                None,
                "input_must_be_text",
                model_inference_success=False,
                normalization_latency_ms=(time.perf_counter() - started) * 1000.0,
            )
        if len(text) > self.config.max_text_length:
            return self._failure(
                text,
                "text_exceeds_maximum_length",
                model_inference_success=False,
                normalization_latency_ms=(time.perf_counter() - started) * 1000.0,
            )

        current = unicodedata.normalize("NFC", text)
        current = _CONTROL_RE.sub(" ", current)
        current = re.sub(r"\s+", " ", current).strip()
        if not current:
            return self._failure(
                text,
                "empty_input",
                model_inference_success=False,
                normalization_latency_ms=(time.perf_counter() - started) * 1000.0,
            )

        model = self.model
        if model is None:
            return self._failure(
                text,
                "normalization_model_unavailable",
                model_inference_success=False,
                normalization_latency_ms=(time.perf_counter() - started) * 1000.0,
            )

        try:
            model_result = model.normalize(current)
        except Exception as exc:
            _LOGGER.error(
                "Unexpected normalization model failure (%s): %s",
                type(exc).__name__,
                exc,
            )
            return self._failure(
                text,
                f"normalization_unexpected_error: {type(exc).__name__}",
                model_inference_success=False,
                normalization_latency_ms=(time.perf_counter() - started) * 1000.0,
            )

        provider_latency_ms = getattr(model_result, "latency_ms", 0.0)
        client_init_latency_ms = getattr(model_result, "initialization_latency_ms", 0.0)
        device = getattr(model_result, "device", "cpu")

        if not model_result.success:
            warning = model_result.warning or "model_inference_failed"
            return self._failure(
                text,
                warning,
                model_inference_success=False,
                provider_latency_ms=provider_latency_ms,
                client_initialization_latency_ms=client_init_latency_ms,
                normalization_latency_ms=(time.perf_counter() - started) * 1000.0,
                device=device,
            )

        # Integrity check: Ensure model did not mutate or delete critical literals
        if not validate_critical_literals(text, model_result.text):
            return NormalizationResult(
                raw_text=text,
                normalized_text=text,
                status="needs_review",
                warnings=("normalization_critical_information_changed",),
                metadata=self._metadata(
                    model_inference_success=True,
                    needs_review=True,
                    normalization_latency_ms=(time.perf_counter() - started) * 1000.0,
                    provider_latency_ms=provider_latency_ms,
                    client_initialization_latency_ms=client_init_latency_ms,
                    device=device,
                ),
            )

        events = ()
        if model_result.text != current:
            events = (
                NormalizationEvent(
                    "text_normalization",
                    current,
                    model_result.text,
                ),
            )

        return NormalizationResult(
            raw_text=text,
            normalized_text=model_result.text,
            status="success",
            normalization_events=events,
            warnings=(),
            metadata=self._metadata(
                model_inference_success=True,
                needs_review=False,
                normalization_latency_ms=(time.perf_counter() - started) * 1000.0,
                provider_latency_ms=provider_latency_ms,
                client_initialization_latency_ms=client_init_latency_ms,
                device=device,
            ),
        )

    def _failure(
        self,
        raw_text: str | None,
        warning: str,
        *,
        model_inference_success: bool,
        provider_latency_ms: float = 0.0,
        client_initialization_latency_ms: float = 0.0,
        normalization_latency_ms: float = 0.0,
        device: str = "cpu",
    ) -> NormalizationResult:
        return NormalizationResult(
            raw_text=raw_text,
            normalized_text=raw_text,
            status="needs_review",
            warnings=(warning,),
            metadata=self._metadata(
                model_inference_success=model_inference_success,
                needs_review=True,
                provider_latency_ms=provider_latency_ms,
                client_initialization_latency_ms=client_initialization_latency_ms,
                normalization_latency_ms=normalization_latency_ms,
                device=device,
            ),
        )

    def _metadata(
        self,
        *,
        model_inference_success: bool,
        needs_review: bool,
        normalization_latency_ms: float,
        provider_latency_ms: float = 0.0,
        client_initialization_latency_ms: float = 0.0,
        device: str = "cpu",
    ) -> dict[str, object]:
        return {
            "pipeline_version": "4",
            "provider": self.config.provider,
            "model": self.config.model_id,
            "device": device,
            "model_inference_success": model_inference_success,
            "provider_latency_ms": provider_latency_ms,
            "client_initialization_latency_ms": client_initialization_latency_ms,
            "normalization_latency_ms": normalization_latency_ms,
            "needs_review": needs_review,
            "fallback_used": False,
        }
