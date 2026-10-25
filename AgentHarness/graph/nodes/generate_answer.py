"""Model boundary inside create_agent: limits, telemetry and PII sanitization."""

from time import perf_counter

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage

from AgentHarness.graph.observability import timed_stage
from AgentHarness.graph.utils import text_content
from AgentHarness.guardrails import FALLBACK, redact
from AgentHarness.tools.capabilities import allowed_tools


class FirstTokenTiming(BaseCallbackHandler):
    def __init__(self, ctx):
        self.ctx, self.started = ctx, perf_counter()

    def on_llm_new_token(self, token, **kwargs):
        if token and self.ctx.provider_first_token_ms is None:
            self.ctx.provider_first_token_ms = int(
                (perf_counter() - self.started) * 1000
            )


async def generate_answer(request, handler):
    ctx = request.runtime.context.turn
    allowed = allowed_tools(request.runtime.context.state["route"])
    request = request.override(
        tools=[
            tool for tool in request.tools if tool.name.replace("__", ".") in allowed
        ]
    )
    limited = ctx.tool_rounds >= ctx.deps.max_rounds
    if limited:
        request = request.override(tools=[])
    ctx.model_calls += 1
    async with timed_stage(ctx, "generate_answer"):
        response = await handler(request)
    cleaned = []
    for message in response.result:
        if not isinstance(message, AIMessage):
            cleaned.append(message)
            continue
        raw = text_content(message.content)
        ctx.draft_had_pii |= redact(raw) != raw
        # model_copy retains IDs, usage, provider fields and structured content.
        safe = message.model_copy(
            update={
                "content": ctx.safe(message.content),
                "tool_calls": ctx.safe(message.tool_calls),
            }
        )
        if safe.tool_calls and limited:
            ctx.agent_errors.append("tool_round_limit")
            safe = safe.model_copy(
                update={"content": FALLBACK, "tool_calls": [], "additional_kwargs": {}}
            )
        elif safe.tool_calls:
            ctx.tool_rounds += 1
        cleaned.append(safe)
    return type(response)(
        result=cleaned, structured_response=response.structured_response
    )
