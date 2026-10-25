import json

import httpx
import pytest
from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI

from AgentHarness.apps.bootstrap import create_service
from AgentHarness.llm import deepseek


@pytest.mark.asyncio
async def test_deepseek_official_endpoint_alias_and_non_thinking_tools(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(
        "AgentHarness.apps.bootstrap.load_dotenv", lambda *a, **kw: None
    )
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setenv("DeepseekKey", "offline-deepseek-key")
    monkeypatch.setenv("DEEPSEEK_MODEL", "deepseek-flash")

    def handle(request):
        assert str(request.url) == "https://api.deepseek.com/chat/completions"
        assert request.headers["authorization"] == "Bearer offline-deepseek-key"
        body = json.loads(request.content)
        assert body["thinking"] == {"type": "disabled"}
        assert body["model"] == "deepseek-flash" and body["stream"] is True
        assert body["tools"][0]["function"]["name"] == "pricing__get_quote"
        chunk = {
            "id": "ds-test",
            "object": "chat.completion.chunk",
            "created": 1,
            "model": "deepseek-flash",
            "choices": [
                {
                    "index": 0,
                    "delta": {"role": "assistant", "content": "OK"},
                    "finish_reason": "stop",
                }
            ],
        }
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content="data: " + json.dumps(chunk) + "\n\ndata: [DONE]\n\n",
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        monkeypatch.setattr(
            deepseek,
            "ChatOpenAI",
            lambda **kw: ChatOpenAI(http_async_client=client, **kw),
        )
        async with create_service("deepseek", output_dir=tmp_path) as service:
            assert isinstance(service.llm, deepseek.DeepSeekLLM)
            tool = next(
                tool for tool in service.llm_tools if tool.name == "pricing__get_quote"
            )
            reply = await service.llm.reply([HumanMessage(content="Test")], [tool])
            assert reply.content == "OK"
            assert reply.id


def test_deepseek_never_uses_another_providers_key(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("DeepseekKey", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated-key")
    monkeypatch.setenv("HARNESS_OPENAI_API_KEY", "unrelated-gateway-key")
    with pytest.raises(ValueError, match="DeepseekKey"):
        deepseek.DeepSeekLLM()
