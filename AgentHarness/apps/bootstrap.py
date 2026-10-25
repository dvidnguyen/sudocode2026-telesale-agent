"""Composition root; selects mocks/implementations without coupling core modules."""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

from AgentHarness.memory.mock import MockMemory
from AgentHarness.rag.mock import MockRag
from AgentHarness.service import HarnessService
from AgentHarness.tools.btc import LocalCommerceTools

ROOT = Path(__file__).resolve().parents[2]

"""
Tạo commerce LangChain tools và memory mock trực tiếp trong process.
Tạo RAG mock.
Truyền các thành phần vào HarnessService.
"""


@asynccontextmanager
async def create_service(
    provider=None,
    output_dir="outputs/harness",
    llm=None,
    deadline=None,
    *,
    tools=None,
    memory=None,
    rag=None,
):
    load_dotenv(ROOT / "AgentHarness/.env", override=False)
    load_dotenv(ROOT / ".env", override=False)
    provider = provider or os.getenv("HARNESS_PROVIDER", "fake")
    if llm is None:
        if provider == "gemini":
            from AgentHarness.llm.gemini import GeminiLLM

            llm = GeminiLLM()
        elif provider == "openai":
            from AgentHarness.llm.openai_compatible import OpenAICompatibleLLM

            llm = OpenAICompatibleLLM()
        elif provider == "deepseek":
            from AgentHarness.llm.deepseek import DeepSeekLLM

            llm = DeepSeekLLM()
        elif provider == "fake":
            from AgentHarness.llm.fake import FakeLLM

            llm = FakeLLM()
        else:
            raise ValueError(
                "Unknown HARNESS_PROVIDER; use fake, gemini, openai or deepseek"
            )
    service = HarnessService(
        llm,
        LocalCommerceTools() if tools is None else tools,
        MockMemory() if memory is None else memory,
        MockRag() if rag is None else rag,
        output_dir=output_dir,
        deadline=deadline or float(os.getenv("HARNESS_DEADLINE_SECONDS", "30")),
    )
    await service.initialize()
    yield service
