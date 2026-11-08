"""Shared fake chat model behaviour for tests that go through `CallAgent.respond_stream`.

`GenericFakeChatModel._stream` yields nothing for a message with tool calls and no content, so a streamed
tool-call reply looks empty. `StreamToolCalls` streams such a message as one chunk carrying
`tool_call_chunks` (what a real provider does), and plain text word by word.
"""

from __future__ import annotations

import json
import re

from langchain_core.messages import AIMessageChunk
from langchain_core.outputs import ChatGenerationChunk


class StreamToolCalls:
    """Mixin for `GenericFakeChatModel` subclasses: stream tool calls and text like a real provider."""

    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        message = self._generate(messages, stop=stop, run_manager=run_manager, **kwargs).generations[0].message
        if message.tool_calls:
            chunks = [{"name": c["name"], "args": json.dumps(c["args"], ensure_ascii=False), "id": c["id"],
                       "index": i, "type": "tool_call_chunk"} for i, c in enumerate(message.tool_calls)]
            yield ChatGenerationChunk(message=AIMessageChunk(content=message.text or "", id=message.id,
                                                             tool_call_chunks=chunks))
            return
        for token in re.split(r"(\s)", message.text or ""):
            if token:
                chunk = ChatGenerationChunk(message=AIMessageChunk(content=token, id=message.id))
                if run_manager:
                    run_manager.on_llm_new_token(token, chunk=chunk)
                yield chunk
