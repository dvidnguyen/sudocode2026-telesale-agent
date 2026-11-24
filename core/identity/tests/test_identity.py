"""Cases from docs/architecture/identity/README.md, Appendix A (BTC CRM seed). Decider answers are fixed (`FakeDecider`)."""

from __future__ import annotations

import asyncio

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from core.identity import identify_turn, resolve
from core.identity.decide import FAILED, UNCLEAR, Answer, FakeDecider, LLMDecider, questions_for
from core.identity.extract import find_phones, mask
from core.agent.tools import load_btc_tools

SHARED = "0958421083"  # C034 cô Loan, C035 chị Dung
ASK = "Dạ cho em hỏi mình là cô Loan hay chị Dung ạ?"


@pytest.fixture(scope="module")
def crm():
    return load_btc_tools().crm_get_customer


async def turn(customer, text, crm, answers=None, agent_asked=ASK, n=2):
    return await identify_turn(customer, text, agent_asked, crm, FakeDecider(answers or {}), turn=n)


# --- extract -------------------------------------------------------------------------------

def test_find_phones_normalizes_separators_and_country_code():
    assert find_phones("sdt minh 0994.893.949 nhe") == ["0994893949"]
    assert find_phones("+84994893949 hoặc 0994 893 949") == ["0994893949"]
    assert find_phones("mã đơn 312456, 20m2") == []


def test_h15_phone_after_another_number():
    assert find_phones("lấy size 41 0994893949 nha") == ["0994893949"]


def test_mask_names_only_where_they_are_names():
    names = {"Loan": "[A]", "Dung": "[B]"}
    assert mask("cô Loan đây em", names, []) == "cô [A] đây em"
    assert mask("co loan day con", names, []) == "co [A] day con"
    for text in ("máy này sử dụng điện bao nhiêu em", "dung tích bình bao nhiêu", "nội dung khuyến mãi là gì"):
        assert mask(text, names, []) == text  # H11: no false [B]
    assert mask("sdt minh 0994893949, cccd 012345678901", {}, ["0994893949"]) == "sdt minh [PHONE_1], cccd [NUMBER]"


# --- call start ----------------------------------------------------------------------------

def test_n1_known_by_caller_phone(crm):
    c = resolve({"phone": "0984726714"}, crm)
    assert (c["status"], c["customer_id"], c["name"], c["source"]) == ("known", "C001", "Hoa", "phone")


def test_n3_new_customer_gets_provisional_id_and_keeps_phone(crm):
    c = resolve({"phone": "0900000000"}, crm)
    assert c["status"] == "unknown" and c["customer_id"].startswith("N-") and c["phone"] == "0900000000"


def test_n4_known_by_channel_id(crm):
    c = resolve({"zalo_id": "zalo_hoa73"}, crm)
    assert (c["status"], c["customer_id"], c["source"]) == ("known", "C001", "zalo_id")


def test_h2_shared_phone_is_ambiguous_with_names_only(crm):
    c = resolve({"phone": SHARED}, crm)
    assert c["status"] == "ambiguous" and not c["asked"]
    assert {x["customer_id"] for x in c["candidates"]} == {"C034", "C035"}
    assert all(set(x) == {"customer_id", "name", "honorific"} for x in c["candidates"])  # no sessions/orders


def test_h2b_shared_phone_resolved_by_channel_id(crm):
    c = resolve({"phone": SHARED, "zalo_id": "zalo_dung99"}, crm)
    assert (c["status"], c["customer_id"], c["source"], c["verified"]) == ("known", "C035", "zalo_id", True)


def test_unknown_keeps_the_identity_kind_it_came_from(crm):
    c = resolve({"fb_id": "fb.hạnh.274"}, crm)
    assert (c["status"], c["source"], c["phone"]) == ("unknown", "fb_id", None)
    assert resolve({}, crm)["source"] == "none"


