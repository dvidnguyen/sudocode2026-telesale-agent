from __future__ import annotations

from abc import ABC, abstractmethod
from threading import Lock
from time import perf_counter
from typing import Any

from core.asr.config import ASRConfig
from core.asr.exceptions import ASRModelError
from core.asr.preprocessor import PreparedAudio
from core.asr.schemas import ASRErrorInfo, ASRResult, TranscriptSegment


class BaseTranscriber(ABC):
    @abstractmethod
    def transcribe(self, audio: PreparedAudio) -> ASRResult:
        """Recognize prepared audio and return an unnormalized transcript."""


class FasterWhisperTranscriber(BaseTranscriber):
    def __init__(self, config: ASRConfig | None = None) -> None:
        self.config = config or ASRConfig.from_env()
        self._model: Any | None = None
        self._model_lock = Lock()

    def transcribe(self, audio: PreparedAudio) -> ASRResult:
        try:
            model = self._get_model()
        except ASRModelError as exc:
            return _error_result(exc.code, str(exc))

        started = perf_counter()
        options = {"language": self.config.language, "task": "transcribe",
                   "beam_size": self.config.beam_size, "vad_filter": self.config.vad_filter}
        try:
            try:
                model_segments, info = model.transcribe(str(audio.path), **options)
            except TypeError as exc:
                # faster-whisper 1.2 decodes files with av.open(metadata_errors=...), gone in av >= 15
                # (the only versions with Python 3.14 wheels). The prepared file is 16 kHz mono PCM,
                # so read it here and hand faster-whisper the samples instead.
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


class PhoWhisperTranscriber(BaseTranscriber):
    """Adapter for VinAI PhoWhisper speech recognition model via Hugging Face pipeline."""

    def __init__(self, config: ASRConfig | None = None) -> None:
        self.config = config or ASRConfig.from_env()
        self._pipe: Any | None = None
        self._pipe_lock = Lock()

    def transcribe(self, audio: PreparedAudio) -> ASRResult:
        try:
            pipe = self._get_pipeline()
        except ASRModelError as exc:
            return _error_result(exc.code, str(exc))

        started = perf_counter()
        try:
            chunking = {"chunk_length_s": self.config.chunk_length_s} if self.config.chunk_length_s > 0 else {}
            audio_input: Any = {"raw": _read_pcm16(audio.path), "sampling_rate": audio.sample_rate}
            output = pipe(
                audio_input,
                return_timestamps=True,
                generate_kwargs={"language": self.config.language, "task": "transcribe",
                                 **({"max_new_tokens": self.config.max_new_tokens} if self.config.max_new_tokens > 0 else {})},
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
                "duration_seconds": audio.duration_seconds,
                "inference_time_ms": elapsed_ms,
                "real_time_factor": rtf,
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

                device, dtype = _torch_device(self.config.device, torch)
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


def get_transcriber(config: ASRConfig | None = None) -> BaseTranscriber:
    cfg = config or ASRConfig.from_env()
    if cfg.backend == "phowhisper":
        return PhoWhisperTranscriber(cfg)
    return FasterWhisperTranscriber(cfg)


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


def _torch_device(requested: str, torch: Any) -> tuple[Any, Any]:
    """(device, dtype) for a transformers pipeline. "cuda" uses CUDA when present; "auto" picks CUDA, then
    Apple GPU (MPS), then CPU; GPUs run fp16, CPU fp32."""
    if requested in ("cuda", "auto") and torch.cuda.is_available():
        return 0, torch.float16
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
