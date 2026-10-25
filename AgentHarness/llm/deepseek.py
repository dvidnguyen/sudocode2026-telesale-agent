"""Official DeepSeek endpoint, using LangChain's OpenAI-compatible chat model."""

from __future__ import annotations

import os

from langchain_openai import ChatOpenAI

from AgentHarness.llm.native import NativeChatProvider


class DeepSeekLLM(NativeChatProvider):
    provider = "deepseek"

    def __init__(self):
        key = os.getenv("DEEPSEEK_API_KEY") or os.getenv("DeepseekKey")
        if not key:
            raise ValueError("Set DEEPSEEK_API_KEY or DeepseekKey in root .env")
        self.model = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")
        self.parameters = {
            "temperature": float(os.getenv("HARNESS_TEMPERATURE", "0.3")),
            "max_tokens": int(os.getenv("HARNESS_MAX_TOKENS", "1200")),
            "thinking": {"type": "disabled"},
        }
        self.client = ChatOpenAI(
            model=self.model,
            api_key=key,
            base_url="https://api.deepseek.com",
            temperature=self.parameters["temperature"],
            max_tokens=self.parameters["max_tokens"],
            extra_body={"thinking": self.parameters["thinking"]},
            timeout=float(os.getenv("HARNESS_LLM_TIMEOUT_SECONDS", "20")),
            max_retries=0,
            streaming=True,
            stream_usage=True,
            use_responses_api=False,
        )
