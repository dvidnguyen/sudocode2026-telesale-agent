from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from threading import Lock
from time import perf_counter
from typing import Any, Sequence

_LOGGER = logging.getLogger(__name__)

from core.asr.config import ASRConfig
from core.asr.exceptions import ASRModelError
from core.asr.preprocessor import PreparedAudio
from core.asr.prompt_builder import DomainPromptBuilder, PromptBuilderConfig
from core.asr.schemas import ASRErrorInfo, ASRResult, TranscriptSegment


class BaseTranscriber(ABC):
    @abstractmethod
    def transcribe(
        self,
        audio: PreparedAudio,
        context_terms: Sequence[str] | None = None,
    ) -> ASRResult:
        """Recognize prepared audio and return an unnormalized transcript."""

    def unload(self) -> None:
        """Release loaded model and reclaim GPU memory."""
        pass


class WhisperTurboTranscriber(BaseTranscriber):
    """Adapter for OpenAI Whisper-Large-v3-Turbo via Hugging Face pipeline."""

    def __init__(self, config: ASRConfig | None = None) -> None:
        self.config = config or ASRConfig.from_env()
        self._pipe: Any | None = None
        self._pipe_lock = Lock()
        self._prompt_builder = self._init_prompt_builder()

    def _init_prompt_builder(self) -> DomainPromptBuilder:
        return DomainPromptBuilder(
            PromptBuilderConfig(
                enabled=self.config.prompt_enabled,
                strategy=self.config.prompt_strategy,
                custom_prompt=self.config.custom_prompt,
                max_terms=self.config.max_prompt_terms,
                max_tokens=self.config.max_prompt_tokens,
                include_brands=self.config.include_brands,
                include_products=self.config.include_products,
                include_technical_terms=self.config.include_technical_terms,
            )
        )

    def transcribe(
        self,
        audio: PreparedAudio,
        context_terms: Sequence[str] | None = None,
    ) -> ASRResult:
        try:
            pipe = self._get_pipeline()
        except ASRModelError as exc:
            return _error_result(exc.code, str(exc))

        started = perf_counter()
        initial_prompt = None
        if self.config.prompt_enabled and self._prompt_builder:
            initial_prompt = self._prompt_builder.build_prompt(context_terms=context_terms)

        try:
            chunking: dict[str, Any] = {}
            if self.config.chunk_length_s > 0:
                chunking["chunk_length_s"] = self.config.chunk_length_s
                if hasattr(self.config, "stride_length_s") and self.config.stride_length_s > 0:
                    chunking["stride_length_s"] = (
                        (self.config.stride_length_s, self.config.stride_length_s)
                        if isinstance(self.config.stride_length_s, (int, float))
                        else self.config.stride_length_s
                    )

            audio_input: Any = {"raw": _read_pcm16(audio.path), "sampling_rate": audio.sample_rate}
            gen_kwargs: dict[str, Any] = {
                "language": self.config.language,
                "task": "transcribe",
                # A hallucinated phrase in one chunk should not bias the next.
                "condition_on_prev_tokens": False,
                **({"max_new_tokens": self.config.max_new_tokens} if self.config.max_new_tokens > 0 else {}),
            }
            if initial_prompt:
                tokenizer = getattr(pipe, "tokenizer", None)
                if tokenizer and hasattr(tokenizer, "get_prompt_ids"):
                    try:
                        prompt_ids = tokenizer.get_prompt_ids(initial_prompt, return_tensors="pt")
                        model = getattr(pipe, "model", None)
                        if model and hasattr(model, "device"):
                            prompt_ids = prompt_ids.to(model.device)
                        gen_kwargs["prompt_ids"] = prompt_ids
                    except Exception as p_exc:
                        _LOGGER.warning("Could not encode prompt_ids for Whisper Turbo: %s", p_exc)

            output = pipe(
                audio_input,
                return_timestamps=True,
                generate_kwargs=gen_kwargs,
                **chunking,
            )
            raw_text = output.get("text", "")
            chunks = output.get("chunks", [])
            segments = []
            for chunk in chunks:
                ts = chunk.get("timestamp", (0.0, 0.0))
                start = float(ts[0]) if ts and ts[0] is not None else 0.0
                end = float(ts[1]) if ts and ts[1] is not None else start
                segments.append(
                    TranscriptSegment(
                        start=start,
                        end=end,
                        text=chunk.get("text", ""),
                    )
                )
            if not segments and raw_text:
                segments.append(
                    TranscriptSegment(
                        start=0.0,
                        end=audio.duration_seconds,
                        text=raw_text,
                    )
                )
        except Exception as exc:
            code = "out_of_memory" if _is_out_of_memory(exc) else "inference_failed"
            message = (
                "Whisper large-v3-turbo inference ran out of memory."
                if code == "out_of_memory"
                else f"Whisper large-v3-turbo failed to transcribe audio: {exc}"
            )
            return _error_result(code, message)

        elapsed_ms = (perf_counter() - started) * 1_000
        rtf = (elapsed_ms / 1_000) / audio.duration_seconds if audio.duration_seconds > 0 else 0.0

        return ASRResult(
            status="success",
            raw_text=raw_text,
            language=self.config.language,
            segments=tuple(segments),
            metadata={
                "backend": "whisper_turbo",
                "model": self.config.model_name,
                "device": self.config.device,
                "compute_type": self.config.compute_type,
                "duration_seconds": audio.duration_seconds,
                "inference_time_ms": elapsed_ms,
                "real_time_factor": rtf,
                "initial_prompt": initial_prompt,
            },
        )

    def _get_pipeline(self) -> Any:
        if self._pipe is not None:
            return self._pipe
        with self._pipe_lock:
            if self._pipe is not None:
                return self._pipe
            try:
                import torch
                from transformers import pipeline

                model_id = self.config.model_name
                if model_id in ("whisper_turbo", "large-v3-turbo", "turbo"):
                    model_id = "openai/whisper-large-v3-turbo"

                device, dtype = _torch_device(self.config.device, torch, compute_type=self.config.compute_type)
                _LOGGER.info(
                    "Loading Whisper large-v3-turbo (model=%s, device=%s, dtype=%s)",
                    model_id,
                    device,
                    dtype,
                )
                self._pipe = pipeline(
                    task="automatic-speech-recognition",
                    model=model_id,
                    device=device,
                    dtype=dtype,
                )
            except Exception as exc:
                raise ASRModelError(
                    "model_load_failed",
                    f"Whisper large-v3-turbo could not load model: {exc}",
                ) from exc
        return self._pipe

    def unload(self) -> None:
        with self._pipe_lock:
            if self._pipe is not None:
                del self._pipe
                self._pipe = None
                try:
                    import gc
                    import torch

                    gc.collect()
                    if torch.cuda.is_available():
                        torch.cuda.empty_cache()
                except Exception:
                    pass


