from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class VoiceConfig:
    """Voice settings from the environment (ASR itself is configured by the `ASR_*` variables of core/asr)."""

    tts_url: str = "http://127.0.0.1:8011"  # VieNeu-TTS OpenAI-compatible server (apps.openai_speech)
    tts_voice: str = "Xuân Vĩnh"  # agent voice of the team's audio dataset (Bắc), simulator/audio/voices.py
    tts_sample_rate: int = 24_000
    tts_timeout_s: float = 30.0
    hold_after_s: float = 2.0  # nothing said yet after this long → one short "please wait" fitted to the question
    dialect: str = "bac"  # TN dialect of the agent voice (nghìn / linh)

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> VoiceConfig:
        env = os.environ if environ is None else environ
        return cls(
            tts_url=env.get("VOICE_TTS_URL", cls.tts_url).rstrip("/"),
            tts_voice=env.get("VOICE_TTS_VOICE", cls.tts_voice),
            tts_sample_rate=int(env.get("VOICE_TTS_SAMPLE_RATE", cls.tts_sample_rate)),
            tts_timeout_s=float(env.get("VOICE_TTS_TIMEOUT_S", cls.tts_timeout_s)),
            hold_after_s=float(env.get("VOICE_HOLD_AFTER_S", cls.hold_after_s)),
            dialect=env.get("VOICE_DIALECT", cls.dialect),
        )
