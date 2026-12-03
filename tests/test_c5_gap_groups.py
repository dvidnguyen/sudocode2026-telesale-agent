"""Phase C: one line per fact, repeats of answered questions come back, priority (`group_queue`)."""
from datetime import datetime, timedelta, timezone

import pytest

from core.backoffice.improve.gap_groups import group_queue, same_turn_reports

T0 = datetime(2026, 11, 1, tzinfo=timezone.utc)


def item(cid, day=0, *, same_as=None, verdict="knowledge_gap", source=None, excluded=None, approved=False,
         call=None, health=False, rationale=None, outcome=None):
    return {"id": cid, "question": f"câu {cid}", "call": call or f"call-{cid}", "started_at": T0 + timedelta(days=day),
            "approved": approved, "category": None, "rationale": rationale, "excluded": excluded, "health": health,
            "outcome": outcome,
            "verdict": {"verdict": verdict, "same_as": same_as, "source_ref": source}}


def test_questions_asking_the_same_fact_show_once_with_the_number_of_calls():
    got = group_queue([item("a", 1), item("b", 2, same_as="a"), item("c", 3, same_as="b"), item("d", 4)], {})
    assert set(got["hide"]) == {"b", "c"} and {c for c, _ in got["hide"].values()} == {"merged"}
    assert got["groups"]["a"] == {"members": ["b", "c"], "ask_count": 3, "recurrence_of": None, "priority": "P1",
                                  "reasons": ["3 cuộc cùng hỏi"], "outcomes": []}
    assert got["groups"]["d"]["priority"] == "P2" and got["groups"]["d"]["ask_count"] == 1


def test_two_wordings_in_one_call_count_as_one_ask():
    got = group_queue([item("a", call="x", same_as="b"), item("b", call="x", same_as="a")], {})
    assert [g["ask_count"] for g in got["groups"].values()] == [1] and len(got["hide"]) == 1


@pytest.mark.parametrize("first, second", [(True, True), (False, True), (True, False)])
def test_a_health_question_is_never_merged_with_another(first, second):
    # A real wrong link: "is this machine safe for a premature baby?" (machine unknown) merged with the sterilizer.
    got = group_queue([item("a", 1, health=first), item("b", 2, same_as="a", health=second)], {})
    assert not got["hide"] and set(got["groups"]) == {"a", "b"}
    assert got["groups"]["a"] == {"members": [], "ask_count": 1, "recurrence_of": None,
                                  "priority": "P0" if first else "P2", "reasons": ["câu y tế"] if first else [],
                                  "outcomes": []}


@pytest.mark.parametrize("outcome, priority", [
    ("tu_choi", "P1"), ("chuyen_may", "P1"), ("chot_don", "P2"), ("hen_goi_lai", "P2"), ("khac", "P2"), (None, "P2"),
])
def test_how_the_call_ended_is_feedback_that_moves_a_question_ahead(outcome, priority):
    got = group_queue([item("a", outcome=outcome)], {})["groups"]["a"]
    assert got["priority"] == priority and bool(got["reasons"]) is (priority == "P1")


def test_a_merged_ask_from_a_lost_call_moves_the_line_ahead_but_never_past_health():
    got = group_queue([item("a", 1, call="x"), item("b", 2, call="x", same_as="a", outcome="tu_choi")], {})
    assert (got["groups"]["a"]["priority"], got["groups"]["a"]["outcomes"]) == ("P1", ["tu_choi"])
    health = group_queue([item("h", health=True, outcome="chot_don")], {})["groups"]["h"]
    assert health["priority"] == "P0"


def recorded(cid, turns=(2,), **over):
    return {**item(cid, **over), "session": "s", "turns": set(turns)}


def thumbs(question="Shop có gói quà không em?"):
    return {**item("t"), "question": question, "verdict": None, "session": None, "turns": set()}


REPORT = {"t": {"session": "s", "turn": 2, "said": "Shop có gói quà không em?"}}


def test_a_thumbs_down_on_a_recorded_turn_joins_that_line():
    items = [recorded("auto"), thumbs("Shop có gói quà không em")]  # punctuation does not matter
    link = same_turn_reports(items, REPORT)
    assert link == {"t": "auto"}
    got = group_queue(items, {}, link)
    assert list(got["groups"]) == ["auto"] and got["groups"]["auto"]["reported"] == ["t"]
    assert got["hide"]["t"][0] == "merged" and got["groups"]["auto"]["ask_count"] == 1
    assert got["groups"]["auto"]["members"] == []  # not an AI grouping: there is nothing to split


