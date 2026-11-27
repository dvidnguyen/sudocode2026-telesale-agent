"""L2 endpointer: has the caller finished their turn, or are they only pausing? VadFrames in, turn events out.

Endpointers share one interface (`push`, `flush`, `reset`), so a text- or model-based one can be added later without
touching L1 / L3. v1 is silence-based only: `SilenceEndpointer` (the browser's rules) and `DualGateEndpointer`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from core.voice.stream.audio_in import SR
from core.voice.stream.config import StreamConfig
from core.voice.stream.vad import FRAME_MS, VAD_FRAME, VadFrame


@dataclass(frozen=True)
class SpeechStart:
    at_s: float  # call time of the first voiced frame


@dataclass(frozen=True)
class MaybeEnd:
    at_s: float  # call time the pause reached `maybe_end_ms`; the turn is still open
    begin: int = 0  # as in EndOfTurn: where the utterance starts
    last_voiced: int = 0  # as in EndOfTurn; unchanged at the close = nothing was said since
    voiced_ms: int = 0
    partial: object = None  # `Utterance` so far, filled by StreamSession (early ASR)


@dataclass(frozen=True)
class EndOfTurn:
    begin: int  # 16 kHz sample where the utterance starts (preroll included)
    stop: int  # sample where the turn was closed (last voiced frame + silence)
    last_voiced: int  # sample where the last voiced frame ends (the BTC "user stopped speaking" point)
    voiced_ms: int
    hit_max: bool  # closed by max_speech_ms, not by silence


TurnEvent = SpeechStart | MaybeEnd | EndOfTurn


class Endpointer(Protocol):
    def push(self, frame: VadFrame) -> list[TurnEvent]: ...
    def flush(self) -> list[TurnEvent]: ...
    def reset(self) -> None: ...

    @property
    def speaking(self) -> bool: ...


class SilenceEndpointer:
    """A turn starts after `start_frames` voiced frames and ends after `silence_ms` without one (ui/lib/voice/mic.ts)."""

    def __init__(self, config: StreamConfig) -> None:
        self.cfg = config
        self.reset()

    @property
    def speaking(self) -> bool:
        return self._speaking

    def reset(self) -> None:
        self._speaking = False
        self._run = self._silent_ms = self._speech_ms = 0
        self._begin = self._last_voiced = self._at = 0
        self._maybe = False

    def voiced(self, f: VadFrame) -> bool:
        """Frame decision with hysteresis: easier to stay in speech than to enter it."""
        thr = self.cfg.vad_threshold - 0.15 if self._speaking else self.cfg.vad_threshold
        return self.gate(f) and f.p >= thr

    def gate(self, f: VadFrame) -> bool:
        return f.gated

    def push(self, f: VadFrame) -> list[TurnEvent]:
        cfg, v = self.cfg, self.voiced(f)
        self._at = f.end
        if not self._speaking:
            self._run = self._run + 1 if v else 0
            if self._run < cfg.start_frames:
                return []
            first = f.end - self._run * VAD_FRAME
            self._speaking, self._speech_ms, self._silent_ms, self._maybe = True, self._run * FRAME_MS, 0, False
            self._begin, self._last_voiced = max(0, first - cfg.preroll_ms * SR // 1000), f.end
            return [SpeechStart(at_s=first / SR)]
        self._speech_ms += FRAME_MS
        if v:
            self._silent_ms, self._last_voiced, self._maybe = 0, f.end, False
        else:
            self._silent_ms += FRAME_MS
        out: list[TurnEvent] = []
        if not self._maybe and cfg.maybe_end_ms <= self._silent_ms < cfg.silence_ms:
            self._maybe = True
            out.append(MaybeEnd(at_s=f.end / SR, begin=self._begin, last_voiced=self._last_voiced,
                                voiced_ms=self._speech_ms - self._silent_ms))
        if self._silent_ms >= cfg.silence_ms or self._speech_ms >= cfg.max_speech_ms:
            out += self._close(f.end, hit_max=self._speech_ms >= cfg.max_speech_ms)
        return out

    def flush(self) -> list[TurnEvent]:
        out = self._close(self._at, hit_max=False) if self._speaking else []
        self.reset()
        return out

    def _close(self, stop: int, hit_max: bool) -> list[TurnEvent]:
        voiced_ms = self._speech_ms - self._silent_ms
        begin, last = self._begin, self._last_voiced
        self._speaking, self._run = False, 0
        if voiced_ms < self.cfg.min_speech_ms:
            return []
        return [EndOfTurn(begin=begin, stop=stop, last_voiced=last, voiced_ms=voiced_ms, hit_max=hit_max)]


class DualGateEndpointer(SilenceEndpointer):
    """Silence rules with two level gates: strict to open a turn (noise and voices behind stay out), loose while a turn
    is open (the caller's quieter sentence ends do not count as silence and split the turn)."""

    def gate(self, f: VadFrame) -> bool:
        return f.within(self.cfg.hold_gate_db if self._speaking else self.cfg.start_gate_db)


def make_endpointer(config: StreamConfig) -> Endpointer:
    return DualGateEndpointer(config) if config.endpointer == "dual_gate" else SilenceEndpointer(config)
