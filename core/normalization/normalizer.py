from __future__ import annotations

import asyncio
import logging
import re
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from core.normalization.config import NormalizationConfig
from core.normalization.domain import DomainCorrector
from core.normalization.model import (
    BaseTextNormalizationModel,
    get_normalization_model,
)
from core.normalization.schemas import NormalizationEvent, NormalizationResult
from core.speech.itn import itn as speech_itn
from core.normalization.validators import (
    validate_critical_literals,
    validate_preservation_of_raw_literals,
)

_LOGGER = logging.getLogger(__name__)
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

_UNACCENTED_INDICATOR_RE = re.compile(
    r"\b(?:co|khong|muon|duoc|chua|thay|nhan|dat|hang|gui|hoi|gia|tien|shop|minh|ban|nha)\b",
    re.IGNORECASE,
)
_TEENCODE_INDICATOR_RE = re.compile(
    r"\b(?:sp|k|ko|khum|dc|đc|mk|z|ak|vs|ib|rep|sdt|r|dag|dum|e|c|m)\b",
    re.IGNORECASE,
)

_PROTECTED_LITERAL_RE = re.compile(
    r"\b(?:"
    r"0\d{9,10}|"                                      # Phone number
    r"\d{1,3}(?:\.\d{3})+(?:\s*(?:đồng|đ|vnd|vnđ))?|"  # Formatted currency
    r"SKU-[\w-]+|OD\d+|"                              # SKU / Order ID
    r"\d+(?:[.,]\d+)?m²|"                             # Area (core.speech ITN writes 35m²)
    r"size\s+[SMLX\d]+|"                              # Size
    r"\d{1,2}/\d{1,2}(?:/\d{4})?|"                    # Date
    r"\d{1,2}:\d{2}"                                  # Time
    r")\b",
    re.IGNORECASE,
)


_VN_DIACRITICS = frozenset("àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ")


def accented_ratio(text: str) -> float:
    """Share of words with a Vietnamese diacritic. Normal text (and ASR output) is >= 0.25; unaccented
    chat ("sp nay co ship cod k a") is ~0."""
    words = re.findall(r"[^\W\d_]+", text.lower())
    if not words:
        return 1.0
    return sum(any(c in _VN_DIACRITICS for c in w) for w in words) / len(words)


class TextNormalizerProtocol(Protocol):
    def normalize(
        self, text: str, reference_datetime: datetime | None = None
    ) -> NormalizationResult: ...


