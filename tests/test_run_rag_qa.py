"""`eval/runners/run_rag_qa.py` with a fake model and retriever: output shape, abstain detection, policy__search evidence."""

from __future__ import annotations

import json
import re
from pathlib import Path

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from app import CallAgent
from core.identity.decide import FakeDecider
from core.knowledge.retriever import FakeRetriever
from core.memory.connect import MemoryDB
from eval.runners import run_rag_qa
from tests.test_app import RecordingModel

DOCS = [{"chunk_id": "DT-01", "source_file": "chinh-sach-doi-tra.md", "title": "Thời hạn đổi trả", "text": "7 ngày", "score": 0.9},
        {"chunk_id": "CL-01", "source_file": "changelog.md", "title": "Đổi 14 → 7 ngày", "text": "từ 01/10/2026", "score": 0.8}]
QUESTIONS = [
    {"qid": "Q38", "type": "version_conflict", "question": "Bên em cho đổi trả trong 14 ngày đúng không?",
     "relevant_chunk_ids": ["DT-01", "CL-01"], "expected_answer": "Không, 7 ngày."},
    {"qid": "Q44", "type": "unanswerable", "question": "AirPure Y có lọc được khí radon không?",
     "relevant_chunk_ids": ["FAQ-03"], "expected_answer": "Không có thông tin."},
]


def test_abstain_keywords_match_btc_script():
    src = Path("BTC-Data-Vong1-TEAMS/eval/reference_eval.py").read_text(encoding="utf-8")
    btc = tuple(re.findall(r'"([^"]+)"', re.search(r"ABSTAIN_KW = \((.*?)\)", src).group(1)))
    assert btc == run_rag_qa.ABSTAIN_KW


async def test_answers_and_outputs(tmp_path):
    model = RecordingModel(messages=iter([
        AIMessage("Dạ không ạ, từ 01/10/2026 là 7 ngày, 14 ngày là chính sách cũ."),
        AIMessage("", tool_calls=[{"name": "policy__search", "args": {"query": "AirPure Y lọc radon"}, "id": "p1"}]),
        AIMessage("Dạ hiện em chưa có thông tin về việc lọc radon ạ."),
    ]))
    retriever = FakeRetriever(DOCS)
    agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), model=model,
                      decider=FakeDecider(), retriever=retriever)
    agent.harness_filler = False
    results = await run_rag_qa.answer_questions(agent, QUESTIONS, log=lambda _: None, run_id="t")
    assert results["Q38"]["retrieved_chunk_ids"] == ["DT-01", "CL-01"] and results["Q38"]["abstained"] is False
    assert results["Q38"]["query"] == "Bên em cho đổi trả trong 14 ngày đúng không?"
    assert results["Q44"]["abstained"] is True and results["Q44"]["tool_calls"] == ["policy__search"]
    assert results["Q44"]["policy_search_chunk_ids"] == ["DT-01", "CL-01"]  # what the agent fetched itself
    assert retriever.queries == [QUESTIONS[0]["question"], QUESTIONS[1]["question"], "AirPure Y lọc radon"]

    report = run_rag_qa.write_outputs(tmp_path, QUESTIONS, results, {"run_id": "t"})
    btc = json.loads((tmp_path / "rag_results.json").read_text(encoding="utf-8"))
    assert set(btc["Q38"]) == {"retrieved_chunk_ids", "abstained", "answer"}
    assert report["recall@3"] == 50.0 and report["abstain_rate_unanswerable"] == 100.0 and report["false_abstain_rate"] == 0.0
    md = (tmp_path / "answers.md").read_text(encoding="utf-8")
    assert "## version_conflict (1)" in md and "| Q38 | ✓ |" in md and "| Q44 | ✗ | ✓ |" in md


def test_withheld_internal_chunks_count_at_their_rank():
    retrieval = {"chunk_ids": ["DT-03", "VC-02"], "withheld": [{"chunk_id": "NB-02", "rank": 1}]}
    assert run_rag_qa.retrieved_ids(retrieval, ["VC-02", "BH-01"]) == ["DT-03", "NB-02", "VC-02", "BH-01"]
    assert run_rag_qa.retrieved_ids({}, ["BH-01"]) == ["BH-01"]
