"""One call's voice input: L0 audio in → L1 VAD → L2 endpointer, with the audio kept to cut each utterance.

Feed caller audio as it arrives (8 / 16 / 48 kHz, PCM16 bytes or float32); get `SpeechStart`, `MaybeEnd` and
`Utterance` (raw + denoised 16 kHz audio of the turn; the ASR gets raw). Not thread-safe: one instance per call.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from core.voice.stream.audio_in import SR, AudioIn, to_wav
from core.voice.stream.config import StreamConfig
from core.voice.stream.endpoint import Endpointer, EndOfTurn, MaybeEnd, SpeechStart, make_endpointer
from core.voice.stream.vad import Vad, VadFrame


@dataclass
class Utterance:
    raw: np.ndarray  # 16 kHz float32, preroll included
    denoised: np.ndarray  # same span after L0's VAD branch (== raw when denoise is off)
    start_s: float
    end_s: float  # call time the turn was closed (last voiced frame + silence)
    last_voiced_s: float  # call time the caller stopped speaking (TTFA starts here)
    voiced_ms: int
    hit_max: bool  # closed by max_speech_ms, not by silence
    asr_audio: str = "raw"

    def wav(self, which: str | None = None) -> bytes:
        """16 kHz mono PCM16 WAV of the audio meant for the ASR (or `which`: raw | denoised)."""
        return to_wav(self.denoised if (which or self.asr_audio) == "denoised" else self.raw)


Event = SpeechStart | MaybeEnd | Utterance


class StreamSession:
    def __init__(self, config: StreamConfig | None = None, sample_rate: int = SR,
                 endpointer: Endpointer | None = None) -> None:
        self.cfg = config or StreamConfig.from_env()
        self.audio_in = AudioIn(self.cfg, sample_rate)
        self.vad = Vad(self.cfg)
        self.endpointer = endpointer or make_endpointer(self.cfg)
        self.frames: list[VadFrame] = []  # L1 output of the last push (for logging / metrics)
        self.last_raw = np.zeros(0, np.float32)  # L0 raw branch of the last push (for the L5 recorder)
        self._raw = np.zeros(0, np.float32)
        self._den = np.zeros(0, np.float32)
        self._base = 0  # call sample index of `_raw[0]`
        self._begin = 0  # start of the open turn (to know what audio to keep)

    def push(self, pcm: bytes | np.ndarray) -> list[Event]:
        raw, clean = self.audio_in.push(pcm)
        self.last_raw = raw
        self._raw = np.concatenate([self._raw, raw])
        self._den = np.concatenate([self._den, clean])
        self.frames = self.vad.push(clean)
        out: list[Event] = []
        for f in self.frames:
            out += self._map(self.endpointer.push(f))
        self._trim()
        return out

    def flush(self) -> list[Event]:
        """End of the call (or of listening): close a turn still open."""
        return self._map(self.endpointer.flush())

    def reset(self) -> None:
        """Drop anything half-heard (the agent started speaking, half-duplex). Models and the learned level stay."""
        self.endpointer.reset()

    @property
    def time_s(self) -> float:
        """Call time of the audio processed so far (end of the aligned 16 kHz timeline)."""
        return (self._base + len(self._raw)) / SR

    def _map(self, events) -> list[Event]:
        out: list[Event] = []
        for e in events:
            if isinstance(e, EndOfTurn):
                out.append(self._cut(e.begin, e.stop, e.last_voiced, e.voiced_ms, e.hit_max))
            elif isinstance(e, MaybeEnd):
                long_enough = e.voiced_ms >= self.cfg.min_speech_ms
                so_far = self._cut(e.begin, int(e.at_s * SR), e.last_voiced, e.voiced_ms, False) if long_enough else None
                out.append(replace(e, partial=so_far))
            else:
                if isinstance(e, SpeechStart):
                    self._begin = max(0, int(e.at_s * SR) - self.cfg.preroll_ms * SR // 1000)
                out.append(e)
        return out

    def _cut(self, begin: int, stop: int, last_voiced: int, voiced_ms: int, hit_max: bool) -> Utterance:
        a = max(begin, self._base) - self._base
        b = min(stop, self._base + len(self._raw)) - self._base
        return Utterance(raw=self._raw[a:b].copy(), denoised=self._den[a:b].copy(), start_s=(a + self._base) / SR,
                         end_s=stop / SR, last_voiced_s=last_voiced / SR, voiced_ms=voiced_ms, hit_max=hit_max,
                         asr_audio=self.cfg.asr_audio)

    def _trim(self) -> None:
        """Keep only what an open turn (or the next preroll) can still need, in ≥ 1 s steps."""
        end = self._base + len(self._raw)
        keep_from = self._begin if self.endpointer.speaking else end - self.cfg.preroll_ms * SR // 1000 - 2 * 512
        cut = max(0, min(keep_from, end) - self._base)
        if cut > SR:
            self._raw, self._den, self._base = self._raw[cut:], self._den[cut:], self._base + cut
