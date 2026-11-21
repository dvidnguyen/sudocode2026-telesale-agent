"""Tests for `QdrantRetriever` metadata filtering (`kb_chunk_meta` statuses & `rewrite_text`) and `explain()`."""

from __future__ import annotations

from core.knowledge.chunk_meta.search import explain
from core.knowledge.retriever import QdrantRetriever, docs_block


class _Impl:
    def __init__(self, rows):
        self.rows = rows

    def retrieve(self, query, top_k):
        return self.rows[:top_k]


async def test_retriever_respects_kb_chunk_meta_status_and_rewrite():
    rows = [
        {"chunk_id": "FAQ-01", "source_file": "faq.md", "title": "Hỏi 1", "text": "Bản gốc", "maxsim_score": 8.0},
        {"chunk_id": "FAQ-02", "source_file": "faq.md", "title": "Hỏi 2", "text": "Đang ẩn", "maxsim_score": 7.5},
        {"chunk_id": "KM-06", "source_file": "dieu-khoan-khuyen-mai.md", "title": "Giá sàn", "text": "Số nội bộ 999", "maxsim_score": 7.0},
        {"chunk_id": "DT-MANUAL", "source_file": "chinh-sach-doi-tra.md", "title": "Đổi cũ", "text": "14 ngày", "maxsim_score": 6.5},
    ]
    meta = {
        "FAQ-02": {"status": "an"},
        "KM-06": {"status": "hieu_luc", "rewrite_text": "Giá sàn do quản lý duyệt."},
        "DT-MANUAL": {"status": "het_hieu_luc"},
        "FAQ-01": {"status": "noi_bo"},
    }
    ret = QdrantRetriever(lambda: _Impl(rows), top_k=4, meta_of=lambda: meta)

    docs = await ret.search("chính sách khuyến mãi")
    assert [d["chunk_id"] for d in docs] == ["KM-06"]
    assert docs[0]["text"] == "Giá sàn do quản lý duyệt."
    block = docs_block(docs)
    assert "Giá sàn do quản lý duyệt." in block and "999" not in block

    dated_docs = await ret.search("đơn tạo ngày 28/09 chính sách cũ")
    assert [d["chunk_id"] for d in dated_docs] == ["KM-06", "DT-MANUAL"]
    assert "BẢN CŨ ĐÃ HẾT HIỆU LỰC" in docs_block(dated_docs)

    explained = await explain(ret, "chính sách", meta)
    reasons = {c["chunk_id"]: c["reason"] for c in explained["candidates"]}
    assert reasons["FAQ-02"] == "đã ẩn trong metadata"
    assert reasons["FAQ-01"] == "tài liệu nội bộ, không bao giờ đưa cho agent"
    assert "bản cũ" in (reasons["DT-MANUAL"] or "")
    assert reasons["KM-06"] is None
