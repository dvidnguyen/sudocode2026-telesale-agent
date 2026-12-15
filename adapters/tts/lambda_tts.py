"""Lambda Web Adapter response streaming, split HTTP metadata before PCM."""

import asyncio
import json

from adapters.aws import lambda_client
from core.voice.tts import TTSUnavailable, VieneuTTS


def request(path, body=None):
    method = "POST" if body is not None else "GET"
    return json.dumps(
        {
            "version": "2.0",
            "routeKey": "$default",
            "rawPath": path,
            "rawQueryString": "",
            "headers": {"content-type": "application/json", "host": "localhost"},
            "requestContext": {
                "domainName": "localhost",
                "stage": "$default",
                "http": {
                    "method": method,
                    "path": path,
                    "protocol": "HTTP/1.1",
                    "sourceIp": "127.0.0.1",
                    "userAgent": "agent",
                },
            },
            "isBase64Encoded": False,
            "body": json.dumps(body) if body is not None else None,
        }
    ).encode()


class LambdaTTS(VieneuTTS):
    def __init__(self, config, function):
        super().__init__(config)
        self.function = function

    async def _response(self, payload):
        stream = None
        try:

            def open_stream():
                return lambda_client(self.config.tts_timeout_s).invoke_with_response_stream(
                    FunctionName=self.function, Payload=payload
                )["EventStream"]

            stream = await asyncio.to_thread(open_stream)
            iterator = iter(stream)
            header = b""
            while event := await asyncio.to_thread(next, iterator, None):
                if "InvokeComplete" in event:
                    if event["InvokeComplete"].get("ErrorCode") or header is not None:
                        raise TTSUnavailable("Invalid Lambda response")
                    return
                chunk = event["PayloadChunk"]["Payload"]
                if header is not None:
                    header, sep, chunk = (header + chunk).partition(b"\0" * 8)
                    if len(header) > 65536:
                        raise TTSUnavailable("Missing response metadata")
                    if not sep:
                        continue
                    if json.loads(header)["statusCode"] != 200:
                        raise TTSUnavailable("Speech service error")
                    header = None
                if chunk:
                    yield chunk
            raise TTSUnavailable("Truncated Lambda response")
        except Exception as exc:
            raise TTSUnavailable(type(exc).__name__) from exc
        finally:
            if stream is not None:
                await asyncio.to_thread(stream.close)

    async def stream(self, text):
        payload = request("/v1/audio/speech", self.speech_body(text))
        carry = b""
        async for chunk in self._response(payload):
            data = carry + chunk
            cut = len(data) - len(data) % 2
            carry = data[cut:]
            if cut:
                yield data[:cut]

    async def health(self):
        try:
            data = b"".join([part async for part in self._response(request("/health"))])
            return {"ok": True, **json.loads(data)}
        except (TTSUnavailable, ValueError) as exc:
            return {"ok": False, "error": type(exc).__name__}