class PhoWhisperTranscriber(BaseTranscriber):
    """Adapter for VinAI PhoWhisper speech recognition model via Hugging Face pipeline."""

    def __init__(self, config: ASRConfig | None = None) -> None:
        self.config = config or ASRConfig.from_env()
        self._pipe: Any | None = None
        self._pipe_lock = Lock()
        self._prompt_builder = self._init_prompt_builder()

    def _init_prompt_builder(self) -> DomainPromptBuilder:
        return DomainPromptBuilder(
            PromptBuilderConfig(
                enabled=self.config.prompt_enabled,
                strategy=self.config.prompt_strategy,
                custom_prompt=self.config.custom_prompt,
                max_terms=self.config.max_prompt_terms,
                max_tokens=self.config.max_prompt_tokens,
                include_brands=self.config.include_brands,
                include_products=self.config.include_products,
                include_technical_terms=self.config.include_technical_terms,
            )
        )

    def transcribe(
        self,
        audio: PreparedAudio,
        context_terms: Sequence[str] | None = None,
    ) -> ASRResult:
        try:
            pipe = self._get_pipeline()
        except ASRModelError as exc:
            return _error_result(exc.code, str(exc))

        started = perf_counter()
        initial_prompt = None
        if self.config.prompt_enabled and self._prompt_builder:
            initial_prompt = self._prompt_builder.build_prompt(context_terms=context_terms)

        try:
            chunking: dict[str, Any] = {}
            if self.config.chunk_length_s > 0:
                chunking["chunk_length_s"] = self.config.chunk_length_s
                if hasattr(self.config, "stride_length_s") and self.config.stride_length_s > 0:
                    chunking["stride_length_s"] = (
                        (self.config.stride_length_s, self.config.stride_length_s / 2.0)
                        if isinstance(self.config.stride_length_s, (int, float))
                        else self.config.stride_length_s
                    )

            audio_input: Any = {"raw": _read_pcm16(audio.path), "sampling_rate": audio.sample_rate}
            gen_kwargs: dict[str, Any] = {
                "language": self.config.language,
                "task": "transcribe",
                **({"max_new_tokens": self.config.max_new_tokens} if self.config.max_new_tokens > 0 else {}),
            }
            if initial_prompt:
                tokenizer = getattr(pipe, "tokenizer", None)
                if tokenizer and hasattr(tokenizer, "get_prompt_ids"):
                    try:
                        prompt_ids = tokenizer.get_prompt_ids(initial_prompt, return_tensors="pt")
                        model = getattr(pipe, "model", None)
                        if model and hasattr(model, "device"):
                            prompt_ids = prompt_ids.to(model.device)
                        gen_kwargs["prompt_ids"] = prompt_ids
                    except Exception as p_exc:
                        _LOGGER.warning("Could not encode prompt_ids for PhoWhisper: %s", p_exc)

            output = pipe(
                audio_input,
                return_timestamps=True,
                generate_kwargs=gen_kwargs,
                **chunking,
            )
            raw_text = output.get("text", "")
            chunks = output.get("chunks", [])
            segments = []
            for chunk in chunks:
                ts = chunk.get("timestamp", (0.0, 0.0))
                start = float(ts[0]) if ts and ts[0] is not None else 0.0
                end = float(ts[1]) if ts and ts[1] is not None else start
                segments.append(
                    TranscriptSegment(
                        start=start,
                        end=end,
                        text=chunk.get("text", ""),
                    )
                )
            if not segments and raw_text:
                segments.append(
                    TranscriptSegment(
                        start=0.0,
                        end=audio.duration_seconds,
                        text=raw_text,
                    )
                )
        except Exception as exc:
            code = "out_of_memory" if _is_out_of_memory(exc) else "inference_failed"
            message = (
                "PhoWhisper inference ran out of memory."
                if code == "out_of_memory"
                else f"PhoWhisper failed to transcribe audio: {exc}"
            )
            return _error_result(code, message)

        elapsed_ms = (perf_counter() - started) * 1_000
        rtf = (elapsed_ms / 1_000) / audio.duration_seconds if audio.duration_seconds > 0 else 0.0

        return ASRResult(
            status="success",
            raw_text=raw_text,
            language=self.config.language,
            segments=tuple(segments),
            metadata={
                "backend": "phowhisper",
                "model": self.config.model_name,
                "device": self.config.device,
                "compute_type": self.config.compute_type,
                "duration_seconds": audio.duration_seconds,
                "inference_time_ms": elapsed_ms,
                "real_time_factor": rtf,
                "initial_prompt": initial_prompt,
            },
        )

    def _get_pipeline(self) -> Any:
        if self._pipe is not None:
            return self._pipe
        with self._pipe_lock:
            if self._pipe is not None:
                return self._pipe
            try:
                import torch
                from transformers import pipeline

                model_id = self.config.model_name
                if "/" not in model_id and "\\" not in model_id:
                    model_id = f"vinai/PhoWhisper-{model_id}"

                device, dtype = _torch_device(self.config.device, torch, compute_type=self.config.compute_type)
                _LOGGER.info(
                    "Loading PhoWhisper (model=%s, device=%s, dtype=%s)",
                    model_id,
                    device,
                    dtype,
                )
                self._pipe = pipeline(
                    task="automatic-speech-recognition",
                    model=model_id,
                    device=device,
                    dtype=dtype,
                )
            except Exception as exc:
                raise ASRModelError(
                    "model_load_failed",
                    f"PhoWhisper could not load model: {exc}",
                ) from exc
        return self._pipe

    def unload(self) -> None:
        with self._pipe_lock:
            if self._pipe is not None:
                del self._pipe
                self._pipe = None
                try:
                    import gc
                    import torch

                    gc.collect()
                    if torch.cuda.is_available():
                        torch.cuda.empty_cache()
                except Exception:
                    pass


