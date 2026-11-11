"""Vietnamese text normalization (TN) for TTS: numbers, codes and names into spoken words.

Shared by the audio dataset builder and the voice agent (agent reply -> TN -> TTS).
"""

from core.speech.numbers import Dialect, read_digits, read_int, read_number
from core.speech.tn import Span, TNResult, normalize

__all__ = ["Dialect", "Span", "TNResult", "normalize", "read_digits", "read_int", "read_number"]
