"""Policy retrieval (RAG) for the agent prompt.

- `Retriever`: async `search(query) -> list[Doc]`; `None` in the graph = RAG off.
- `QdrantRetriever`: wraps a sync `core.rag_*` retriever (BGE-M3 + Qdrant), loaded on first search.
- `docs_block`: "Tài liệu" section; internal chunks are withheld, `RESTRICTED` chunks are rewritten without their
  internal numbers, superseded ones are labelled.
"""

from __future__ import annotations

import asyncio
import re
import importlib
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from typing_extensions import TypedDict

log = logging.getLogger(__name__)

RETRIEVERS = {  # --rag name → (module, class)
    "sparse_colbert": ("core.rag_sparse_colbert.impl.retriever", "SparseColBERT"),
    "hybrid_colbert": ("core.rag_hybric_colbert.impl.retriever", "HybridColBERT"),
}
MIN_WORDS = 4  # shorter customer turns ("alo em", "ừ") are not searched
INTERNAL = "NOI-BO"  # source_file marker: internal document, never shown
SUPERSEDED = "HET-HIEU-LUC"  # source_file marker: old policy version (kept in the index for "chính sách cũ" questions)
OLD_POLICY_RX = re.compile(r"chính sách cũ|hồi trước|trước đây|lúc trước|năm ngoái|trên web|đọc (trên|ở) (web|mạng)|lần trước", re.I)
MAX_DOCS_KEPT = 6  # docs carried from earlier turns of the call (follow-up questions stay on topic)
SUPERSEDED = "HET-HIEU-LUC"  # source_file marker: old policy version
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
        superseded policy versions only when the customer refers to an old policy, and behind current ones.
        Fetching more than `top_k` first stops an internal or old chunk from taking a slot (3 of 8 did)."""
        self.warm_up()
        rows = self._impl.retrieve(query, top_k=max(8, self.top_k * 3))
        current = [r for r in rows if INTERNAL not in (r.get("source_file") or "") and SUPERSEDED not in (r.get("source_file") or "")]
        old = [r for r in rows if SUPERSEDED in (r.get("source_file") or "")] if OLD_POLICY_RX.search(query) else []
        return (current + old)[: self.top_k]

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


def wants_docs(text: str) -> bool:
    """Customer turn long enough to be a question worth searching."""
    return len(text.split()) >= MIN_WORDS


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
