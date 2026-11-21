import asyncio
import json

import pytest

from core.backoffice.improve.knowledge_gap import check_regressions, propose, publish, review
from core.backoffice.improve.store import Store
from core.knowledge.sparse_colbert.impl.ingest import parse_markdown

@pytest.fixture
async def db():
    store = Store(synthetic_authorized=True)
    await store.open(initialize=True)
    try:
        yield store
    finally:
        await store.close()


async def test_reviewed_gap_creates_retrieval_regression(tmp_path, db):
    artifact = {"calls": [{"session_ref": "a" * 64, "scenario_ref": "b" * 64}]}
    await propose(db, artifact, "G1", "a" * 64, "Chính sách đổi size là gì?")
    with pytest.raises(ValueError):
        await publish(db, "G1", tmp_path)
    await review(db, "G1", "knowledge_gap", "Thiếu thông tin", "reviewer", "Chính sách đã được duyệt.", "Nguồn được duyệt")
    doc, case = await publish(db, "G1", tmp_path)
    assert "## [TEAMGAP-G1]" in doc.read_text(encoding="utf-8")
    assert json.loads(case.read_text(encoding="utf-8"))["expected_chunk_id"] == "TEAMGAP-G1"
    with pytest.raises(FileExistsError):
        await publish(db, "G1", tmp_path)


@pytest.mark.parametrize("case_id", ["G1", "1", "A" * 32])
async def test_published_chunk_is_ingested_with_regression_id(tmp_path, case_id, db):
    artifact = {"calls": [{"session_ref": "a" * 64, "scenario_ref": "b" * 64}]}
    await propose(db, artifact, case_id, "a" * 64, "Câu hỏi giả lập?")
    await review(db, case_id, "knowledge_gap", "Đã kiểm tra", "reviewer",
                 "Nội dung giả lập đã duyệt.", "Nguồn giả lập")
    doc, case = await publish(db, case_id, tmp_path)
    chunks, _, _ = parse_markdown(doc)
    record = json.loads(case.read_text(encoding="utf-8"))
    assert len(chunks) == 1
    assert chunks[0]["chunk_id"] == record["expected_chunk_id"] == "TEAMGAP-" + case_id
    assert chunks[0]["text"] == "Nội dung giả lập đã duyệt."
    assert chunks[0]["source_note"] == "Nguồn: Nguồn giả lập"


def test_ingest_keeps_policy_header_contract(tmp_path):
    doc = tmp_path / "policy.md"
    doc.write_text("## [POLICY-12] Valid\nContent\n## [POLICY-G1] Not a header\nMore\n", encoding="utf-8")
    chunks, _, _ = parse_markdown(doc)
    assert [chunk["chunk_id"] for chunk in chunks] == ["POLICY-12"]


@pytest.mark.parametrize(
    ("result", "expected", "message"),
    [([{"chunk_id": "TEAMGAP-G1"}], True, "PASS"),
     ([], False, "NOT RETRIEVED"),
     (RuntimeError("sensitive detail"), False, "ERROR (RuntimeError")],
)
def test_retrieval_check_distinguishes_results(tmp_path, monkeypatch, capsys, result, expected, message):
    from core.knowledge.retriever import QdrantRetriever

    (tmp_path / "G1.json").write_text(json.dumps({
        "question": "Câu hỏi giả lập?", "expected_chunk_id": "TEAMGAP-G1",
    }), encoding="utf-8")

    class Retriever:
        timeout_s = 1

        def _search(self, question):
            if isinstance(result, Exception):
                raise result
            return result

    monkeypatch.setattr(QdrantRetriever, "named", lambda name: Retriever())
    assert asyncio.run(check_regressions(tmp_path)) is expected
    output = capsys.readouterr().out
    assert message in output
    assert "sensitive detail" not in output


async def test_non_gap_and_unredacted_text_cannot_be_published(tmp_path, db):
    artifact = {"calls": [{"session_ref": "a" * 64, "scenario_ref": "b" * 64}]}
    with pytest.raises(ValueError):
        await propose(db, artifact, "G1", "a" * 64, "Số điện thoại 0901234567")
    await propose(db, artifact, "G1", "a" * 64, "Chính sách đổi size?")
    await review(db, "G1", "retrieval", "Tài liệu đã có", "reviewer")
    with pytest.raises(ValueError):
        await publish(db, "G1", tmp_path)


async def test_check_regressions_warms_up_retriever_before_search(tmp_path, monkeypatch):
    import json
    from core.backoffice.improve.knowledge_gap import check_regressions
    from core.knowledge import retriever as knowledge

    (tmp_path / "G1.json").write_text(
        json.dumps({"case_id": "G1", "question": "Câu hỏi giả lập?", "expected_chunk_id": "TEAMGAP-G1"}),
        encoding="utf-8",
    )
    events = []

    class FakeQdrant:
        timeout_s = 1.0

        def warm_up(self):
            events.append("warm_up")

        def _search(self, query):
            events.append(("search", query))
            assert "warm_up" in events
            return [{"chunk_id": "TEAMGAP-G1"}]

    monkeypatch.setattr(knowledge.QdrantRetriever, "named", lambda name: FakeQdrant())
    assert await check_regressions(tmp_path) is True
    assert events == ["warm_up", ("search", "Câu hỏi giả lập?")]