def test_identities_that_agree_are_known(crm):
    c = resolve({"phone": "0984726714", "zalo_id": "zalo_hoa73"}, crm)  # both C001
    assert (c["status"], c["customer_id"], c["verified"]) == ("known", "C001", True)
    c = resolve({"phone": "0900000000", "zalo_id": "zalo_hoa73"}, crm)  # new phone, Zalo known
    assert (c["status"], c["customer_id"]) == ("known", "C001")


def test_identities_that_conflict_are_ambiguous_over_everyone(crm):
    c = resolve({"phone": SHARED, "zalo_id": "zalo_hoa73"}, crm)  # Zalo C001, phone C034/C035
    assert (c["status"], c["verified"], c["provisional"]) == ("ambiguous", False, True)
    assert [x["customer_id"] for x in c["candidates"]] == ["C001", "C034", "C035"]
    assert c["evidence"] == [{"turn": 0, "question": "identity_conflict", "answer": "zalo_id=C001; phone=C034,C035",
                              "p": 1.0, "effect": "ambiguous", "ms": 0}]
    c = resolve({"phone": "0994893949", "zalo_id": "zalo_hoa73"}, crm)  # Zalo C001, phone C017
    assert c["status"] == "ambiguous" and {x["customer_id"] for x in c["candidates"]} == {"C001", "C017"}


def test_questions_per_status(crm):
    assert set(questions_for(resolve({"phone": SHARED}, crm), False)) == {"speaker", "denied_A", "denied_B"}
    assert questions_for(resolve({"phone": "0984726714"}, crm), 0, True) == {}  # known, no phone: no call
    assert set(questions_for(resolve({"phone": "0984726714"}, crm), 1)) == {"phone_owner"}
    assert questions_for(resolve({"phone": "0900000000"}, crm), False) == {}  # unknown, no phone: no call


# --- shared phone ---------------------------------------------------------------------------

async def test_h2_customer_names_herself(crm):
    c = resolve({"phone": SHARED}, crm)
    decider = FakeDecider({"speaker": Answer("A", 0.95)})
    c2, _ = await identify_turn(c, "cô Loan đây em", ASK, crm, decider, turn=2)
    assert (c2["status"], c2["customer_id"], c2["merged_from"], c2["verified"]) == ("known", "C034", c["customer_id"], False)
    situation = decider.calls[0][0]
    assert "Loan" not in situation["customer_said"] + situation["agent_asked"] and "[A]" in situation["customer_said"]
    assert c2["evidence"][-1]["question"] == "speaker" and c2["evidence"][-1]["effect"] == "known"


async def test_h2c_unclear_keeps_candidates_and_id_then_late_answer_resolves(crm):
    c = resolve({"phone": SHARED}, crm)
    for text in ("ừ em", "thì là chị đó", "máy này sử dụng điện bao nhiêu"):
        c2, _ = await turn(c, text, crm)
        assert c2["status"] == "ambiguous" and c2["customer_id"] == c["customer_id"] and len(c2["candidates"]) == 2
        c = c2
    c, _ = await turn(c, "à cô Loan đây", crm, {"speaker": Answer("A", 0.9)}, n=5)
    assert (c["status"], c["customer_id"]) == ("known", "C034")


async def test_mid_confidence_only_sets_hint(crm):
    c = resolve({"phone": SHARED}, crm)
    c2, _ = await turn(c, "chắc cô đó", crm, {"speaker": Answer("A", 0.6)})
    assert c2["status"] == "ambiguous" and c2["hint"]["kind"] == "maybe_candidate" and c2["hint"]["name"] == "cô Loan"


async def test_h2d_denying_one_candidate_leaves_the_other(crm):
    c = resolve({"phone": SHARED}, crm)
    c2, _ = await turn(c, "không, cô không phải Dung", crm, {"denied_B": Answer("yes", 0.9)})
    assert (c2["status"], c2["customer_id"]) == ("known", "C034")
    assert c2["ruled_out"] == [{"customer_id": "C035", "name": "Dung", "honorific": "chị"}]


