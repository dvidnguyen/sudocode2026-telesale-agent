from __future__ import annotations

import json

from langchain_core.tools import StructuredTool

POLICIES = [
    {
        "id": "policy-cod",
        "keywords": ("cod", "thanh toán", "tiền mặt"),
        "text": "Shop hỗ trợ thanh toán COD khi nhận hàng trong phạm vi áp dụng.",
        "source": "mock-policy/cod.md",
    },
    {
        "id": "policy-return",
        "keywords": ("đổi trả", "đổi hàng", "trả hàng"),
        "text": "Khách có thể yêu cầu đổi trả theo điều kiện và thời hạn của sản phẩm.",
        "source": "mock-policy/return.md",
    },
    {
        "id": "policy-warranty",
        "keywords": ("bảo hành", "hỏng", "lỗi"),
        "text": "Sản phẩm được hỗ trợ bảo hành theo chính sách của từng nhóm hàng.",
        "source": "mock-policy/warranty.md",
    },
]


def retrieve(query: str) -> list[dict]:
    """Tìm các policy mock khớp với query."""

    query = query.lower()
    matches = [
        {
            "id": policy["id"],
            "text": policy["text"],
            "source": policy["source"],
        }
        for policy in POLICIES
        if any(keyword in query for keyword in policy["keywords"])
    ]
    return matches[:3]


def build_rag_tool() -> StructuredTool:
    """Tạo LangChain tool cho RAG mock."""

    def invoke(query: str) -> str:
        return json.dumps(retrieve(query), ensure_ascii=False)

    async def rag_retrieve(query: str) -> str:
        return invoke(query)

    return StructuredTool.from_function(
        func=invoke,
        coroutine=rag_retrieve,
        name="rag_retrieve",
        description="Tra cứu policy mock về COD, đổi trả và bảo hành.",
    )
