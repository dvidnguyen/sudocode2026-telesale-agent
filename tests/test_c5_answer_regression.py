"""Synthetic fixtures exercise gating and observation, not semantic correctness."""
import copy

import pytest

from core.backoffice.improve.answer_regression import adjudicate, load_case, production_turn, record_observation, run_case, write_new
from core.backoffice.improve.knowledge_gap import propose, publish, review
from core.backoffice.improve.store import Store


@pytest.fixture
async def case(tmp_path):
    db = Store(synthetic_authorized=True)
    await db.open(initialize=True)
    artifact = {"calls": [{"session_ref": "a" * 64, "scenario_ref": "b" * 64}]}
    await propose(db, artifact, "G1", "a" * 64, "Máy giả lập có đèn báo màu gì?")
    try:
        yield db, tmp_path
    finally:
        await db.close()


async def approve(db, root):
    await review(db, "G1", "knowledge_gap", "Kiểm tra giả lập", "fixture-reviewer",
                 "Đèn báo màu xanh.", "Nguồn giả lập")
    return await publish(db, "G1", root)


async def fetch_case(db, root):
    async with db.connection() as conn, conn.transaction():
        return await load_case(conn, root, "G1")


async def decide(db, root, result, reviewer, rationale, verdict):
    async with db.connection() as conn, conn.transaction():
        return await adjudicate(conn, root, result, reviewer, rationale, verdict)


async def test_rejects_unreviewed_or_tampered_artifacts(case):
    db, root = case
    with pytest.raises(ValueError):
        await fetch_case(db, root)
    doc, _ = await approve(db, root)
    doc.write_text("## [TEAMGAP-G1] Tài liệu\nĐèn màu đỏ.\n", encoding="utf-8")
    with pytest.raises(ValueError):
        await fetch_case(db, root)


async def test_observation_never_automatically_passes_answer(case, tmp_path):
    db, root = case
    await approve(db, root)

    async def turn(question):
        return {"answer": "Không liên quan đến câu hỏi.", "model": "fixture",
                "docs": [{"chunk_id": "TEAMGAP-G1", "text": "Đèn báo màu xanh."}], "fallback": None}

    result = await run_case(db, root, "G1", turn=turn)
    assert result["status"] == "pending_human_review"
    assert all(result["checks"].values())
    await record_observation(db, root, result, tmp_path / "observation.json")
    decision = await decide(db, root, result, "fixture-reviewer", "Câu trả lời không phù hợp", "fail")
    assert decision["verdict"] == "fail"
    with pytest.raises(FileExistsError):
        write_new(tmp_path / "observation.json", result)


@pytest.mark.parametrize("docs,fallback,answer", [([], None, "Trả lời"),
    ([{"chunk_id": "TEAMGAP-G1", "text": "Nội dung cũ"}], None, "Trả lời"),
    ([{"chunk_id": "TEAMGAP-G1", "text": "Đèn báo màu xanh."}], "llm_error", "Xin lỗi"),
    ([{"chunk_id": "TEAMGAP-G1", "text": "Đèn báo màu xanh."}], None, "")])
async def test_observable_failure_cannot_be_approved(case, docs, fallback, answer):
    db, root = case
    await approve(db, root)

    async def turn(question):
        return {"answer": answer, "model": "fixture", "docs": docs, "fallback": fallback}

    result = await run_case(db, root, "G1", turn=turn)
    assert result["status"] == "observable_failure"
    await record_observation(db, root, result, root / "failed.json")
    with pytest.raises(ValueError):
        await decide(db, root, result, "fixture-reviewer", "Không đạt", "pass")


async def test_production_agent_consumes_retrieved_fixture(case, monkeypatch):
    from langchain_core.messages import AIMessage
    from core.agent import graph
    from core.llm import factory as llm
    from core.knowledge.retriever import FakeRetriever, QdrantRetriever
    from tests.test_app import FakeToolModel

    db, root = case
    await approve(db, root)
    retriever = FakeRetriever([{"chunk_id": "TEAMGAP-G1", "text": "Đèn báo màu xanh.",
                                "source_file": "G1.md", "title": "Câu hỏi đã duyệt", "score": 1.0}])
    retriever.warm_up = lambda: None
    monkeypatch.setattr(QdrantRetriever, "named", lambda name: retriever)
    monkeypatch.setattr(graph, "build_model", lambda: FakeToolModel(messages=iter([AIMessage("Dạ em ghi nhận ạ.")])))
    monkeypatch.setattr(llm, "model_label", lambda: "fixture-model")
    result = await run_case(db, root, "G1")
    assert retriever.queries == ["Máy giả lập có đèn báo màu gì?"]
    assert result["checks"]["approved_chunk_retrieved"]
    assert result["status"] == "pending_human_review"


