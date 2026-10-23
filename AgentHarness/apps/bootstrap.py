"""Composition root; selects mocks/implementations without coupling core modules."""
import os
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

from AgentHarness.core.harness.impl.service import HarnessService
from AgentHarness.core.memory.mock.client import MCPMemory
from AgentHarness.core.rag.mock.retriever import MockRag
from AgentHarness.core.tools.impl.mcp_client import MCPTools

ROOT = Path(__file__).resolve().parents[2]


@asynccontextmanager
async def create_service(provider=None, output_dir="outputs/harness", llm=None, deadline=None):
    load_dotenv(ROOT / "AgentHarness/.env", override=False)
    load_dotenv(ROOT / ".env", override=False)
    provider = provider or os.getenv("HARNESS_PROVIDER", "fake")
    if llm is None:
        if provider == "gemini":
            from AgentHarness.core.llm.impl.gemini import GeminiLLM
            llm = GeminiLLM()
        elif provider == "openai":
            from AgentHarness.core.llm.impl.openai_compatible import OpenAICompatibleLLM
            llm = OpenAICompatibleLLM()
        elif provider == "fake":
            from AgentHarness.core.llm.mock.fake import FakeLLM
            llm = FakeLLM()
        else:
            raise ValueError("Unknown HARNESS_PROVIDER; use fake, gemini or openai")
    async with AsyncExitStack() as stack:
        tools = await stack.enter_async_context(MCPTools("AgentHarness.core.tools.impl.server"))
        memory_tools = await stack.enter_async_context(MCPTools("AgentHarness.core.memory.mock.server"))
        service = HarnessService(llm, tools, MCPMemory(memory_tools), MockRag(), output_dir=output_dir, deadline=deadline or float(os.getenv("HARNESS_DEADLINE_SECONDS", "30")))
        await service.initialize()
        yield service
