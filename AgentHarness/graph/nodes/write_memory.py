from __future__ import annotations

import re

from langchain_core.messages import AIMessage

from AgentHarness.graph.context import TurnContext
from AgentHarness.graph.state import HarnessState
from AgentHarness.graph.utils import conversation
from AgentHarness.guardrails import extract_claims
from AgentHarness.memory.models import MemoryWrite, MemoryWriteResult


def infer_customer_facts(text: str) -> dict:
    facts = {}
    area = re.search(r"(\d+)\s*(?:m2|m²|mét vuông)", text, re.I)
    if area:
        facts["room_area_m2"] = int(area[1])
    budget = re.search(r"ngân sách[^\d]{0,20}(\d{5,})", text, re.I)
    if budget:
        facts["budget_vnd"] = int(budget[1])
    if re.search(r"(?:có|nhà.*có)\s*(?:bé nhỏ|trẻ nhỏ|con nhỏ)", text, re.I):
        facts["has_children"] = True
    if re.search(r"hỏi (?:chồng|ông xã|vợ|người nhà)", text, re.I):
        facts["blocker"] = "cần hỏi người nhà"
    for key, pattern in (
        ("size", r"size\s*(\d{2}|[SMLX]{1,4})\b"),
        ("address", r"địa chỉ\s*(\[PII_\d+\])"),
    ):
        m = re.search(pattern, text, re.I)
        if m:
            facts[key] = m[1]
    return facts


async def write_memory(state: HarnessState, ctx: TurnContext):
    writes = []
    old = state.get("memory", {}).get("facts", {})
    customer_facts = infer_customer_facts(state["text"])
    facts = [(k, v, "customer") for k, v in customer_facts.items()]
    for call in state["tool_calls"]:
        result = call["result"]
        if result.get("error"):
            continue
        if call["name"] == "pricing.get_quote":
            quoted = any(
                c["field"] == "price_vnd"
                and c["value"] == result.get("final_price_vnd")
                for c in extract_claims(state["answer"])
            )
            if not quoted:
                continue
            facts += [
                ("product_advised", result.get("sku"), "tool"),
                ("price_quoted_vnd", result.get("final_price_vnd"), "tool"),
            ]
            promos = result.get("applied_promos", [])
            if promos:
                facts.append(("promo_code", promos[0]["promo_code"], "tool"))
        if call["name"] == "order.create" and result.get("order_id"):
            facts.append(("order_id", result["order_id"], "tool"))
    for key, value, kind in facts:
        if value is None:
            continue
        writes.append(
            {
                "key": key,
                "value": value,
                "op": "supersede" if key in old else "set",
                "source": f"{ctx.request.call}#turn{ctx.session.turn}",
                "source_session_id": ctx.request.session_id,
                "source_kind": kind,
                "customer_id": ctx.customer_id,
                "on": ctx.request.call_date.isoformat(),
                "layer": "working",
            }
        )
    writes = [
        MemoryWrite.model_validate(write).model_dump(mode="json") for write in writes
    ]
    approved = AIMessage(content=state["answer"], id=ctx.request.request_id + ":answer")
    history = conversation(state["messages"]) + [
        {"role": "assistant", "content": state["answer"]}
    ]
    if not state["customer"].get("ambiguous") and ctx.customer_id != "unresolved":
        result = await ctx.deps.memory.write(
            ctx.customer_id,
            ctx.request.session_id,
            ctx.safe(writes),
            history,
            metadata={
                "on": ctx.request.call_date.isoformat(),
                "channel": ctx.request.channel,
                "request_id": ctx.request.request_id,
            },
        )
        if result.get("error"):
            raise RuntimeError("memory_write_failed")
        MemoryWriteResult.model_validate(result)
    return {"writes": ctx.safe(writes), "messages": [approved]}
