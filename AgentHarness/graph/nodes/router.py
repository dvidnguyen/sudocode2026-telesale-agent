"""Cheap deterministic classification; no model call or prompt construction."""

import re

from AgentHarness.graph.context import TurnContext
from AgentHarness.graph.state import HarnessState
from AgentHarness.tools.policy import confirms_order

RULES = (
    ("handoff", r"thuốc|y tế|tiểu đường|dược sĩ|người thật|gặp nhân viên"),
    ("after_sales", r"đổi size|đổi hàng|trả hàng|đơn hàng|mã đơn"),
    ("order", r"lên đơn|đặt hàng|chốt|đồng ý mua|mua máy|mua sản phẩm"),
    ("callback", r"gọi lại|hỏi chồng|hỏi người nhà"),
    ("policy", r"chính sách|đổi trả|bảo hành|ship|cod"),
    ("pricing", r"giá|khuyến mãi|giảm|còn hàng"),
    ("consult", r"máy|giày|sản phẩm"),
)


async def router(state: HarnessState, ctx: TurnContext):
    route = next(
        (name for name, pattern in RULES if re.search(pattern, state["text"], re.I)),
        "unknown",
    )
    if route != "handoff" and ctx.session.proposal and confirms_order(state["text"]):
        route = "order"
    return {"route": route}
