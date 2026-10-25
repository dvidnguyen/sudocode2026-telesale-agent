"""One model rewrite, with no tools or business side effects."""

import json

from langchain_core.messages import SystemMessage

from AgentHarness.graph.context import TurnContext
from AgentHarness.graph.prompts import SYSTEM_PROMPT
from AgentHarness.graph.state import HarnessState
from AgentHarness.graph.utils import text_content
from AgentHarness.guardrails import redact


async def repair_answer(state: HarnessState, ctx: TurnContext):
    instruction = {
        "draft": state["draft"],
        "verdict": state["verdicts"][-1],
        "evidence": state["tool_calls"],
        "rag": state["rag"],
    }
    reply = await ctx.deps.model.ainvoke(
        [
            SystemMessage(content=SYSTEM_PROMPT),
            *state["messages"][-17:],
            SystemMessage(
                content="Sửa câu trả lời, bỏ claim không có evidence và PII. Không gọi tool.\n"
                + json.dumps(instruction, ensure_ascii=False)
            ),
        ]
    )
    raw = text_content(reply.content)
    return {"draft": ctx.safe(raw), "draft_had_pii": redact(raw) != raw, "repairs": 1}
