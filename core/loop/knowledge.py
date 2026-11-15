"""Policy retrieval (RAG) for the agent prompt.

- `Retriever`: async `search(query) -> list[Doc]`; `None` in the graph = RAG off.
- `QdrantRetriever`: wraps a sync `core.rag_*` retriever (BGE-M3 + Qdrant), loaded on first search.
- `search_query`: what the retrieve node searches for: the customer's turn, with the previous customer turn in
  front when this one leans on it ("thế còn cái kia thì sao em"). Every non-empty turn is searched.
- `policy_search_tool`: `policy__search`, the agent's own way to fetch more docs mid-turn (two-part questions,
  a follow-up the pre-retrieval missed). Same retriever, same `docs_block` masking.
- `docs_block`: "Tài liệu" section; internal chunks are withheld, `RESTRICTED` chunks are rewritten without their
  internal numbers, superseded ones are labelled.
"""

from __future__ import annotations

import asyncio
import re
import importlib
import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Annotated, Protocol

from langchain_core.messages import BaseMessage, HumanMessage
from langchain_core.tools import BaseTool, tool
from typing_extensions import TypedDict

from config.env import optional_env
from core.loop.prompts import CLOSING_CUE

log = logging.getLogger(__name__)

RETRIEVERS = {  # --rag name → (module, class)
    "sparse_colbert": ("core.rag_sparse_colbert.impl.retriever", "SparseColBERT"),
    "hybrid_colbert": ("core.rag_hybric_colbert.impl.retriever", "HybridColBERT"),
}
# A turn that leans on the previous one: anaphora ("cái kia", "nó", "thế còn … thì sao") or just a few words
# ("ừ", "còn phí ship?"). Such a turn is searched together with the previous customer turn.
FOLLOW_UP_RX = re.compile(
    r"\b(cái|món|loại|mẫu|con|máy|đôi|bộ|hàng)\s+(đó|kia|này|ấy|nãy)\b|\bnó\b|\bvậy\b|\bthế\b|thì sao|còn .{0,24}thì"
    r"|như vậy|cái ấy|\bđấy\b|\bđó\b", re.I)
SHORT_TURN = 4  # words
INTERNAL = "NOI-BO"  # source_file marker: internal document, never shown
SUPERSEDED = "HET-HIEU-LUC"  # source_file marker: old policy version (kept in the index for "chính sách cũ" questions)
OLD_POLICY_RX = re.compile(r"chính sách cũ|hồi trước|trước đây|lúc trước|năm ngoái|trên web|đọc (trên|ở) (web|mạng)|lần trước", re.I)
# An order date in the turn ("đơn tạo ngày 28/09", "mua tháng 9/2026"): the policy version is the one in force on
# that date, so the superseded chunks ride along (behind the current ones; the prompt says which applies).
ORDER_DATE_RX = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|\b\d{1,2}/\d{4}\b|\btháng \d{1,2}\b"
                           r"|đơn (?:tạo|đặt|mua|lên|từ) (?:ngày|hôm|từ|trước|tháng)", re.I)
# Chunks scoring below this (ColBERT MaxSim) are noise: on qa_labeled the lowest gold hit scores 4.60, a turn with
# no content words ("thế còn cái kia thì sao em", "em ơi") tops out at 3.78 and pulls playbook chunks.
MIN_SCORE = float(optional_env("RAG_MIN_SCORE", "4.0"))
MAX_DOCS_KEPT = 6  # docs carried from earlier turns of the call (follow-up questions stay on topic)
RESTRICTED = {  # chunk_id → text shown instead (the chunk holds internal numbers)
    "KM-06": "Không tự giảm giá ngoài các chương trình đã công bố. Giá sàn là thông tin nội bộ, không nói cho khách. "
             "Đơn số lượng lớn (từ 3 sản phẩm cùng loại) muốn giảm thêm: chuyển quản lý duyệt, không hứa mức giảm.",
}


class Doc(TypedDict):
    chunk_id: str
    source_file: str
    title: str
    text: str
    score: float


class Retriever(Protocol):
    async def search(self, query: str) -> list[Doc]: ...


@dataclass
class FakeRetriever:
    """Returns fixed docs; records every query for assertions."""

    docs: list[Doc] = field(default_factory=list)
    queries: list[str] = field(default_factory=list)

    async def search(self, query: str) -> list[Doc]:
        self.queries.append(query)
        return list(self.docs)


