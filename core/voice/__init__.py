"""Voice call on top of `CallAgent`: end of speech → local ASR → `respond_stream` → TN → streaming TTS.

Design and progress: docs/architecture/voice/voicestream/README.md. The agent turn itself is unchanged (guard, PII, tools, memory);
this package only turns audio into the customer text and the streamed reply into audio.
"""

from core.voice.config import VoiceConfig

def __getattr__(name: str):
    if name == "VoiceRuntime":
        from core.voice.runtime import VoiceRuntime
        return VoiceRuntime
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

__all__ = ["VoiceConfig", "VoiceRuntime"]
