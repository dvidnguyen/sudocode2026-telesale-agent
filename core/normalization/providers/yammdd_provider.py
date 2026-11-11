from __future__ import annotations

import logging
import threading
import time
from typing import Any

from core.normalization.config import NormalizationConfig
from core.normalization.model import ModelNormalizationResult

_LOGGER = logging.getLogger(__name__)


class YammddNormalizer:
    """Thread-safe lazy-loading adapter for yammdd/vietnamese-error-correction (Seq2Seq)."""

    def __init__(
        self,
        config: NormalizationConfig | None = None,
        *,
        model_name: str | None = None,
        device: str | None = None,
        cache_dir: str | None = None,
        max_input_length: int | None = None,
        max_new_tokens: int | None = None,
        num_beams: int | None = None,
        temperature: float | None = None,
    ) -> None:
        self.config = config or NormalizationConfig.from_env()
        self.model_name = model_name or self.config.model_id
        self.device = device or self.config.device
        self.cache_dir = cache_dir if cache_dir is not None else self.config.cache_dir
        self.max_input_length = (
            max_input_length if max_input_length is not None else self.config.max_input_length
        )
        self.max_new_tokens = (
            max_new_tokens if max_new_tokens is not None else self.config.max_new_tokens
        )
        self.num_beams = num_beams if num_beams is not None else self.config.num_beams
        self.temperature = (
            temperature if temperature is not None else self.config.temperature
        )

        self._model: Any = None
        self._tokenizer: Any = None
        self._resolved_device: str | None = None
        self._lock = threading.Lock()
        self._client_initialization_latency_ms = 0.0
        self.load_error: str | None = None

    @property
    def is_available(self) -> bool:
        return self._model is not None and self._tokenizer is not None

    @property
    def client_initialization_latency_ms(self) -> float:
        return self._client_initialization_latency_ms

    def unload(self) -> None:
        """Release loaded model and tokenizer weights to reclaim memory."""
        with self._lock:
            self._model = None
            self._tokenizer = None
            self._resolved_device = None
            import gc

            gc.collect()
            try:
                import torch

                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except Exception:
                pass

    def _resolve_device(self) -> str:
        try:
            import torch
        except ImportError as exc:
            raise RuntimeError("PyTorch is required for local model inference.") from exc

        requested = str(self.device).lower().strip()
        if requested == "auto":
            return "cuda" if torch.cuda.is_available() else "cpu"
        if requested == "cpu":
            return "cpu"
        if requested == "cuda":
            if not torch.cuda.is_available():
                raise RuntimeError("CUDA is requested for normalization but not available.")
            return "cuda"
        raise ValueError(f"Unsupported device: {self.device}")

    def _load(self) -> None:
        if self._model is not None and self._tokenizer is not None:
            return

        with self._lock:
            if self._model is not None and self._tokenizer is not None:
                return

            started = time.perf_counter()
            self.load_error = None
            try:
                from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
            except ImportError as exc:
                self.load_error = f"ImportError: {exc}"
                self._client_initialization_latency_ms = (
                    time.perf_counter() - started
                ) * 1000.0
                return

            try:
                resolved_device = self._resolve_device()
                self._resolved_device = resolved_device
                cache = str(self.cache_dir) if self.cache_dir else None

                tokenizer = AutoTokenizer.from_pretrained(
                    self.model_name,
                    cache_dir=cache,
                )
                model = AutoModelForSeq2SeqLM.from_pretrained(
                    self.model_name,
                    cache_dir=cache,
                )
                if resolved_device == "cuda":
                    model.to("cuda")
                model.eval()

                self._tokenizer = tokenizer
                self._model = model
                self._client_initialization_latency_ms = (
                    time.perf_counter() - started
                ) * 1000.0
            except Exception as exc:
                self.load_error = f"{type(exc).__name__}: {exc}"
                self._tokenizer = None
                self._model = None
                self._client_initialization_latency_ms = (
                    time.perf_counter() - started
                ) * 1000.0
                _LOGGER.error("Failed to load YammddNormalizer: %s", exc)

    def normalize(self, text: str) -> ModelNormalizationResult:
        if not isinstance(text, str):
            return ModelNormalizationResult(
                text=str(text) if text is not None else "",
                success=False,
                model_used=False,
                warning="invalid_input",
            )
        if not text.strip():
            return ModelNormalizationResult(
                text=text,
                success=False,
                model_used=False,
                warning="empty_input",
            )

        self._load()
        if self._model is None or self._tokenizer is None:
            warning = self.load_error or "model_unavailable"
            return ModelNormalizationResult(
                text=text,
                success=False,
                model_used=False,
                warning=warning,
                initialization_latency_ms=self._client_initialization_latency_ms,
                device=self._resolved_device or "cpu",
            )

        started = time.perf_counter()
        try:
            import torch

            resolved_device = self._resolved_device or "cpu"
            encoded = self._tokenizer(
                text,
                return_tensors="pt",
                truncation=True,
                max_length=self.max_input_length,
            )
            if resolved_device == "cuda":
                encoded = {key: value.to("cuda") for key, value in encoded.items()}

            gen_kwargs: dict[str, Any] = {
                "max_new_tokens": self.max_new_tokens,
                "num_beams": self.num_beams,
                "forced_bos_token_id": None,
            }
            if self.temperature > 0.0:
                gen_kwargs["do_sample"] = True
                gen_kwargs["temperature"] = self.temperature
            else:
                gen_kwargs["do_sample"] = False

            with torch.inference_mode():
                generated = self._model.generate(
                    **encoded,
                    **gen_kwargs,
                )

            candidate = self._tokenizer.decode(
                generated[0], skip_special_tokens=True
            ).strip()
            inference_latency_ms = (time.perf_counter() - started) * 1000.0

            if not candidate:
                return ModelNormalizationResult(
                    text=text,
                    success=False,
                    model_used=True,
                    warning="empty_model_output",
                    latency_ms=inference_latency_ms,
                    initialization_latency_ms=self._client_initialization_latency_ms,
                    device=resolved_device,
                )

            normalized = " ".join(candidate.split())
            if normalized.startswith("<") and normalized.endswith(">"):
                return ModelNormalizationResult(
                    text=text,
                    success=False,
                    model_used=True,
                    warning="unexpected_special_tokens",
                    latency_ms=inference_latency_ms,
                    initialization_latency_ms=self._client_initialization_latency_ms,
                    device=resolved_device,
                )

            return ModelNormalizationResult(
                text=normalized,
                success=True,
                model_used=True,
                latency_ms=inference_latency_ms,
                initialization_latency_ms=self._client_initialization_latency_ms,
                device=resolved_device,
            )
        except Exception as exc:
            inference_latency_ms = (time.perf_counter() - started) * 1000.0
            _LOGGER.exception("YammddNormalizer inference error: %s", exc)
            return ModelNormalizationResult(
                text=text,
                success=False,
                model_used=True,
                warning=f"{type(exc).__name__}: {exc}",
                latency_ms=inference_latency_ms,
                initialization_latency_ms=self._client_initialization_latency_ms,
                device=self._resolved_device or "cpu",
            )
