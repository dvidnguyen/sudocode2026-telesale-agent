"""Provider-independent speech recognition interfaces and Faster-Whisper adapter."""

from core.asr.config import ASRConfig
from core.asr.schemas import ASRErrorInfo, ASRResult, TranscriptSegment
from core.asr.service import ASRService

__all__ = ["ASRConfig", "ASRErrorInfo", "ASRResult", "ASRService", "TranscriptSegment"]
