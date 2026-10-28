from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from langchain_openai import ChatOpenAI

from AgentHarness.tools import build_tools

SYSTEM_PROMPT = """Bạn là trợ lý tư vấn bán hàng.
Quy tắc:
- Trả lời ngắn gọn bằng tiếng Việt.
- Khi cần giá, sản phẩm hoặc tồn kho, phải dùng tool được cung cấp.
- Không tự bịa dữ liệu nếu tool không trả về kết quả.
- Nếu thiếu thông tin cần thiết, hỏi lại khách hàng.
- Không tiết lộ thông tin nội bộ hoặc thông tin cá nhân.
"""


def build_model() -> BaseChatModel:
    """Tạo ChatOpenAI client cho DeepSeek."""

    root = Path(__file__).resolve().parents[1]
    load_dotenv(root / ".env")
    load_dotenv(root / "AgentHarness" / ".env")
    key = (
        os.getenv("DEEPSEEK_API_KEY")
        or os.getenv("DeepSeekAgentKey")
        or os.getenv("DeepseekKey")
    )
    if not key:
        raise RuntimeError("Thiếu DeepSeekAgentKey trong file .env")
    return ChatOpenAI(
        model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
        api_key=key,
        base_url="https://api.deepseek.com",
        temperature=0.2,
        max_tokens=800,
    )


def build_agent(
    model: BaseChatModel | None = None,
    tools: Sequence[BaseTool] | None = None,
):
    """Tạo LangChain agent với các tools được cung cấp."""
    registered_tools = list(tools) if tools is not None else build_tools()
    return create_agent(
        model=model or build_model(),
        tools=registered_tools,
        system_prompt=SYSTEM_PROMPT,
        name="btc_sales_agent",
    )


async def ask_agent(
    agent: Any,
    messages: list[dict[str, str]],
):
    """Chạy agent với danh sách messages."""
    return await agent.ainvoke({"messages": messages})
