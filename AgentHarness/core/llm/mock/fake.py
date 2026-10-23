"""Scripted model for tests and a deterministic demo, never labelled as Gemini."""
import json
import re
from collections import deque
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage


class FakeLLM:
    model = "fake-offline"
    parameters = {}

    def __init__(self, responses=None):
        self.responses = deque(responses or [])

    async def reply(self, messages, tools):
        if self.responses:
            result = self.responses.popleft()
            if isinstance(result, Exception):
                raise result
            return result
        if not tools:
            return AIMessage(content="Em chưa có đủ thông tin để xác nhận. Anh/chị cho em kiểm tra thêm nhé.")
        latest = messages[-1]
        if isinstance(latest, ToolMessage):
            result = json.loads(latest.content)
            if result.get("error"):
                return AIMessage(content="Em chưa xử lý được yêu cầu này, anh/chị cho em kiểm tra lại nhé.")
            if "final_price_vnd" in result:
                return AIMessage(content=f"Giá hiện tại là {result['final_price_vnd']:,} đồng. Anh/chị muốn em kiểm tra thêm sản phẩm này không?")
            if result.get("items"):
                sku = result["items"][0]["sku"]
                return self.tool("pricing__get_quote", {"sku": sku})
            return AIMessage(content="Em đã kiểm tra yêu cầu. Anh/chị cần hỗ trợ thêm điều gì?")
        text = next((m.content for m in reversed(messages) if isinstance(m, HumanMessage)), "")
        sku = re.search(r"SKU-[A-Z0-9-]+", text, re.I)
        if sku:
            return self.tool("pricing__get_quote", {"sku": sku[0].upper()})
        if "máy lọc" in text.lower():
            return self.tool("catalog__search", {"category": "gia-dung/may-loc-khong-khi"})
        return AIMessage(content="Em là trợ lý ảo của shop. Anh/chị đang cần hỗ trợ sản phẩm nào?")

    @staticmethod
    def tool(name, args):
        return AIMessage(content="", tool_calls=[{"id": str(uuid4()), "name": name, "args": args}])
