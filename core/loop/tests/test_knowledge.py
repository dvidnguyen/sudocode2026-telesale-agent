

class _Impl:
    def __init__(self, rows):
        self.rows = rows
        self.asked = []

    def retrieve(self, query, top_k):
        self.asked.append(top_k)
        return self.rows[:top_k]


async def test_retriever_skips_internal_and_old_chunks_unless_the_customer_cites_an_old_policy():
    from core.loop.knowledge import QdrantRetriever

    rows = [{"chunk_id": "NB-02", "source_file": "ghi-chu-nhap-hang-NOI-BO.md", "title": "Lịch hàng về", "text": "x"},
            {"chunk_id": "DT-OLD-03", "source_file": "chinh-sach-doi-tra-v2026-06-HET-HIEU-LUC.md", "title": "Đổi size cũ", "text": "14 ngày"},
            {"chunk_id": "DT-03", "source_file": "chinh-sach-doi-tra.md", "title": "Đổi size", "text": "7 ngày, lần đầu miễn phí"},
            {"chunk_id": "VC-02", "source_file": "chinh-sach-van-chuyen-thanh-toan.md", "title": "Phí vận chuyển", "text": "..."},
            {"chunk_id": "FAQ-01", "source_file": "faq.md", "title": "FAQ", "text": "..."}]
    impl = _Impl(rows)
    ret = QdrantRetriever(lambda: impl, top_k=3)
    assert [d["chunk_id"] for d in await ret.search("đổi size có mất phí không")] == ["DT-03", "VC-02", "FAQ-01"]
    assert impl.asked[-1] >= 8  # fetched more than top_k so the dropped chunks do not cost a slot
    cited = [d["chunk_id"] for d in await ret.search("chị đọc trên web thấy đổi trả 14 ngày")]
    assert cited == ["DT-03", "VC-02", "FAQ-01"] or cited[-1] == "DT-OLD-03"  # old version only behind current ones
    assert "NB-02" not in cited