async def test_h2e_someone_else_keeps_provisional_id(crm):
    c = resolve({"phone": SHARED}, crm)
    c2, _ = await turn(c, "không phải ai trong đó, anh là con rể", crm, {"speaker": Answer("someone_else", 0.9)})
    assert c2["status"] == "unknown" and c2["customer_id"] == c["customer_id"] and not c2["candidates"]


async def test_denied_one_but_someone_else_is_not_the_other(crm):
    c = resolve({"phone": SHARED}, crm)  # "chị là chị gái của Dung": neither Loan nor Dung
    c2, _ = await turn(c, "chị là chị gái của Dung", crm,
                       {"denied_B": Answer("yes", 0.9), "speaker": Answer("someone_else", 0.9)})
    assert c2["status"] == "unknown" and c2["customer_id"] == c["customer_id"]

    c3, _ = await turn(c, "chị là chị gái của Dung", crm,  # mid-confidence someone_else: still no profile
                       {"denied_B": Answer("yes", 0.9), "speaker": Answer("someone_else", 0.6)})
    assert c3["status"] == "ambiguous" and c3["candidates"][0]["customer_id"] == "C034"


async def test_shared_phone_read_again_keeps_elimination(crm):
    c = resolve({"phone": SHARED}, crm)
    c, _ = await turn(c, "không phải Dung đâu", crm, {"denied_B": Answer("yes", 0.75), "speaker": Answer("someone_else", 0.6)})
    c2, _ = await turn(c, f"số này {SHARED} nè", crm, {"phone_owner": Answer("self", 0.9)}, n=3)
    assert [x["customer_id"] for x in c2["ruled_out"]] == ["C035"] and c2["customer_id"] == c["customer_id"]
    assert c2["evidence"] == c["evidence"]  # same shared phone: no new lookup, nothing logged


async def test_asked_is_set_after_the_agent_had_its_turn(crm):
    c = resolve({"phone": SHARED}, crm)  # agent told to ask on customer turn 1
    c1, _ = await turn(c, "alo em ơi", crm, n=1)
    assert not c1["asked"]
    c2, _ = await turn(c1, "ừ em", crm, n=2)
    assert c2["asked"]


async def test_agent_asked_who_is_checked_once_and_unclear_counts_as_asked(crm):
    c = resolve({"phone": SHARED}, crm)
    d1, d2, d3 = FakeDecider(), FakeDecider(), FakeDecider()
    c1, _ = await identify_turn(c, "alo em ơi", "", crm, d1, turn=1)
    c2, _ = await identify_turn(c1, "ừ em", ASK, crm, d2, turn=2)  # decider unclear → assume asked
    await identify_turn(c2, "còn hàng không", "Dạ còn ạ", crm, d3, turn=3)
    assert "agent_asked_who" not in d1.calls[0][1] and "agent_asked_who" in d2.calls[0][1]
    assert c2["asked"] and "agent_asked_who" not in d3.calls[0][1]


# --- masking for the whole call (I1) --------------------------------------------------------

THREE = {"found": True, "ambiguous": True, "candidates": [
    {"customer_id": "X1", "name": "Loan", "honorific": "cô"}, {"customer_id": "X2", "name": "Dung", "honorific": "chị"},
    {"customer_id": "X3", "name": "Mai", "honorific": "chị"}]}


def three(**kw):
    return THREE if kw.get("phone") == "0911111111" else {"found": False}


async def test_ruled_out_names_stay_masked_and_letters_stay_put():
    c = resolve({"phone": "0911111111"}, three)
    c, _ = await identify_turn(c, "không phải Loan đâu", "", three, FakeDecider({"denied_A": Answer("yes", 0.9)}), turn=1)
    assert [x["name"] for x in c["candidates"]] == ["Dung", "Mai"]
    decider = FakeDecider()
    await identify_turn(c, "ừ", "Dạ vậy mình là chị Dung hay chị Mai, không phải cô Loan ạ?", three, decider, turn=2)
    situation, questions = decider.calls[0]
    assert situation["agent_asked"] == "Dạ vậy mình là chị [B] hay chị [C], không phải cô [A] ạ?"
    assert situation["ruled_out"] == ["A"] and {"denied_B", "denied_C"} <= set(questions) and "denied_A" not in questions


