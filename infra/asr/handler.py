"""Start the same whisper.cpp server once per Lambda environment."""

import asyncio
import base64
import subprocess
import time
import urllib.request
from dataclasses import asdict
from functools import lru_cache

from adapters.asr.local import build


@lru_cache
def engine():
    process = subprocess.Popen(["/app/infra/asr/start.sh"])
    for _ in range(300):
        if process.poll() is not None:
            raise RuntimeError("whisper-server exited")
        try:
            with urllib.request.urlopen("http://127.0.0.1:8012/health", timeout=1):
                return build(http=True)
        except OSError:
            time.sleep(0.1)
    process.terminate()
    raise TimeoutError("whisper-server startup")


def handler(event, context=None):
    wav = base64.b64decode(event["wav"], validate=True)
    return asdict(asyncio.run(engine().transcribe(wav)))
