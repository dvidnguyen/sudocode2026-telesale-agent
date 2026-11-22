"""Voice call on top of `CallAgent`: end of speech → local ASR → `respond_stream` → TN → streaming TTS.

Design and progress: docs/architecture/voice/voicestream/README.md. The agent turn itself is unchanged (guard, PII, tools, memory);
this package only turns audio into the customer text and the streamed reply into audio.
"""

from core.voice.config import VoiceConfig
from core.voice.runtime import VoiceRuntime

__all__ = ["VoiceConfig", "VoiceRuntime"]
