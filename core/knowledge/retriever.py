"""Policy retrieval (RAG) for the agent prompt.

- `Retriever`: async `search(query) -> list[Doc]`; `None` in the graph = RAG off.
- `QdrantRetriever`: wraps a sync `core.rag_*` retriever (BGE-M3 + Qdrant), loaded on first search.
- `search_query`: what the retrieve node searches for: the customer's turn, with the previous customer turn in
  front when this one leans on it ("thế còn cái kia thì sao em"). Greetings and bare acknowledgements are skipped.
- `policy_search_tool`: `policy__search`, the agent's own way to fetch more docs mid-turn (two-part questions,
  a follow-up the pre-retrieval missed). Same retriever, same `docs_block` masking.
- `docs_block`: "Tài liệu" section; internal chunks are withheld, `RESTRICTED` chunks are rewritten without their
  internal numbers, superseded ones are labelled.
"""

from __future__ import annotations

import asyncio
import logging
import re
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Annotated, NotRequired, Protocol

from langchain_core.messages import BaseMessage, HumanMessage
from langchain_core.tools import BaseTool, tool
from typing_extensions import TypedDict

from config.env import optional_env
from core.knowledge.contracts import RETRIEVERS as RETRIEVERS, SearchBackend
from core.agent.prompts import CLOSING_CUE

log = logging.getLogger(__name__)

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
    rewritten: NotRequired[bool]
    superseded: NotRequired[bool]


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


async def raw_candidates(retriever, query: str, k: int):
    """Support earlier plugins exposing only a synchronous implementation."""
    if callable(getattr(retriever, "raw", None)):
        return await retriever.raw(query, k)
    impl = getattr(retriever, "_impl", None)
    return await asyncio.to_thread(impl.retrieve, query, k) if hasattr(impl, "retrieve") else []


class QdrantRetriever:
    """`core.rag_*` retriever behind `Retriever`. Error or timeout → no docs."""

    def __init__(
        self,
        factory: Callable[[], SearchBackend],
        top_k: int = 5,
        timeout_s: float = 5.0,
        meta_of: Callable[[], dict[str, dict]] | None = None,
    ):
        self._factory, self.top_k, self.timeout_s, self.meta_of = factory, top_k, timeout_s, meta_of
        self._impl = None
        self._lock = threading.RLock()
        self.last_ms = 0  # duration of the last search, for traces
        self.last_withheld: list[dict] = []  # internal chunks the last search matched and did not return: {chunk_id, rank}

    @classmethod
    def named(cls, name: str, **kwargs) -> QdrantRetriever:
        from adapters.factory import rag
        if name not in RETRIEVERS:
            raise KeyError(name)
        return cls(lambda: rag(name), **kwargs)

    async def raw(self, query: str, k: int) -> list[dict]:
        def run():
            with self._lock:
                self.warm_up()
                return self._impl.retrieve(query, k)
        return await asyncio.to_thread(run)

    async def reindex(self):
        from core.knowledge.chunk_meta.chunks import load_chunks
        def run():
            with self._lock:
                self.warm_up()
                load_chunks.cache_clear()
                return self._impl.reindex(list(load_chunks()))
        return await asyncio.to_thread(run)

    def warm_up(self) -> None:
        """Load the model and Qdrant client now (seconds) and run one query (first one is ~1s)."""
        with self._lock:
            if self._impl is None:
                self._impl = self._factory()
                if not getattr(self._impl, "remote", False):
                    self._impl.retrieve("warm up", top_k=1)

    def _search(self, query: str, withheld: list[dict] | None = None) -> list[dict]:
        """Top `top_k` chunks the agent can use: hidden/internal notes never, superseded versions only when the customer
        refers to an old policy or names an order date; chunks under `MIN_SCORE` never. Optional `meta_of` (kb_chunk_meta)
        overrides filename status (`an`, `noi_bo`, `het_hieu_luc`) and chunk `rewrite_text`. Ids (never text) of the
        internal chunks that matched go to `withheld`, with the position they had among the usable ones."""
        with self._lock:
            self.warm_up()
            rows = self._impl.retrieve(query, top_k=max(8, self.top_k * 3))
        rows = [r for r in rows if r.get("maxsim_score") is None or float(r["maxsim_score"]) >= MIN_SCORE]
        meta = self.meta_of() if self.meta_of is not None else {}
        old_wanted = OLD_POLICY_RX.search(query) or ORDER_DATE_RX.search(query)
        current: list[dict] = []
        old: list[dict] = []
        for r in rows:
            cid = str(r.get("chunk_id") or "")
            source = r.get("source_file") or ""
            m = meta.get(cid) if isinstance(meta, dict) else None
            status = m.get("status") if isinstance(m, dict) else None
            if status == "an":
                continue
            is_internal = (status == "noi_bo") if status else (INTERNAL in source)
            if is_internal:
                if withheld is not None and len(current) < self.top_k:
                    withheld.append({"chunk_id": cid, "rank": len(current) + len(withheld)})
                continue
            is_superseded = (status == "het_hieu_luc") if status else (SUPERSEDED in source)
            row = dict(r)
            if isinstance(m, dict) and m.get("rewrite_text"):
                row["text"] = m["rewrite_text"]
                row["_rewritten"] = True
            if is_superseded:
                if old_wanted:
                    row["_superseded"] = True
                    old.append(row)
            else:
                current.append(row)
        if not old:
            return current[: self.top_k]
        # One slot for the best old chunk, behind the current ones: "đơn tạo 28/09, đổi trả 09/10" needs the old
        # 14-day rule itself, and the changelog line "14 → 7 ngày" alone was not enough for the model (Q43).
        return current[: self.top_k - 1] + old[:1]

    async def search(self, query: str) -> list[Doc]:
        start = time.perf_counter()
        withheld: list[dict] = []
        try:
            rows = await asyncio.wait_for(asyncio.to_thread(self._search, query, withheld), self.timeout_s)
        except Exception as exc:  # Qdrant down, model error, timeout
            log.warning("policy retrieval failed: %s", type(exc).__name__)
            rows = []
        self.last_ms = round((time.perf_counter() - start) * 1000)
        self.last_withheld = withheld
        docs: list[Doc] = []
        for r in rows:
            doc = Doc(chunk_id=r.get("chunk_id") or "", source_file=r.get("source_file") or "",
                      title=r.get("title") or "", text=r.get("text") or "",
                      score=round(float(r.get("maxsim_score") or r.get("score") or 0.0), 3))
            if r.get("_rewritten"):
                doc["rewritten"] = True
            if r.get("_superseded"):
                doc["superseded"] = True
            docs.append(doc)
        return docs