@pytest.mark.parametrize("change", ["status", "checks", "answer", "document", "revision", "restricted", "approval"])
async def test_review_rejects_tampering_and_stale_case(case, change):
    db, root = case
    doc, _ = await approve(db, root)

    async def turn(question):
        return {"answer": "Đã trả lời", "model": "fixture",
                "docs": [{"chunk_id": "TEAMGAP-G1", "text": "Đèn báo màu xanh."}]}

    result = await run_case(db, root, "G1", turn=turn)
    await record_observation(db, root, result, root / "observation.json")
    result = copy.deepcopy(result)
    if change == "status":
        result["status"] = "observable_failure"
    elif change == "checks":
        result["checks"]["no_fallback"] = False
    elif change == "answer":
        result["answer"] = "khác"
    elif change == "document":
        doc.write_text(doc.read_text(encoding="utf-8") + "\nkhác", encoding="utf-8")
    elif change == "approval":
        async with db.connection() as conn:
            await conn.execute("UPDATE gaps SET reviewer='other-reviewer' WHERE id='G1'")
    else:
        async with db.connection() as conn, conn.transaction():
            revision = 2 if change == "revision" else 1
            status = "restricted" if change == "restricted" else "completed"
            await conn.execute("INSERT INTO c5_calls (call_ref,source,execution_id,config,scenario,call,session,run_id,revision,status) VALUES ('call','','','','','','','',%s,%s)", (revision,status))
            await conn.execute("INSERT INTO c5_revisions (call_ref,revision,status) VALUES ('call',1,%s)", (status,))
            await conn.execute("INSERT INTO c5_candidates (id,call_ref,revision,question_status) VALUES ('G1','call',1,'unknown')")
    with pytest.raises(ValueError):
        await decide(db, root, result, "fixture-reviewer", "Không đạt", "pass")


async def test_production_turn_captures_all_streamed_text_and_fallback(monkeypatch):
    import app
    from types import SimpleNamespace
    from core.knowledge.retriever import QdrantRetriever
    from core.llm import factory as llm

    class Agent:
        graph = None

        def __init__(self, *args, **kwargs):
            self.graph = self

        async def start_call(self, *args):
            pass

        async def respond_stream(self, *args):
            yield "Để em kiểm tra. "
            yield "Nội dung cuối."

        async def end_call(self, *args):
            pass

        def _config(self, session):
            return session

        async def aget_state(self, config):
            return SimpleNamespace(values={"messages": [SimpleNamespace(response_metadata={"fallback": "llm_error"})]})

        def close(self):
            pass

    monkeypatch.setattr(app, "CallAgent", Agent)
    monkeypatch.setattr(QdrantRetriever, "named", lambda name: SimpleNamespace(warm_up=lambda: None))
    monkeypatch.setattr(llm, "model_label", lambda: "fixture")
    observed = await production_turn("Câu hỏi giả lập?")
    assert observed["answer"] == "Để em kiểm tra. Nội dung cuối."
    assert observed["fallback"] == "llm_error"


async def test_warmup_failure_does_not_start_agent(monkeypatch):
    import app
    from types import SimpleNamespace
    from core.knowledge.retriever import QdrantRetriever

    def fail():
        raise RuntimeError("backend unavailable")

    def unexpected_agent(*args, **kwargs):
        raise AssertionError("agent must not start after a warm-up failure")

    monkeypatch.setattr(QdrantRetriever, "named", lambda name: SimpleNamespace(warm_up=fail))
    monkeypatch.setattr(app, "CallAgent", unexpected_agent)
    with pytest.raises(RuntimeError, match="backend unavailable"):
        await production_turn("Câu hỏi giả lập?")
