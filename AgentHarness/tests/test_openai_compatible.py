import json

import httpx
import pytest
from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI

from AgentHarness.llm import openai_compatible


@pytest.mark.asyncio
@pytest.mark.parametrize("with_tools", [False, True])
async def test_gateway_request_and_streamed_tool_calls(monkeypatch, with_tools):
    monkeypatch.setenv("HARNESS_OPENAI_API_KEY", "offline-test-token")
    monkeypatch.setenv("HARNESS_OPENAI_BASE_URL", "https://gateway.test/v1")
    monkeypatch.setenv("HARNESS_OPENAI_MODEL", "provider/custom-model")
    captured = []

    def handle(request):
        assert request.url.path == "/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer offline-test-token"
        body = json.loads(request.content)
        captured.append(body)
        assert body["model"] == "provider/custom-model" and body["stream"] is True
        assert "stream_options" not in body
        delta = {"role": "assistant", "content": "OK"}
        if with_tools:
            assert body["tools"][0]["function"]["name"] == "pricing__get_quote"
            delta = {
                "role": "assistant",
                "tool_calls": [
                    {
                        "index": 0,
                        "id": "call-test",
                        "type": "function",
                        "function": {
                            "name": "pricing__get_quote",
                            "arguments": '{"sku":"SKU-AP-X"}',
                        },
                    }
                ],
            }
        chunks = [
            {
                "id": "chat-test",
                "object": "chat.completion.chunk",
                "created": 1,
                "model": "provider/custom-model",
                "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
            },
            {
                "id": "chat-test",
                "object": "chat.completion.chunk",
                "created": 1,
                "model": "provider/custom-model",
                "choices": [
                    {
                        "index": 0,
                        "delta": {},
                        "finish_reason": "tool_calls" if with_tools else "stop",
                    }
                ],
            },
        ]
        data = (
            "".join("data: " + json.dumps(c) + "\n\n" for c in chunks)
            + "data: [DONE]\n\n"
        )
        return httpx.Response(
            200, headers={"content-type": "text/event-stream"}, content=data
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:

        def factory(**kwargs):
            return ChatOpenAI(http_async_client=client, **kwargs)

        monkeypatch.setattr(openai_compatible, "ChatOpenAI", factory)
        llm = openai_compatible.OpenAICompatibleLLM()
        tools = (
            [
                {
                    "name": "pricing__get_quote",
                    "description": "Pricing",
                    "parameters": {
                        "type": "object",
                        "properties": {"sku": {"type": "string"}},
                        "required": ["sku"],
                    },
                }
            ]
            if with_tools
            else []
        )
        result = await llm.reply([HumanMessage(content="Hello")], tools)
        if with_tools:
            assert result.tool_calls[0]["args"] == {"sku": "SKU-AP-X"}
            assert result.tool_calls[0]["name"] == "pricing__get_quote"
        else:
            assert result.content == "OK"
            assert result.response_metadata["provider_first_token_ms"] is not None
        assert len(captured) == 1


def test_gateway_does_not_reuse_simulator_key(monkeypatch):
    monkeypatch.delenv("HARNESS_OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "simulator-token")
    with pytest.raises(ValueError, match="HARNESS_OPENAI_API_KEY"):
        openai_compatible.OpenAICompatibleLLM()
