"""Chat Completions adapter for a user-configured third-party gateway."""

from __future__ import annotations

import os

from langchain_openai import ChatOpenAI

from AgentHarness.llm.native import NativeChatProvider


class OpenAICompatibleLLM(NativeChatProvider):
    provider = "openai-compatible"

    def __init__(self):
        key = os.getenv("HARNESS_OPENAI_API_KEY")
        if not key:
            raise ValueError("Set HARNESS_OPENAI_API_KEY in AgentHarness/.env")
        self.model = os.getenv(
            "HARNESS_OPENAI_MODEL", "tiemhoahisi/gpt-5.6-terra-cheap"
        )
        self.base_url = os.getenv("HARNESS_OPENAI_BASE_URL", "https://api.xah.io/v1")
        self.parameters = {"max_tokens": int(os.getenv("HARNESS_MAX_TOKENS", "1200"))}
        temperature = os.getenv("HARNESS_OPENAI_TEMPERATURE", "0.3").strip()
        if temperature:
            self.parameters["temperature"] = float(temperature)
        self.client = ChatOpenAI(
            model=self.model,
            api_key=key,
            base_url=self.base_url,
            timeout=float(os.getenv("HARNESS_LLM_TIMEOUT_SECONDS", "20")),
            max_retries=0,
            stream_usage=False,
            use_responses_api=False,
            streaming=True,
            **self.parameters,
        )
