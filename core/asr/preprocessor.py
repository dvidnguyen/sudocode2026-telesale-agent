from __future__ import annotations

import io
import tempfile
from dataclasses import dataclass
from pathlib import Path

from core.asr.config import ASRConfig
from core.asr.exceptions import AudioProcessingError

AudioInput = str | Path | bytes | bytearray


@dataclass
class PreparedAudio:
    path: Path
    duration_seconds: float
    sample_rate: int
    channels: int
    _temporary_path: Path

    def close(self) -> None:
        self._temporary_path.unlink(missing_ok=True)

    def __enter__(self) -> PreparedAudio:
        return self

    def __exit__(
        self,
        _exc_type: object,
        _exc_value: object,
        _traceback: object,
    ) -> None:
        self.close()


class AudioPreprocessor:
    def __init__(self, config: ASRConfig | None = None) -> None:
        self.config = config or ASRConfig.from_env()

    def preprocess(self, audio: AudioInput) -> PreparedAudio:
        source, file_size, suffix = self._open_source(audio)
        if file_size == 0:
            raise AudioProcessingError("empty_audio", "Audio input is empty.")
        if file_size > self.config.max_file_size_bytes:
            raise AudioProcessingError("audio_too_large", "Audio input exceeds the configured size limit.")
        if suffix and suffix.lower() not in self.config.supported_formats:
            raise AudioProcessingError("unsupported_format", "Audio format is not supported.")

        try:
            import av
        except ImportError as exc:
            raise AudioProcessingError(
                "audio_dependency_missing",
                "PyAV is required for audio decoding and preprocessing.",
            ) from exc

        temporary_path: Path | None = None
        output = None
        source_file = source if isinstance(source, io.BytesIO) else None
        try:
            with av.open(source, mode="r") as container:
                streams = [stream for stream in container.streams if stream.type == "audio"]
                if not streams:
                    raise AudioProcessingError("no_audio_stream", "Input contains no audio stream.")
                stream = streams[0]
                temporary = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
                temporary_path = Path(temporary.name)
                temporary.close()
                output = av.open(str(temporary_path), mode="w", format="wav")
                output_stream = output.add_stream("pcm_s16le", rate=self.config.sample_rate)
                output_stream.layout = "mono"
                resampler = av.AudioResampler(
                    format="s16",
                    layout="mono",
                    rate=self.config.sample_rate,
                )

                duration = 0.0
                decoded_samples = 0
                for frame in container.decode(stream):
                    if frame.samples <= 0 or frame.sample_rate <= 0:
                        continue
                    duration += frame.samples / frame.sample_rate
                    decoded_samples += frame.samples
                    if duration > self.config.max_duration_seconds:
                        raise AudioProcessingError(
                            "audio_too_long",
                            "Audio input exceeds the configured duration limit.",
                        )
                    for converted in resampler.resample(frame):
                        for packet in output_stream.encode(converted):
                            output.mux(packet)
                if decoded_samples == 0:
                    raise AudioProcessingError("invalid_audio", "Audio contains no decodable samples.")
                for converted in resampler.resample(None):
                    for packet in output_stream.encode(converted):
                        output.mux(packet)
                for packet in output_stream.encode(None):
                    output.mux(packet)
                output.close()
                output = None
                return PreparedAudio(
                    path=temporary_path,
                    duration_seconds=duration,
                    sample_rate=self.config.sample_rate,
                    channels=1,
                    _temporary_path=temporary_path,
                )
        except AudioProcessingError:
            raise
        except Exception as exc:
            raise AudioProcessingError(
                "invalid_audio",
                "Audio input could not be decoded or converted.",
            ) from exc
        finally:
            if output is not None:
                output.close()
            if temporary_path is not None and (output is not None or not temporary_path.exists()):
                temporary_path.unlink(missing_ok=True)
            if source_file is not None:
                source_file.close()

    def _open_source(self, audio: AudioInput) -> tuple[str | io.BytesIO, int, str]:
        if isinstance(audio, (bytes, bytearray)):
            data = bytes(audio)
            return io.BytesIO(data), len(data), ""
        if not isinstance(audio, (str, Path)):
            raise AudioProcessingError("invalid_input", "Audio input must be a path or bytes.")
        path = Path(audio)
        try:
            if not path.is_file():
                raise AudioProcessingError("missing_file", "Audio file does not exist.")
            size = path.stat().st_size
        except OSError as exc:
            raise AudioProcessingError("audio_unavailable", "Audio file cannot be accessed.") from exc
        return str(path), size, path.suffix
