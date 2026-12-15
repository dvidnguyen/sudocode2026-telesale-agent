import os

from core.asr.config import ASRConfig
from core.voice.asr import LiveASR


def cpp_config():
    return ASRConfig.from_env({**os.environ, "ASR_BACKEND": "whisper_cpp", "ASR_DEVICE": "cpu"})


def build(http=False):
    return LiveASR(cpp_config() if http else None)
