"""Cases from docs/architecture/identity.md, Appendix A (BTC CRM seed)."""

from __future__ import annotations

import pytest

from core.identity import identify_turn, resolve
from core.identity.extract import find_phones, stated_name
from core.loop.tools import load_btc_tools

SHARED = "0958421083"  # C034 cô Loan, C035 chị Dung


@pytest.fixture(scope="module")
def crm():
    return load_btc_tools().crm_get_customer


def test_find_phones_normalizes_separators_and_country_code():
    assert find_phones("sdt minh 0994.893.949 nhe") == ["0994893949"]
    assert find_phones("+84994893949 hoặc 0994 893 949") == ["0994893949"]
    assert find_phones("mã đơn 312456, 20m2") == []


def test_stated_name_ignores_non_names():
    assert stated_name("chị tên Lan nè") == "lan"
    assert stated_name("anh là Tuấn") == "tuan"
    assert stated_name("chị là khách cũ bên em") is None


def test_n1_known_by_caller_phone(crm):
    c = resolve({"phone": "0984726714"}, crm)
    assert (c["status"], c["customer_id"], c["name"], c["source"]) == ("known", "C001", "Hoa", "caller_id")


def test_n3_new_customer_gets_provisional_id_and_keeps_phone(crm):
    c = resolve({"phone": "0900000000"}, crm)
    assert c["status"] == "unknown" and c["customer_id"].startswith("N-") and c["phone"] == "0900000000"


def test_n4_known_by_channel_id(crm):
    c = resolve({"zalo_id": "zalo_hoa73"}, crm)
    assert (c["status"], c["customer_id"], c["source"]) == ("known", "C001", "channel_id")


def test_h2_shared_phone_is_ambiguous_with_names_only(crm):
    c = resolve({"phone": SHARED}, crm)
    assert c["status"] == "ambiguous"
    assert {x["customer_id"] for x in c["candidates"]} == {"C034", "C035"}
    assert all(set(x) == {"customer_id", "name", "honorific"} for x in c["candidates"])  # no sessions/orders


def test_h2b_shared_phone_resolved_by_channel_id(crm):
    c = resolve({"phone": SHARED, "zalo_id": "zalo_dung99"}, crm)
    assert (c["status"], c["customer_id"]) == ("known", "C035")


def test_h2_customer_confirms_name(crm):
    c = resolve({"phone": SHARED}, crm)
    c2, _ = identify_turn(c, "cô Loan đây em", crm)
    assert (c2["status"], c2["customer_id"], c2["merged_from"]) == ("known", "C034", c["customer_id"])


def test_h2c_unanswered_confirmation_fails_closed(crm):
    c = resolve({"phone": SHARED}, crm)
    c, _ = identify_turn(c, "alo shop ơi", crm, agent_has_spoken=False)  # agent has not asked yet
    assert c["status"] == "ambiguous" and c["confirm_attempts"] == 0
    c, _ = identify_turn(c, "ừ em", crm)
    assert c["status"] == "ambiguous" and c["confirm_attempts"] == 1
    c, _ = identify_turn(c, "thì là chị đó", crm)
    assert c["status"] == "unknown" and not c["candidates"] and c["phone"] == SHARED


def test_h1_unknown_fb_then_customer_types_own_phone(crm):
    c = resolve({"fb_id": "fb.hạnh.274"}, crm)  # not in CRM (SAMPLE-04)
    assert c["status"] == "unknown"
    c2, slots = identify_turn(c, "sdt minh 0994893949 de minh goi hotline sau nhe", crm)
    assert (c2["status"], c2["customer_id"], c2["verified"]) == ("known", "C017", False)
    assert c2["merged_from"] == c["customer_id"] and slots == {}


def test_h4_recipient_phone_does_not_change_identity(crm):
    unknown = resolve({"fb_id": "fb.unknown"}, crm)
    c, slots = identify_turn(unknown, "giao cho số 0984726714 của chồng chị nha", crm)
    assert c == unknown and slots == {"delivery_phone": "0984726714"}

    hoa = resolve({"phone": "0984726714"}, crm)
    c, slots = identify_turn(hoa, "em giao về số 0911222333 người nhận là chồng chị", crm)
    assert c == hoa and slots == {"delivery_phone": "0911222333"}


def test_h3_someone_else_on_known_phone(crm):
    hoa = resolve({"phone": "0984726714"}, crm)
    c, _ = identify_turn(hoa, "à anh là chồng chị Hoa", crm)
    assert c["status"] == "mismatch" and c["candidates"][0]["customer_id"] == "C001"

    back, _ = identify_turn(c, "à nhầm, chị Hoa đây em", crm)
    assert (back["status"], back["customer_id"]) == ("known", "C001")

    other, _ = identify_turn(c, "anh tên Tuấn", crm)
    assert other["status"] == "unknown" and other["customer_id"].startswith("N-")


def test_known_customer_is_never_switched_by_a_phone(crm):
    hoa = resolve({"phone": "0984726714"}, crm)
    c, slots = identify_turn(hoa, "số chị là 0994893949 nhé", crm)
    assert c == hoa and slots == {}
