"""Composition root; selects mocks/implementations without coupling core modules."""
import os
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

from core.harness.impl.service import HarnessService
from core.memory.mock.client import MCPMemory
from core.rag.mock.retriever import MockRag
from core.tools.impl.mcp_client import MCPTools

ROOT = Path(__file__).resolve().parents[1]


@asynccontextmanager
async def create_service(provider=None, output_dir="outputs/harness", llm=None, deadline=None):
    load_dotenv(ROOT / ".env", override=False)
    provider = provider or os.getenv("HARNESS_PROVIDER", "fake")
    if llm is None:
        if provider == "gemini":
            from core.llm.impl.gemini import GeminiLLM
            llm = GeminiLLM()
        else:
            from core.llm.mock.fake import FakeLLM
            llm = FakeLLM()
    async with AsyncExitStack() as stack:
        tools = await stack.enter_async_context(MCPTools("core.tools.impl.server"))
        memory_tools = await stack.enter_async_context(MCPTools("core.memory.mock.server"))
        service = HarnessService(llm, tools, MCPMemory(memory_tools), MockRag(), output_dir=output_dir, deadline=deadline or float(os.getenv("HARNESS_DEADLINE_SECONDS", "30")))
        await service.initialize()
        yield service
