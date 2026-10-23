"""Chat Completions adapter for a user-configured third-party gateway."""
from __future__ import annotations

import os
from time import perf_counter

from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI


class OpenAICompatibleLLM:
    provider = "openai-compatible"

    def __init__(self):
        key = os.getenv("HARNESS_OPENAI_API_KEY")
        if not key:
            raise ValueError("Set HARNESS_OPENAI_API_KEY in AgentHarness/.env")
        self.model = os.getenv("HARNESS_OPENAI_MODEL", "tiemhoahisi/gpt-5.6-terra-cheap")
        self.base_url = os.getenv("HARNESS_OPENAI_BASE_URL", "https://api.xah.io/v1")
        self.parameters = {"max_tokens": int(os.getenv("HARNESS_MAX_TOKENS", "1200"))}
        temperature = os.getenv("HARNESS_OPENAI_TEMPERATURE", "0.3").strip()
        if temperature:
            self.parameters["temperature"] = float(temperature)
        self.client = ChatOpenAI(
            model=self.model, api_key=key, base_url=self.base_url,
            timeout=float(os.getenv("HARNESS_LLM_TIMEOUT_SECONDS", "20")),
            max_retries=0, stream_usage=False, use_responses_api=False,
            **self.parameters,
        )

    async def reply(self, messages, tools):
        model = self.client.bind_tools(tools) if tools else self.client
        started, first, aggregate = perf_counter(), None, None
        async for chunk in model.astream(messages):
            if first is None and chunk.content:
                first = int((perf_counter() - started) * 1000)
            aggregate = chunk if aggregate is None else aggregate + chunk
        if aggregate is None:
            raise RuntimeError("empty_provider_response")
        return AIMessage(content=aggregate.content, tool_calls=aggregate.tool_calls, response_metadata={**aggregate.response_metadata, "provider_first_token_ms": first})