def customer_turns(messages: Sequence[BaseMessage]) -> list[str]:
    return [m.text.strip() for m in messages if isinstance(m, HumanMessage)]


# A turn that is only a greeting, an acknowledgement, thanks or a goodbye asks nothing: no search (the docs of
# earlier turns stay in the state). Every word of the turn must be one of these.
SMALL_TALK_RX = re.compile(r"(?:(?:alo|hello|hi|xin chào|chào|dạ|vâng|ừ|ừa|ờ|ok|oke|okie|okii+|thanks|thank you|cảm ơn|cám ơn|"
                           r"tạm biệt|bye|được rồi|được|đúng rồi|rồi|thôi|nha|nhé|nghe|ạ|á|à|đó|luôn|em ơi|em|anh|chị|shop|"
                           r"bạn|nhiều|nè)\b[\s,.!?]*)+", re.I)


def small_talk(text: str) -> bool:
    return bool(SMALL_TALK_RX.fullmatch(text.strip()))


def search_query(messages: Sequence[BaseMessage]) -> str:
    """Query of the retrieve node for the last customer turn; "" = nothing to search (closing turn).

    The turn alone when it carries its topic; the previous customer turn in front when it leans on it (see
    `FOLLOW_UP_RX` / `SHORT_TURN`): "thế còn cái kia thì sao em" after "AirPure X bảo hành mấy năm" searches both.
    Docs of earlier turns stay in the state anyway (`MAX_DOCS_KEPT`); this is about finding the right new ones.
    """
    turns = customer_turns(messages)
    current = turns[-1] if turns else ""
    if not current or current == CLOSING_CUE or small_talk(current):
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
        elif d.get("rewritten"):
            lines.append(f"- [{d['chunk_id']}] {d['title']}. {d['text']}")
        elif d["chunk_id"] in RESTRICTED:
            lines.append(f"- [{d['chunk_id']}] {d['title']}. {RESTRICTED[d['chunk_id']]}")
        elif d.get("superseded") or SUPERSEDED in d["source_file"]:
            lines.append(f"- [{d['chunk_id']}] BẢN CŨ ĐÃ HẾT HIỆU LỰC, chỉ áp dụng cho đơn tạo trước ngày "
                         f"bản mới có hiệu lực (xem changelog): {d['title']}. {d['text']}")
        else:
            lines.append(f"- [{d['chunk_id']}] {d['title']}. {d['text']}")
    lines.append("- Câu hỏi chính sách không có trong tài liệu trên thì nói \"hiện em chưa có thông tin về…\" (PB-05).")
    return "\n".join(lines)