@pytest.mark.parametrize("items", [
    [recorded("auto"), thumbs("Trợ lý trả lời cộc lốc quá")],  # the staff member wrote something else
    [recorded("a"), recorded("b"), thumbs()],  # two questions on that turn: which one is meant?
    [recorded("auto", turns=(5,)), thumbs()],  # another turn
    [recorded("auto", excluded="ai_in_data"), thumbs()],  # the AI left it out: a person disagrees, keep theirs
    [{**recorded("auto"), "session": "other"}, thumbs()],
    [thumbs()],
])
def test_a_thumbs_down_stays_on_its_own_when_the_link_is_not_certain(items):
    assert same_turn_reports(items, REPORT) == {}


def test_the_report_goes_with_its_question_once_that_one_is_handled():
    done = recorded("auto", approved=True, rationale="Chuyển nhân viên chuyên môn.", health=True)
    got = group_queue([done, thumbs()], {}, {"t": "auto"})
    assert got["hide"]["t"][0] == "covered" and not got["groups"]


def test_a_decision_or_a_document_never_hides_a_health_question():
    decided = item("a", 0, approved=True, health=True, rationale="Chuyển nhân viên chuyên môn.")
    assert list(group_queue([decided, item("b", 2, same_as="a", health=True)], {})["groups"]) == ["b"]
    old = item("old", 1, same_as="doc", health=True)
    got = group_queue([item("doc", 0, approved=True), old], {"doc": T0 + timedelta(days=5)})
    assert not got["hide"] and list(got["groups"]) == ["old"]


def test_health_questions_still_come_back_after_their_document():
    published = {"doc": T0}
    items = [item("x", 3, same_as="doc", health=True), item("y", 4, same_as="doc", health=True)]
    got = group_queue(items, published)
    assert not got["hide"] and {g["recurrence_of"] for g in got["groups"].values()} == {"doc"}


def test_an_ask_after_the_document_that_still_fails_is_a_recurrence():
    published = {"doc": T0 + timedelta(days=5)}
    got = group_queue([item("doc", 0, approved=True), item("late", 9, same_as="doc")], published)
    late = got["groups"]["late"]
    assert (late["ask_count"], late["recurrence_of"], late["priority"]) == (2, "doc", "P0")


def test_an_added_document_the_agent_did_not_use_brings_the_question_back():
    # The judge left it out ("the data has it, the agent got it wrong") and the data is the team's own document.
    published = {"doc": T0}
    got = group_queue([item("late", 3, verdict="in_data", source="TEAMGAP-doc", excluded="ai_in_data")], published)
    assert got["show"] == {"late"} and got["groups"]["late"]["recurrence_of"] == "doc"


def test_asks_from_before_the_document_are_covered_by_it():
    got = group_queue([item("doc", 0, approved=True), item("old", 1, same_as="doc")], {"doc": T0 + timedelta(days=5)})
    assert got["hide"]["old"][0] == "covered" and not got["groups"]


def test_a_decision_covers_later_asks_but_a_removed_document_does_not():
    decided = item("a", 0, approved=True, rationale="Chuyển nhân viên chuyên môn.")
    assert group_queue([decided, item("b", 2, same_as="a")], {})["hide"]["b"][0] == "covered"
    removed = item("a", 0, approved=True, rationale="Đã gỡ khỏi kho tri thức.")
    assert list(group_queue([removed, item("b", 2, same_as="a")], {})["groups"]) == ["b"]


def test_questions_the_rules_or_the_ai_left_out_join_no_group():
    got = group_queue([item("a", 1, excluded="ai_unclear", verdict="unclear"), item("b", 2, same_as="a"),
                       item("c", 3, same_as="b", excluded="noise")], {})
    assert list(got["groups"]) == ["b"] and not got["hide"] and not got["show"]


def test_a_wrong_reply_about_the_shops_own_documents_is_not_put_in_the_queue():
    got = group_queue([item("a", verdict="in_data", source="VC-02", excluded="ai_in_data")], {})
    assert not got["groups"] and not got["show"]
