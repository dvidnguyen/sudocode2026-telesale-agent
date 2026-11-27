"""L5 post-call metrics from the two channels of a recording: response latency p50 / p95 / p99, talk-over, premature
and late endpointing. Same code for bench simulations and real calls.

Each channel gets its own VAD pass (the caller channel through L0 + L1 with DFN3, the agent channel without).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from core.voice.stream.audio_in import SR
from core.voice.stream.config import StreamConfig
from core.voice.stream.session import StreamSession, Utterance


@dataclass(frozen=True)
class Rules:
    agent_join_s: float = 1.0  # agent speech closer than this belongs to one agent turn
    cut_window_s: float = 1.0  # caller speaks again this soon after the agent started → they were cut off
    late_s: float = 1.5  # gap between caller end and agent start above this → caller left waiting
    min_caller_s: float = 0.3  # shorter caller bursts (cough, click) are ignored
    min_overlap_s: float = 0.2  # agent starting over the caller counts only if they overlap this long
    min_response_s: float = 0.2  # no agent answers faster: the caller end it answered is at least this far back
    max_pause_s: float = 2.0  # a caller resuming within this pause was mid-turn; later is a new turn


def speech_segments(x: np.ndarray, *, denoise: bool) -> list[tuple[float, float]]:
    """(start_s, end_s) of speech in one channel: L0 + L1 with short-pause rules (no preroll, 200 ms silence)."""
    cfg = StreamConfig(denoise="dfn3" if denoise else "none", vad="silero_gate" if denoise else "silero",
                       preroll_ms=0, silence_ms=200, min_speech_ms=100, maybe_end_ms=10_000)
    s = StreamSession(cfg, sample_rate=SR)
    ev = [e for i in range(0, len(x), 3200) for e in s.push(x[i: i + 3200])] + s.flush()
    return [(u.start_s, u.last_voiced_s) for u in ev if isinstance(u, Utterance)]


def _join(segs: list[tuple[float, float]], gap: float) -> list[tuple[float, float]]:
    out: list[list[float]] = []
    for a, b in sorted(segs):
        if out and a - out[-1][1] < gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def _pct(xs: list[float], q: float) -> float | None:
    return round(float(np.percentile(xs, q)), 3) if xs else None


def turn_metrics(caller: list[tuple[float, float]], agent: list[tuple[float, float]], rules: Rules = Rules()) -> dict:
    """Metrics from speech segments of each channel (seconds on the call timeline)."""
    caller = [(a, b) for a, b in caller if b - a >= rules.min_caller_s]
    turns = _join(agent, rules.agent_join_s)
    latency, talk_over, premature, late = [], [], [], []
    prev_end = -1.0
    for a0, a1 in turns:
        if any(a < a0 and b > a0 + rules.min_overlap_s for a, b in caller):
            talk_over.append(a0)  # the agent started while the caller was speaking
        # The caller end this agent turn answered: the latest one since the previous agent turn.
        ends = [b for _, b in caller if prev_end <= b <= a0 - rules.min_response_s]
        if ends:
            answered = max(ends)
            latency.append(a0 - answered)
            if a0 - answered > rules.late_s:
                late.append(a0)
            # The caller went on after that end (before the agent, or right after it started): cut off mid-turn.
            if any(answered < a <= min(a0 + rules.cut_window_s, answered + rules.max_pause_s) for a, _ in caller):
                premature.append(a0)
        prev_end = a1
    n = len(turns) or 1
    return {
        "agent_turns": len(turns),
        "responses": len(latency),
        "latency_p50_s": _pct(latency, 50), "latency_p95_s": _pct(latency, 95), "latency_p99_s": _pct(latency, 99),
        "talk_over": len(talk_over), "talk_over_pct": round(100 * len(talk_over) / n, 1),
        "premature": len(premature), "premature_pct": round(100 * len(premature) / n, 1),
        "late": len(late), "late_pct": round(100 * len(late) / n, 1),
        "latency_s": [round(x, 3) for x in latency],
        "at": {"talk_over": talk_over, "premature": premature, "late": late},
    }


def call_metrics(caller: np.ndarray, agent: np.ndarray, rules: Rules = Rules()) -> dict:
    """Both channels (16 kHz float) → turn metrics."""
    return turn_metrics(speech_segments(caller, denoise=True), speech_segments(agent, denoise=False), rules)