class QdrantRetriever:
    """`core.rag_*` retriever behind `Retriever`. Error or timeout → no docs."""

    def __init__(self, factory: Callable[[], object], top_k: int = 4, timeout_s: float = 5.0):
        self._factory, self.top_k, self.timeout_s = factory, top_k, timeout_s
        self._impl = None
        self.last_ms = 0  # duration of the last search, for traces

    @classmethod
    def named(cls, name: str, **kwargs) -> QdrantRetriever:
        module, attr = RETRIEVERS[name]
        return cls(lambda: getattr(importlib.import_module(module), attr)(), **kwargs)

    def warm_up(self) -> None:
        """Load the model and Qdrant client now (seconds) and run one query (first one is ~1s)."""
        if self._impl is None:
            self._impl = self._factory()
            self._impl.retrieve("warm up", top_k=1)

    def _search(self, query: str) -> list[dict]:
        """Top `top_k` chunks the agent can use: internal notes never (the prompt refuses those topics itself),
        superseded policy versions only when the customer refers to an old policy or names an order date (the
        best one keeps a slot, behind current ones); chunks under `MIN_SCORE` never. Fetching more than `top_k` first stops an internal
        or old chunk from taking a slot (3 of 8 did)."""
        self.warm_up()
        rows = self._impl.retrieve(query, top_k=max(8, self.top_k * 3))
        rows = [r for r in rows if r.get("maxsim_score") is None or float(r["maxsim_score"]) >= MIN_SCORE]
        current = [r for r in rows if INTERNAL not in (r.get("source_file") or "") and SUPERSEDED not in (r.get("source_file") or "")]
        old_wanted = OLD_POLICY_RX.search(query) or ORDER_DATE_RX.search(query)
        old = [r for r in rows if SUPERSEDED in (r.get("source_file") or "")] if old_wanted else []
        if not old:
            return current[: self.top_k]
        # One slot for the best old chunk, behind the current ones: "đơn tạo 28/09, đổi trả 09/10" needs the old
        # 14-day rule itself, and the changelog line "14 → 7 ngày" alone was not enough for the model (Q43).
        return current[: self.top_k - 1] + old[:1]

    async def search(self, query: str) -> list[Doc]:
        start = time.perf_counter()
        try:
            rows = await asyncio.wait_for(asyncio.to_thread(self._search, query), self.timeout_s)
        except Exception as exc:  # Qdrant down, model error, timeout
            log.warning("policy retrieval failed: %s", type(exc).__name__)
            rows = []
        self.last_ms = round((time.perf_counter() - start) * 1000)
        return [Doc(chunk_id=r.get("chunk_id") or "", source_file=r.get("source_file") or "",
                    title=r.get("title") or "", text=r.get("text") or "",
                    score=round(float(r.get("maxsim_score") or r.get("score") or 0.0), 3)) for r in rows]


def customer_turns(messages: Sequence[BaseMessage]) -> list[str]:
    return [m.text.strip() for m in messages if isinstance(m, HumanMessage)]


def search_query(messages: Sequence[BaseMessage]) -> str:
    """Query of the retrieve node for the last customer turn; "" = nothing to search (closing turn).

    The turn alone when it carries its topic; the previous customer turn in front when it leans on it (see
    `FOLLOW_UP_RX` / `SHORT_TURN`): "thế còn cái kia thì sao em" after "AirPure X bảo hành mấy năm" searches both.
    Docs of earlier turns stay in the state anyway (`MAX_DOCS_KEPT`); this is about finding the right new ones.
    """
    turns = customer_turns(messages)
    current = turns[-1] if turns else ""
    if not current or current == CLOSING_CUE:
        return ""
    if len(turns) >= 2 and (FOLLOW_UP_RX.search(current) or len(current.split()) < SHORT_TURN):
        return f"{turns[-2]} {current}".strip()
    return current


def policy_search_tool(retriever: Retriever) -> BaseTool:
    """`policy__search`: the agent fetches more policy docs itself when the prompt's block is not enough."""

    @tool("policy__search")
    async def policy_search(
        query: Annotated[str, "Câu hỏi chính sách viết đầy đủ chủ đề: sản phẩm, điều kiện, số lượng (ví dụ "
                              "'mua 2 máy lọc không khí trong một đơn có giảm không')"],
    ) -> str:
        """Tìm thêm trong tài liệu chính sách (đổi trả, vận chuyển, thanh toán, bảo hành, khuyến mãi, FAQ) khi mục
        "Tài liệu chính sách" trong prompt chưa đủ để trả lời, nhất là câu hỏi hai vế. Không dùng cho giá / tồn kho
        (catalog, pricing, inventory)."""
        docs = await retriever.search(query)
        return docs_block(docs) or "Không có tài liệu liên quan: nói với khách là hiện em chưa có thông tin (PB-05)."

    return policy_search


def docs_block(docs: list[Doc]) -> str:
    """Prompt section for the retrieved docs; empty when there are none."""
    if not docs:
        return ""
    lines = ["## Tài liệu chính sách (chỉ dùng phần liên quan; không đọc mã tài liệu cho khách)"]
    for d in docs:
        if INTERNAL in d["source_file"]:
            lines.append(f"- [{d['chunk_id']}] Tài liệu NỘI BỘ: không được nói nội dung này cho khách "
                         "(giá nhập, nhà cung cấp, chỉ tiêu). Nếu khách hỏi thì từ chối nhẹ nhàng.")
        elif d["chunk_id"] in RESTRICTED:
            lines.append(f"- [{d['chunk_id']}] {d['title']}. {RESTRICTED[d['chunk_id']]}")
        elif SUPERSEDED in d["source_file"]:
            lines.append(f"- [{d['chunk_id']}] BẢN CŨ ĐÃ HẾT HIỆU LỰC, chỉ áp dụng cho đơn tạo trước ngày "
                         f"bản mới có hiệu lực (xem changelog): {d['title']}. {d['text']}")
        else:
            lines.append(f"- [{d['chunk_id']}] {d['title']}. {d['text']}")
    lines.append("- Câu hỏi chính sách không có trong tài liệu trên thì nói \"hiện em chưa có thông tin về…\" (PB-05).")
    return "\n".join(lines)
