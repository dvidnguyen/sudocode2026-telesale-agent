from __future__ import annotations

from time import perf_counter

from AgentHarness.briefs import build_brief
from AgentHarness.graph.context import TurnContext
from AgentHarness.graph.state import HarnessState
from AgentHarness.memory.models import MemoryResult


async def build_call_brief(state: HarnessState, ctx: TurnContext):
    customer = state["customer"]
    cross = ctx.request.config == "full"
    if customer.get("ambiguous"):
        memory = {"facts": {}, "sessions": []}
    else:
        memory = await ctx.deps.memory.read(
            ctx.customer_id, ctx.request.session_id, cross
        )
        if memory.get("error"):
            raise RuntimeError("memory_read_failed")
        memory = MemoryResult.model_validate(memory).model_dump(mode="json")
    # CRM seed_history is allowed input history, not evaluator labels.
    memory = ctx.safe(memory)
    address = memory.get("facts", {}).get("address")
    if address and address.get("source_session_id") != ctx.request.session_id:
        # Address tokens cannot be restored with a different session's ephemeral vault.
        memory["facts"].pop("address", None)
        memory["address_unavailable"] = True
    if not cross:
        customer = {**customer, "sessions": []}
    brief = build_brief(
        customer,
        memory,
        ctx.request.session_id,
        "[CONTACT_PHONE]",
        ctx.request.call_date.isoformat(),
    )
    if memory.get("address_unavailable"):
        brief["stale_warnings"].append(
            "Địa chỉ phiên trước đã che; cần khách cung cấp hoặc xác nhận lại qua biểu mẫu tin cậy."
        )
    if customer.get("ambiguous"):
        brief["suggested_opening"] = (
            "Anh/chị cho em xác nhận tên người đang liên hệ được không ạ?"
        )
    freshness = []
    for p in brief["products_advised"]:
        for name in ("inventory.check", "pricing.get_quote"):
            args = {"sku": p["sku"], "on": ctx.request.call_date.isoformat()}
            if name == "pricing.get_quote":
                args["customer_phone"] = ctx.phone
            result = await ctx.deps.tools.call(name, args)
            freshness.append(ctx.safe({"name": name, "args": args, "result": result}))
            if result.get("error"):
                brief["stale_warnings"].append("Không xác minh được " + name)
            if name == "pricing.get_quote" and result.get("final_price_vnd") != p.get(
                "price_quoted_vnd"
            ):
                brief["stale_warnings"].append(
                    "Giá hoặc khuyến mãi phiên trước đã thay đổi; dùng quote hiện tại."
                )
            if name == "inventory.check" and not result.get("in_stock"):
                brief["stale_warnings"].append(
                    "Sản phẩm trước đây hiện không còn hàng."
                )
            if name == "pricing.get_quote" and not result.get("error"):
                active = {
                    promo["promo_code"] for promo in result.get("applied_promos", [])
                }
                p["promo_still_active"] = (
                    p.get("promo_code") in active if p.get("promo_code") else None
                )
    brief["latency_ms"] = int((perf_counter() - ctx.identified_at) * 1000)
    if ctx.emit:
        await ctx.emit({"event": "brief", "data": brief})
    return {"memory": memory, "call_brief": brief, "tool_calls": freshness}