class FasterWhisperTranscriber(BaseTranscriber):
    """Deprecated legacy adapter. Faster-Whisper is removed from the active pipeline."""

    def __init__(self, config: ASRConfig | None = None) -> None:
        self.config = config or ASRConfig.from_env()
        self._model: Any | None = None
        self._model_lock = Lock()
        self._prompt_builder = self._init_prompt_builder()

    def _init_prompt_builder(self) -> DomainPromptBuilder:
        return DomainPromptBuilder(
            PromptBuilderConfig(
                enabled=self.config.prompt_enabled,
                strategy=self.config.prompt_strategy,
                custom_prompt=self.config.custom_prompt,
                max_terms=self.config.max_prompt_terms,
                max_tokens=self.config.max_prompt_tokens,
                include_brands=self.config.include_brands,
                include_products=self.config.include_products,
                include_technical_terms=self.config.include_technical_terms,
            )
        )

    def transcribe(
        self,
        audio: PreparedAudio,
        context_terms: Sequence[str] | None = None,
    ) -> ASRResult:
        try:
            model = self._get_model()
        except ASRModelError as exc:
            return _error_result(exc.code, str(exc))

        started = perf_counter()
        initial_prompt = None
        if self.config.prompt_enabled and self._prompt_builder:
            initial_prompt = self._prompt_builder.build_prompt(context_terms=context_terms)

        options: dict[str, Any] = {
            "language": self.config.language,
            "task": "transcribe",
            "beam_size": self.config.beam_size,
            "vad_filter": self.config.vad_filter,
        }
        if initial_prompt:
            options["initial_prompt"] = initial_prompt
            options["condition_on_previous_text"] = self.config.condition_on_previous_text
        try:
            try:
                model_segments, info = model.transcribe(str(audio.path), **options)
            except TypeError as exc:
                if "metadata_errors" not in str(exc):
                    raise
                model_segments, info = model.transcribe(_read_pcm16(audio.path), **options)
            segments = tuple(
                TranscriptSegment(
                    start=float(segment.start),
                    end=float(segment.end),
                    text=str(segment.text),
                    avg_logprob=float(getattr(segment, "avg_logprob", 0.0))
                    if hasattr(segment, "avg_logprob")
                    else None,
                    no_speech_prob=float(getattr(segment, "no_speech_prob", 0.0))
                    if hasattr(segment, "no_speech_prob")
                    else None,
                )
                for segment in model_segments
            )
        except Exception as exc:
            code = "out_of_memory" if _is_out_of_memory(exc) else "inference_failed"
            message = (
                "ASR inference ran out of memory."
                if code == "out_of_memory"
                else "Faster-Whisper failed to transcribe the audio."
            )
            return _error_result(code, message)

        elapsed_ms = (perf_counter() - started) * 1_000
        rtf = (elapsed_ms / 1_000) / audio.duration_seconds if audio.duration_seconds > 0 else 0.0
        raw_text = "".join(segment.text for segment in segments)
        return ASRResult(
            status="success",
            raw_text=raw_text,
            language=str(info.language) if getattr(info, "language", None) else None,
            segments=segments,
            metadata={
                "backend": "faster_whisper",
                "model": self.config.model_name,
                "device": self.config.device,
                "compute_type": self.config.compute_type,
                "duration_seconds": audio.duration_seconds,
                "inference_time_ms": elapsed_ms,
                "real_time_factor": rtf,
                "initial_prompt": initial_prompt,
            },
        )

    def _get_model(self) -> Any:
        if self._model is not None:
            return self._model
        with self._model_lock:
            if self._model is not None:
                return self._model
            try:
                self._model = _create_model(self.config)
            except Exception as exc:
                raise ASRModelError(
                    "model_load_failed",
                    "Faster-Whisper could not load the configured pretrained model.",
                ) from exc
        return self._model


