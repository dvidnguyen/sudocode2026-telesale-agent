from __future__ import annotations

import os

from langchain_google_genai import ChatGoogleGenerativeAI

from AgentHarness.llm.native import NativeChatProvider


class GeminiLLM(NativeChatProvider):
    def __init__(self):
        key = os.getenv("GEMINI_API_KEY") or os.getenv("GeminiKey")
        if not key:
            raise ValueError("Set GEMINI_API_KEY (or GeminiKey) in local .env")
        self.model = os.getenv("GEMINI_MODEL", "gemini-flash-latest")
        self.parameters = {
            "temperature": float(os.getenv("HARNESS_TEMPERATURE", "0.3")),
            "max_tokens": int(os.getenv("HARNESS_MAX_TOKENS", "1200")),
        }
        self.client = ChatGoogleGenerativeAI(
            model=self.model, api_key=key, timeout=20, max_retries=0, **self.parameters
        )
