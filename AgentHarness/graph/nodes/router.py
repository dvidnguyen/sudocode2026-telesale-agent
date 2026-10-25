"""Cheap deterministic classification; no model call or prompt construction."""

import re

from AgentHarness.graph.context import TurnContext
from AgentHarness.graph.state import HarnessState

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
    if ctx.session.proposal and re.search(
        r"\b(?:đồng ý|đúng rồi|xác nhận|ok|ừ|vâng)\b", state["text"], re.I
    ):
        return {"route": "order"}
    return {
        "route": next(
            (
                name
                for name, pattern in RULES
                if re.search(pattern, state["text"], re.I)
            ),
            "unknown",
        )
    }
