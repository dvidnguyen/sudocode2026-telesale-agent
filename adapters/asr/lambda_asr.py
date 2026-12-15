import asyncio
import base64

from adapters.asr.local import cpp_config
from adapters.aws import invoke
from core.voice.asr import Heard, warmup_wav, wav_seconds


class LambdaASR:
    async def warmup(self):
        return await self.transcribe(warmup_wav())

    def __init__(self, function):
        self.function = function
        self.config = cpp_config()
        self.loaded = False

    async def transcribe(self, wav):
        event = {"wav": base64.b64encode(wav).decode("ascii")}
        try:
            heard = Heard(**await asyncio.to_thread(invoke, self.function, event))
        except Exception as exc:
            return Heard("", 0, wav_seconds(wav), type(exc).__name__)
        self.loaded = self.loaded or not heard.error
        return heard
