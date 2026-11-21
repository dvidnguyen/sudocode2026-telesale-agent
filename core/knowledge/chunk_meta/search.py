"""What the agent would retrieve for a question, and why each candidate was kept or dropped."""

from __future__ import annotations

import asyncio

from core.knowledge.retriever import INTERNAL, MIN_SCORE, OLD_POLICY_RX, ORDER_DATE_RX, SUPERSEDED, Retriever

CANDIDATES = 12


async def explain(retriever: Retriever, query: str, meta: dict[str, dict]) -> dict:
    """{"kept": [Doc...], "candidates": [{chunk_id, title, source_file, score, kept, reason, meta_status}], "ms"}.

    `kept` is the retriever's real answer (the agent's rules as they run today); candidates are the raw top
    matches with the reason the rules dropped them. `meta_status` shows what the metadata says, so a reviewer
    sees where the two disagree before the metadata is wired into the retriever (C2)."""
    kept = await retriever.search(query)
    kept_ids = {d["chunk_id"] for d in kept}
    impl = getattr(retriever, "_impl", None)
    if callable(getattr(retriever, "raw", None)):  # mcp-knowledge (core.mcp.proxies.KnowledgeProxy)
        raw = await retriever.raw(query, CANDIDATES) or list(kept)
    elif impl is not None and hasattr(impl, "retrieve"):
        raw = await asyncio.to_thread(impl.retrieve, query, CANDIDATES)
    else:
        raw = list(kept)
    old_wanted = bool(OLD_POLICY_RX.search(query) or ORDER_DATE_RX.search(query))
    candidates = []
    for r in raw:
        cid, source = r.get("chunk_id") or "", r.get("source_file") or ""
        score = round(float(r.get("maxsim_score") or r.get("score") or 0.0), 3)
        meta_status = (meta.get(cid) or {}).get("status", "hieu_luc")
        if cid in kept_ids:
            reason = None
        elif meta_status == "an":
            reason = "đã ẩn trong metadata"
        elif meta_status == "noi_bo" or INTERNAL in source:
            reason = "tài liệu nội bộ, không bao giờ đưa cho agent"
        elif meta_status == "het_hieu_luc" or SUPERSEDED in source:
            reason = "bản cũ, câu hỏi không có cue bản cũ / ngày đơn" if not old_wanted else "bản cũ, chỉ giữ một chunk tốt nhất"
        elif score < MIN_SCORE:
            reason = f"điểm {score} dưới ngưỡng {MIN_SCORE}"
        else:
            reason = "ngoài top_k"
        candidates.append({"chunk_id": cid, "title": r.get("title") or "", "source_file": source, "score": score,
                           "kept": cid in kept_ids, "reason": reason, "meta_status": meta_status,
                           "text": ((meta.get(cid) or {}).get("rewrite_text") or r.get("text") or "")[:400]})
    return {"query": query, "kept": [d["chunk_id"] for d in kept], "candidates": candidates, "ms": getattr(retriever, "last_ms", None),
            "old_wanted": old_wanted}