def get_transcriber(config: ASRConfig | None = None) -> BaseTranscriber:
    cfg = config or ASRConfig.from_env()
    backend = cfg.backend.lower().strip()
    model_name = cfg.model_name.lower().strip()

    if backend == "faster_whisper":
        raise ValueError(
            "Faster-Whisper has been removed from the ASR pipeline. "
            "Please configure ASR_BACKEND='whisper_turbo' or 'phowhisper'."
        )
    if backend == "phowhisper" or "phowhisper" in model_name or "pho" in model_name:
        return PhoWhisperTranscriber(cfg)
    if backend in ("whisper_turbo", "whisper-turbo", "large-v3-turbo") or "turbo" in model_name:
        return WhisperTurboTranscriber(cfg)
    return WhisperTurboTranscriber(cfg)


def _create_model(config: ASRConfig) -> Any:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError("Install the faster-whisper project dependency to use ASR.") from exc
    return WhisperModel(
        config.model_name,
        device=config.device,
        compute_type=config.compute_type,
    )


def _torch_device(requested: str, torch: Any, compute_type: str = "float16") -> tuple[Any, Any]:
    """(device, dtype) for a transformers pipeline.
    CUDA: device index (e.g. 0) or string; FP16 or FP32 based on compute_type.
    MPS: 'mps'; FP16.
    CPU: -1; FP32.
    """
    dtype = torch.float16 if compute_type in ("float16", "fp16") else torch.float32

    if requested.startswith("cuda:"):
        idx = int(requested.split("cuda:")[1])
        return idx, dtype
    if requested in ("cuda", "auto") and torch.cuda.is_available():
        return 0, dtype
    if requested == "auto" and getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return "mps", torch.float16
    return -1, torch.float32


def _read_pcm16(path: Any) -> Any:
    """Mono 16-bit PCM WAV as float32 samples in [-1, 1] (the preprocessor's output format)."""
    import wave
    import numpy as np

    with wave.open(str(path)) as wav:
        frames = wav.readframes(wav.getnframes())
    return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0


def _is_out_of_memory(error: Exception) -> bool:
    message = str(error).lower()
    return "out of memory" in message or "bad_alloc" in message


def _error_result(code: str, message: str) -> ASRResult:
    return ASRResult(
        status="error",
        raw_text=None,
        language=None,
        error=ASRErrorInfo(code, message),
    )