async def test_names_stay_masked_after_leaving_ambiguous(crm):
    c = resolve({"phone": SHARED}, crm)
    dung, _ = await turn(c, "chị Dung đây", crm, {"speaker": Answer("B", 0.95)})
    assert [x["name"] for x in dung["ruled_out"]] == ["Loan"]  # the other candidate
    decider = FakeDecider()
    await identify_turn(dung, "cô Loan nhờ chị hỏi, số chị 0911222333", "", crm, decider, turn=3)  # phone → decider call
    assert decider.calls[0][0]["customer_said"] == "cô [A] nhờ chị hỏi, số chị [PHONE_1]"


# --- known ----------------------------------------------------------------------------------

async def test_known_customer_is_never_switched_by_a_phone(crm):
    hoa = resolve({"phone": "0984726714"}, crm)
    c, slots = await turn(hoa, "số chị là 0994893949 nhé", crm, {"phone_owner": Answer("self", 0.95)})
    assert c["customer_id"] == "C001" and c["status"] == "known" and slots == {}


# --- phones ---------------------------------------------------------------------------------

async def test_h1_unknown_fb_then_customer_types_own_phone(crm):
    c = resolve({"fb_id": "fb.hạnh.274"}, crm)  # not in CRM (SAMPLE-04)
    assert c["status"] == "unknown"
    c2, slots = await turn(c, "sdt minh 0994893949 de minh goi hotline sau nhe", crm, {"phone_owner": Answer("self", 0.9)})
    assert (c2["status"], c2["customer_id"], c2["verified"]) == ("known", "C017", False)
    assert c2["merged_from"] == c["customer_id"] and slots == {}


async def test_unknown_own_phone_not_in_crm_is_recorded(crm):
    c = resolve({"fb_id": "fb.unknown"}, crm)
    c2, _ = await turn(c, "số mình 0911222333", crm, {"phone_owner": Answer("self", 0.9)})
    assert c2["status"] == "unknown" and c2["phone"] == "0911222333" and c2["customer_id"] == c["customer_id"]


async def test_h4_recipient_phone_does_not_change_identity(crm):
    unknown = resolve({"fb_id": "fb.unknown"}, crm)
    c, slots = await turn(unknown, "giao cho số 0984726714 của chồng chị nha", crm,
                          {"phone_owner": Answer("other_person", 0.9)})
    assert c["customer_id"] == unknown["customer_id"] and slots == {"delivery_phone": "0984726714"}

    hoa = resolve({"phone": "0984726714"}, crm)
    c, slots = await turn(hoa, "em giao về số 0911222333 người nhận là chồng chị", crm,
                          {"phone_owner": Answer("other_person", 0.9)})
    assert c["customer_id"] == "C001" and slots == {"delivery_phone": "0911222333"}


async def test_each_phone_gets_its_own_question(crm):
    c = resolve({"fb_id": "fb.unknown"}, crm)
    assert set(questions_for(c, 2)) == {"phone_owner", "phone_owner_2"}
    c2, slots = await turn(c, "số chị 0994893949, giao cho chồng 0911222333 nha", crm,
                           {"phone_owner": Answer("self", 0.9), "phone_owner_2": Answer("other_person", 0.9)})
    assert (c2["status"], c2["customer_id"]) == ("known", "C017") and slots == {"delivery_phone": "0911222333"}


async def test_unknown_same_phone_again_is_not_looked_up_or_logged(crm):
    calls = []

    def counting(**kw):
        calls.append(kw)
        return crm(**kw)

    c = resolve({"phone": "0911222333"}, counting)
    c2, _ = await turn(c, "số mình 0911222333 nè", counting, {"phone_owner": Answer("self", 0.9)})
    assert len(calls) == 1 and c2["evidence"] == [] and c2["phone"] == "0911222333"