@dataclass
class TextNormalizer:
    """Hybrid Text Normalizer for Voice and Text Telesale Inputs."""

    config: NormalizationConfig = field(default_factory=NormalizationConfig.from_env)
    model: BaseTextNormalizationModel | None = None
    domain_corrector: DomainCorrector | None = None

    def __post_init__(self) -> None:
        # Note: External Seq2Seq models are decommissioned in production.
        # self.model remains None unless a custom/mock model is explicitly injected.
        if self.domain_corrector is None:
            self.domain_corrector = DomainCorrector()

    async def normalize_async(
        self, text: str, reference_datetime: datetime | None = None
    ) -> NormalizationResult:
        return await asyncio.to_thread(self.normalize, text, reference_datetime)

    def normalize(
        self, text: str, reference_datetime: datetime | None = None
    ) -> NormalizationResult:
        """reference_datetime is kept for callers; no stage uses it since StructuredITN left stage 2."""
        started = time.perf_counter()
        events: list[NormalizationEvent] = []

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

        # -------------------------------------------------------------
        # Stage 1: Basic Text Cleanup (Unicode NFC, strip, control chars)
        # -------------------------------------------------------------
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

        if current != text:
            events.append(NormalizationEvent("basic_cleanup", text, current))

        # -------------------------------------------------------------
        # Stage 2: Structured ITN (Money, Phone, Date, Quantity)
        # -------------------------------------------------------------
        itn_latency_ms = 0.0
        if self.config.enable_itn:
            t_itn_start = time.perf_counter()
            # Money, phone, order id, date, time, area, COD and product names: core.speech ITN,
            # the same rules and lexicon as TN before TTS (checked on the 43-session ASR set).
            # StructuredITN (relative dates, counts) is not chained after it: on the ASR set it turned
            # "bảo hành chính hãng" into "bảo hành 09:00 hãng" and "giá hôm nay" into a date.
            spoken = speech_itn(current)
            itn_latency_ms = (time.perf_counter() - t_itn_start) * 1000.0
            if spoken != current:
                events.append(NormalizationEvent("speech_itn", current, spoken))
                current = spoken

        # -------------------------------------------------------------
        # Stage 3: Domain-aware Correction (Lexicon, Brands, Size, Color)
        # -------------------------------------------------------------
        dom_latency_ms = 0.0
        if self.config.enable_domain_correction and self.domain_corrector:
            t_dom_start = time.perf_counter()
            domain_res = self.domain_corrector.correct(current)
            dom_latency_ms = (time.perf_counter() - t_dom_start) * 1000.0
            if domain_res.text != current:
                events.append(NormalizationEvent("domain_correction", current, domain_res.text))
                current = domain_res.text

        pre_model_text = current
        model_used = False
        model_latency_ms = 0.0
        client_init_latency_ms = 0.0
        device = "cpu"
        fallback_used = False

        # -------------------------------------------------------------
        # Stage 4: Optional Model-based Correction (if custom model injected)
        # -------------------------------------------------------------
        model = self.model
        if model is not None and self._should_run_model(current):
            # If model is available and input requires teencode/unaccented correction
            masked_text, placeholders = self._mask_critical_spans(current)
            model_used = True
            t_model_start = time.perf_counter()
            try:
                m_res = model.normalize(masked_text)
                model_latency_ms = getattr(m_res, "latency_ms", (time.perf_counter() - t_model_start) * 1000.0)
                client_init_latency_ms = getattr(m_res, "initialization_latency_ms", 0.0)
                device = getattr(m_res, "device", "cpu")

                if not m_res.success:
                    return self._failure(
                        text,
                        m_res.warning or "model_inference_failed",
                        model_inference_success=False,
                        provider_latency_ms=model_latency_ms,
                        client_initialization_latency_ms=client_init_latency_ms,
                        normalization_latency_ms=(time.perf_counter() - started) * 1000.0,
                        device=device,
                    )

                # Restore placeholders
                restored_text = self._unmask_critical_spans(m_res.text, placeholders)

                # Integrity check on candidate against pre-model text and raw text
                if not validate_critical_literals(pre_model_text, restored_text) or not validate_preservation_of_raw_literals(text, restored_text):
                    return NormalizationResult(
                        raw_text=text,
                        normalized_text=text,
                        status="needs_review",
                        warnings=("normalization_critical_information_changed",),
                        metadata=self._metadata(
                            model_inference_success=True,
                            needs_review=True,
                            normalization_latency_ms=(time.perf_counter() - started) * 1000.0,
                            provider_latency_ms=model_latency_ms,
                            client_initialization_latency_ms=client_init_latency_ms,
                            device=device,
                        ),
                    )

                current = restored_text
                if current != pre_model_text:
                    events.append(NormalizationEvent("model_correction", pre_model_text, current))

            except Exception as exc:
                _LOGGER.warning("Model inference error (%s): %s", type(exc).__name__, exc)
                return self._failure(
                    text,
                    f"normalization_unexpected_error: {type(exc).__name__}",
                    model_inference_success=False,
                    normalization_latency_ms=(time.perf_counter() - started) * 1000.0,
                )

        # -------------------------------------------------------------
        # Stage 5: Final Critical Literal Validation
        # -------------------------------------------------------------
        # Validate that model did not corrupt any critical literals from pre_model_text
        is_valid = validate_critical_literals(pre_model_text, current) and validate_preservation_of_raw_literals(text, current)
        status = "success" if is_valid else "needs_review"
        warnings = () if is_valid else ("normalization_critical_information_changed",)

        if not is_valid:
            current = text

        total_latency_ms = (time.perf_counter() - started) * 1000.0

        metadata = self._metadata(
            model_inference_success=True if model_used else False,
            needs_review=not is_valid,
            normalization_latency_ms=total_latency_ms,
            provider_latency_ms=model_latency_ms,
            client_initialization_latency_ms=client_init_latency_ms,
            device=device,
            fallback_used=fallback_used,
        )
        metadata["domain_latency_ms"] = dom_latency_ms
        metadata["itn_latency_ms"] = itn_latency_ms

        return NormalizationResult(
            raw_text=text,
            normalized_text=current,
            status=status,
            normalization_events=tuple(events),
            warnings=warnings,
            metadata=metadata,
        )

    def _should_run_model(self, text: str) -> bool:
        """Run the seq2seq model only on text that really lacks diacritics. A trigger word alone is not
        enough: "nha", "shop", "e" are in almost every spoken turn (197/485 ASR-set turns triggered).
        With this rule: 0/485 ground-truth turns, 0/966 ASR sentences, all teencode samples."""
        ratio = accented_ratio(text)
        has_indicator = bool(_TEENCODE_INDICATOR_RE.search(text) or _UNACCENTED_INDICATOR_RE.search(text))
        return ratio < 0.2 or (has_indicator and ratio < 0.45)

    def _mask_critical_spans(self, text: str) -> tuple[str, dict[str, str]]:
        placeholders: dict[str, str] = {}
        idx = 0

        def _sub(m: re.Match) -> str:
            nonlocal idx
            token = f"__PROTECTED_SPAN_{idx}__"
            placeholders[token] = m.group(0)
            idx += 1
            return token

        masked = _PROTECTED_LITERAL_RE.sub(_sub, text)
        return masked, placeholders

    def _unmask_critical_spans(self, text: str, placeholders: dict[str, str]) -> str:
        restored = text
        for token, orig in placeholders.items():
            # Support both exact token and variations where Seq2Seq stripped underscores or added spaces
            m = re.search(r"(\d+)", token)
            if m:
                idx = m.group(1)
                pat = rf"(?:__|\[|<)?\s*PROTECTED\s*(?:_|SPAN)?\s*{idx}\s*(?:__|\]|>)?|{re.escape(token)}"
                restored = re.sub(pat, f" {orig} ", restored, flags=re.IGNORECASE)
            else:
                restored = restored.replace(token, f" {orig} ")
        restored = re.sub(r"\s+", " ", restored).strip()
        return restored

    def _failure(
        self,
        raw_text: str | None,
        warning: str,
        *,
        model_inference_success: bool,
        normalization_latency_ms: float = 0.0,
        provider_latency_ms: float = 0.0,
        client_initialization_latency_ms: float = 0.0,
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
        fallback_used: bool = False,
    ) -> dict[str, object]:
        return {
            "pipeline_version": "5_hybrid",
            "provider": self.config.provider,
            "model": self.config.model_id,
            "device": device,
            "model_inference_success": model_inference_success,
            "provider_latency_ms": provider_latency_ms,
            "client_initialization_latency_ms": client_initialization_latency_ms,
            "normalization_latency_ms": normalization_latency_ms,
            "needs_review": needs_review,
            "fallback_used": fallback_used,
        }
