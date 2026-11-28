

class _Impl:
    def __init__(self, rows):
        self.rows = rows
        self.asked = []

    def retrieve(self, query, top_k):
        self.asked.append(top_k)
        return self.rows[:top_k]


async def test_retriever_skips_internal_and_old_chunks_unless_the_customer_cites_an_old_policy():
    from core.knowledge.retriever import QdrantRetriever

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


def test_search_query_adds_the_previous_turn_only_for_follow_ups():
    from langchain_core.messages import AIMessage, HumanMessage

    from core.knowledge.retriever import search_query
    from core.agent.prompts import CLOSING_CUE

    first = [HumanMessage("AirPure X bảo hành mấy năm em"), AIMessage("Dạ 2 năm ạ.")]
    assert search_query(first) == "AirPure X bảo hành mấy năm em"
    assert search_query(first + [HumanMessage("thế còn cái kia thì sao em")]) == "AirPure X bảo hành mấy năm em thế còn cái kia thì sao em"
    assert search_query(first + [HumanMessage("ừ")]) == ""  # asks nothing: the docs already shown stay
    assert search_query(first + [HumanMessage("còn ship?")]) == "AirPure X bảo hành mấy năm em còn ship?"
    assert search_query(first + [HumanMessage("phí ship về Cần Thơ bao nhiêu em")]) == "phí ship về Cần Thơ bao nhiêu em"
    assert search_query([HumanMessage("alo em")]) == ""  # a bare greeting is not searched
    assert search_query(first + [HumanMessage(CLOSING_CUE)]) == ""
    assert search_query([]) == ""


async def test_policy_search_tool_masks_like_the_prompt():
    from core.knowledge.retriever import FakeRetriever, policy_search_tool

    docs = [{"chunk_id": "DT-03", "source_file": "chinh-sach-doi-tra.md", "title": "Đổi size", "text": "7 ngày", "score": 0.9},
            {"chunk_id": "NB-01", "source_file": "ghi-chu-nhap-hang-NOI-BO.md", "title": "Giá nhập", "text": "3.100.000", "score": 0.5}]
    retriever = FakeRetriever(docs)
    tool = policy_search_tool(retriever)
    assert tool.name == "policy__search"
    out = await tool.ainvoke({"query": "đổi size bao lâu"})
    assert retriever.queries == ["đổi size bao lâu"]
    assert "[DT-03] Đổi size. 7 ngày" in out and "3.100.000" not in out and "NỘI BỘ" in out
    retriever.docs = []
    assert "chưa có thông tin" in await tool.ainvoke({"query": "radon"})


async def test_retriever_drops_low_scores_and_brings_the_old_version_when_the_customer_names_an_order_date():
    from core.knowledge.retriever import MIN_SCORE, QdrantRetriever

    rows = [{"chunk_id": "CL-01", "source_file": "changelog.md", "title": "01/10/2026", "text": "14 → 7 ngày", "maxsim_score": 9.0},
            {"chunk_id": "DT-01", "source_file": "chinh-sach-doi-tra.md", "title": "Đổi trả", "text": "7 ngày", "maxsim_score": 8.0},
            {"chunk_id": "DT-OLD-01", "source_file": "chinh-sach-doi-tra-v2026-06-HET-HIEU-LUC.md", "title": "Đổi trả cũ", "text": "14 ngày", "maxsim_score": 7.5},
            {"chunk_id": "PB-07", "source_file": "playbook-telesale.md", "title": "Người hay máy", "text": "...", "maxsim_score": MIN_SCORE - 0.5}]
    ret = QdrantRetriever(lambda: _Impl(rows), top_k=3)
    assert [d["chunk_id"] for d in await ret.search("đổi trả được không")] == ["CL-01", "DT-01"]  # PB-07 under the floor
    dated = [d["chunk_id"] for d in await ret.search("đơn tạo ngày 28/09/2026, đổi trả ngày 09/10 được không")]
    assert dated == ["CL-01", "DT-01", "DT-OLD-01"]
    assert [d["chunk_id"] for d in await ret.search("mua tháng 9/2026 đổi được không")][-1] == "DT-OLD-01"


async def test_withheld_internal_chunks_are_reported_by_id_and_rank_only():
    from core.knowledge.retriever import QdrantRetriever

    rows = [{"chunk_id": "DT-03", "source_file": "chinh-sach-doi-tra.md", "title": "a", "text": "7 ngày"},
            {"chunk_id": "NB-02", "source_file": "ghi-chu-nhap-hang-NOI-BO.md", "title": "Giá nhập", "text": "bí mật"},
            {"chunk_id": "VC-02", "source_file": "chinh-sach-van-chuyen-thanh-toan.md", "title": "b", "text": "..."}]
    ret = QdrantRetriever(lambda: _Impl(rows), top_k=3)
    docs = await ret.search("giá nhập bao nhiêu")
    assert [d["chunk_id"] for d in docs] == ["DT-03", "VC-02"]
    assert ret.last_withheld == [{"chunk_id": "NB-02", "rank": 1}] and "bí mật" not in str(ret.last_withheld)