async def test_unclear_phone_sets_hint(crm):
    c = resolve({"fb_id": "fb.unknown"}, crm)
    c2, slots = await turn(c, "0911222333", crm, {"phone_owner": Answer("self", 0.5)})
    assert c2["hint"] == {"kind": "phone_unclear"} and slots == {}


# --- LLM decider ----------------------------------------------------------------------------

class JsonModel(GenericFakeChatModel):
    def bind(self, **kwargs):
        return self


async def test_llm_decider_parses_and_rejects_unknown_labels(crm):
    questions = questions_for(resolve({"phone": SHARED}, crm), False)
    raw = '{"speaker": {"answer": "A", "confidence": 0.9}, "denied_A": {"answer": "no", "confidence": 0.8},' \
          ' "denied_B": {"answer": "maybe", "confidence": 1}}'
    answers = await LLMDecider(JsonModel(messages=iter([AIMessage(raw)]))).ask({}, questions)
    assert answers["speaker"] == Answer("A", 0.9)
    assert answers["denied_A"].p == pytest.approx(0.2)
    assert answers["denied_B"] == UNCLEAR


class SlowModel(JsonModel):
    async def ainvoke(self, *args, **kwargs):
        await asyncio.sleep(1)


async def test_h14_decider_timeout_changes_nothing(crm):
    c = resolve({"phone": SHARED}, crm)
    decider = LLMDecider(SlowModel(messages=iter([])), timeout_s=0.05)
    c2, _ = await identify_turn(c, "cô Loan đây", ASK, crm, decider, turn=2)
    assert c2["status"] == "ambiguous" and c2["customer_id"] == c["customer_id"]


async def test_llm_decider_retries_bad_output_once(crm):
    questions = questions_for(resolve({"phone": SHARED}, crm), 0)
    good = '{"speaker": {"answer": "A", "confidence": 0.9}}'
    decider = LLMDecider(JsonModel(messages=iter([AIMessage("not json"), AIMessage(good)])))
    answers = await decider.ask({}, questions)
    assert answers["speaker"] == Answer("A", 0.9) and decider.failures == 0

    broken = LLMDecider(JsonModel(messages=iter([AIMessage("not json"), AIMessage("[]")])))
    assert (await broken.ask({}, questions))["speaker"] == FAILED and broken.failures == 1


def test_speaker_question_keeps_someone_else_for_an_explicit_denial():
    """dev J117 c2: a message only about the order ("chị có nhắn Zalo hỏi hai áo ... chị lấy nha") was answered
    someone_else 0.9, the customer became unknown and the Call Brief was lost; only a denial or another name counts."""
    from core.identity.decide import LLM_SYSTEM, questions_for
    customer = {"status": "ambiguous", "candidates": [{"customer_id": "C034", "name": "Loan", "honorific": "cô"},
                                                      {"customer_id": "C035", "name": "Dung", "honorific": "chị"}]}
    options = questions_for(customer, phones=0)["speaker"].options
    assert "EXPLICITLY" in options["someone_else"] and "products" in options["unclear"]
    assert "unclear" in LLM_SYSTEM and "J117" in LLM_SYSTEM


def test_a_named_speaker_is_not_vetoed_by_a_noisy_denial_of_the_same_person():
    """dev J117 c2: speaker B 1.0 but denied_A and denied_B both yes: the denials of B contradict the speaker answer."""
    from core.identity import evidence as ev
    from core.identity.decide import Answer
    customer = {"status": "ambiguous", "customer_id": "N-1", "provisional": True, "phone": None, "ruled_out": [],
                "evidence": [], "candidates": [{"customer_id": "C034", "name": "Loan", "honorific": "cô"},
                                                {"customer_id": "C035", "name": "Dung", "honorific": "chị"}]}
    answers = {"speaker": Answer("B", 1.0), "denied_A": Answer("yes", 1.0), "denied_B": Answer("yes", 1.0)}
    new, _ = ev.apply_answers(customer, answers, [], lambda **kw: {"found": False}, turn=2)
    assert new["status"] == "known" and new["customer_id"] == "C035"
