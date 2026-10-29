"""Vòng lặp harness: agent ↔ tools.

    START → agent ─(có tool_calls)→ tools → agent ... ─(không còn tool_calls)→ END

Bản tối thiểu: chưa có normalize, PII, nhận diện khách, Call Brief, guardrail.
`model`, `tools`, `checkpointer` truyền từ ngoài vào được, nên test dùng model giả + InMemorySaver.
"""

from __future__ import annotations

from collections.abc import Sequence

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import SystemMessage
from langchain_core.tools import BaseTool
from langchain_openai import ChatOpenAI
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.types import Checkpointer

from config.env import load_env_file, optional_env, required_env
from config.llm_config import get_provider_config
from core.loop.memory import LoopContext
from core.loop.tools import build_tools

SYSTEM_PROMPT = """Bạn là nhân viên tư vấn bán hàng qua điện thoại, xưng "em".
- Trả lời ngắn gọn bằng tiếng Việt.
- Giá, khuyến mãi, tồn kho, sản phẩm phải lấy từ tool; tool không trả về thì nói chưa có thông tin, không tự bịa.
- Không tiết lộ thông tin nội bộ hoặc thông tin cá nhân của khách khác.
"""


def build_model() -> BaseChatModel:
    """DeepSeek qua API tương thích OpenAI, cấu hình như simulator (`DEEPSEEK_*` trong .env)."""
    load_env_file()
    cfg = get_provider_config("deepseek")
    return ChatOpenAI(
        model=cfg.model,
        api_key=required_env(cfg.api_key_env),
        base_url=optional_env("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        temperature=cfg.temperature,
        max_tokens=cfg.max_output_tokens,
    )


def build_graph(
    model: BaseChatModel | None = None,
    tools: Sequence[BaseTool] | None = None,
    checkpointer: Checkpointer = None,
):
    tools = list(tools) if tools is not None else build_tools()
    llm = (model or build_model()).bind_tools(tools)

    async def agent(state: MessagesState) -> dict:
        reply = await llm.ainvoke([SystemMessage(SYSTEM_PROMPT), *state["messages"]])
        return {"messages": [reply]}

    builder = StateGraph(MessagesState, context_schema=LoopContext)
    builder.add_node("agent", agent)
    builder.add_node("tools", ToolNode(tools))
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "agent")
    return builder.compile(checkpointer=checkpointer)
