"""Testing added knowledge (`knowledge_check.py`) with a fake agent and a fake grading model."""
import asyncio
import json

import pytest
from langchain_core.messages import AIMessage

from core.backoffice.improve.knowledge_check import check_knowledge


class Grader:
    def __init__(self, content):
        self.content = content

    async def ainvoke(self, messages):
        if isinstance(self.content, Exception):
            raise self.content
        return AIMessage(self.content)


def grade(conveys=True, conflicts=False):
    return Grader(json.dumps({"conveys": conveys, "conflicts": conflicts, "reason": "lý do"}))


def agent(answer="Shop không bán máy giặt ạ.", docs=("VC-02", "TEAMGAP-1"), fallback=None):
    async def turn(question):
        return {"answer": answer, "docs": [{"chunk_id": d} for d in docs], "fallback": fallback, "model": "fake"}
    return turn


def run(turn, model):
    return asyncio.run(check_knowledge("Có bán máy giặt không?", "Shop không bán máy giặt.", "TEAMGAP-1", turn, model))


@pytest.mark.parametrize("turn, model, status", [
    (agent(), grade(), "pass"),
    # Seen on the real agent: "no information" in front of the answer, although the added text states it.
    (agent(answer="Hiện em chưa có thông tin về máy giặt ạ, shop chưa kinh doanh."), grade(), "wrong_answer"),
    (agent(), grade(conveys=False), "wrong_answer"),
    (agent(), grade(conflicts=True), "wrong_answer"),  # "no information ... the shop does not sell it"
    (agent(docs=("VC-02",)), grade(), "not_found"),  # a right-sounding reply without the document does not pass
    (agent(fallback="guard"), grade(), "fallback"),
    (agent(), Grader("không phải JSON"), "unchecked"),
    (agent(), Grader(json.dumps({"conveys": "yes", "conflicts": False})), "unchecked"),
    (agent(), Grader(RuntimeError("down")), "unchecked"),
    (agent(answer=""), grade(), "unchecked"),
])
def test_status_comes_from_retrieval_then_grading(turn, model, status):
    assert run(turn, model)["status"] == status


def test_saying_no_information_is_right_when_the_added_text_says_so():
    got = asyncio.run(check_knowledge("Gấp lại bao nhiêu cm?", "Shop chưa có thông tin kích thước gấp.", "TEAMGAP-1",
                                      agent(answer="Dạ em chưa có thông tin kích thước gấp ạ."), grade()))
    assert got["status"] == "pass"


def test_rank_is_the_position_of_the_new_document():
    assert run(agent(), grade())["rank"] == 2
