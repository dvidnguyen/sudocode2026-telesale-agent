"""Shared preflight streaming for native LangChain provider configurations."""

from time import perf_counter

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import message_chunk_to_message


class NativeChatProvider:
    client: BaseChatModel
    model: str
    parameters: dict

    async def reply(self, messages, tools):
        """CLI preflight only; create_agent uses the native client directly."""
        model = self.client.bind_tools(tools) if tools else self.client
        started, first, aggregate = perf_counter(), None, None
        async for chunk in model.astream(messages):
            if first is None and chunk.content:
                first = int((perf_counter() - started) * 1000)
            aggregate = chunk if aggregate is None else aggregate + chunk
        if aggregate is None:
            raise RuntimeError("empty_provider_response")
        result = message_chunk_to_message(aggregate)
        result.response_metadata["provider_first_token_ms"] = first
        return result
