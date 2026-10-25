"""Scripted model for tests and a deterministic demo, never labelled as Gemini."""

import json
import re
from collections import deque
from typing import Any
from uuid import uuid4

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult


class FakeLLM:
    model = "fake-offline"
    parameters = {}

    @property
    def client(self):
        return ScriptedChatModel(engine=self)

    def __init__(self, responses=None):
        self.responses = deque(responses or [])

    async def reply(self, messages, tools):
        if self.responses:
            result = self.responses.popleft()
            if isinstance(result, Exception):
                raise result
            return result
        context = {}
        for message in messages:
            if isinstance(message, SystemMessage):
                try:
                    data = json.loads(message.content)
                    if isinstance(data, dict) and "call_brief" in data:
                        context = data
                except (ValueError, TypeError):
                    pass
        latest = messages[-1]
        if isinstance(latest, ToolMessage):
            result = json.loads(latest.content)
            if result.get("error"):
                return AIMessage(
                    content="Em chưa xử lý được yêu cầu này, anh/chị cho em kiểm tra lại nhé."
                )
            if "final_price_vnd" in result:
                return AIMessage(
                    content=f"Giá hiện tại là {result['final_price_vnd']:,} đồng. Anh/chị muốn em kiểm tra thêm sản phẩm này không?"
                )
            if result.get("items"):
                sku = result["items"][0]["sku"]
                return self.tool("pricing__get_quote", {"sku": sku})
            return AIMessage(
                content="Em đã kiểm tra yêu cầu. Anh/chị cần hỗ trợ thêm điều gì?"
            )
        if not tools:
            return AIMessage(
                content="Em chưa có đủ thông tin để xác nhận. Anh/chị cho em kiểm tra thêm nhé."
            )
        text = next(
            (m.content for m in reversed(messages) if isinstance(m, HumanMessage)), ""
        )
        sku = re.search(r"SKU-[A-Z0-9-]+", text, re.I)
        if sku:
            return self.tool("pricing__get_quote", {"sku": sku[0].upper()})
        if "máy lọc" in text.lower():
            return self.tool(
                "catalog__search", {"category": "gia-dung/may-loc-khong-khi"}
            )
        brief = context.get("call_brief", {})
        products = brief.get("products_advised", [])
        if brief.get("is_returning") and products:
            sku = products[-1]["sku"]
            quote = next(
                (
                    e["result"]
                    for e in context.get("freshness", [])
                    if e["name"] == "pricing.get_quote"
                    and e["args"].get("sku") == sku
                    and not e["result"].get("error")
                ),
                None,
            )
            if quote:
                greeting = (
                    "Em chào "
                    + brief.get("honorific", "anh/chị")
                    + " "
                    + (brief.get("customer_name") or "")
                )
                return AIMessage(
                    content=f"{greeting}, mình đang trao đổi về {sku}. Giá kiểm tra lại là {quote['final_price_vnd']:,} đồng. Mình muốn tiếp tục phần nào ạ?"
                )
            return self.tool("pricing__get_quote", {"sku": sku})
        return AIMessage(
            content="Em là trợ lý ảo của shop. Anh/chị đang cần hỗ trợ sản phẩm nào?"
        )

    @staticmethod
    def tool(name, args):
        return AIMessage(
            content="", tool_calls=[{"id": str(uuid4()), "name": name, "args": args}]
        )


class ScriptedChatModel(BaseChatModel):
    engine: Any

    @property
    def _llm_type(self):
        return "harness-scripted-offline"

    def bind_tools(self, tools, **kwargs):
        return self.bind(tools=tools, **kwargs)

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        raise NotImplementedError("Harness uses async model invocation")

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        reply = await self.engine.reply(messages, kwargs.get("tools", []))
        return ChatResult(generations=[ChatGeneration(message=reply)])
