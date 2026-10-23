from __future__ import annotations

import os

from langchain_core.messages import AIMessage
from langchain_google_genai import ChatGoogleGenerativeAI


class GeminiLLM:
    def __init__(self):
        key = os.getenv("GEMINI_API_KEY") or os.getenv("GeminiKey")
        if not key:
            raise ValueError("Set GEMINI_API_KEY (or GeminiKey) in local .env")
        self.model = os.getenv("GEMINI_MODEL", "gemini-flash-latest")
        self.parameters = {"temperature": float(os.getenv("HARNESS_TEMPERATURE", "0.3")), "max_tokens": int(os.getenv("HARNESS_MAX_TOKENS", "1200"))}
        self.client = ChatGoogleGenerativeAI(model=self.model, api_key=key, timeout=20, max_retries=0, **self.parameters)

    async def reply(self, messages, tools):
        model = self.client.bind_tools(tools) if tools else self.client
        # astream gives a genuine provider first-chunk measurement; the harness buffers content.
        from time import perf_counter
        started, first, aggregate = perf_counter(), None, None
        async for chunk in model.astream(messages):
            if first is None and chunk.content:
                first = int((perf_counter() - started) * 1000)
            aggregate = chunk if aggregate is None else aggregate + chunk
        if aggregate is None:
            raise RuntimeError("empty_provider_response")
        result = AIMessage(content=aggregate.content, tool_calls=aggregate.tool_calls, response_metadata={**aggregate.response_metadata, "provider_first_token_ms": first})
        return result
