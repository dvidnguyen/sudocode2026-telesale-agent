import pytest

from core.memory.db import connect
from core.memory.episodic.store import EpisodeStore
from core.memory.profile.store import ProfileStore


@pytest.fixture
def conn():
    c = connect(":memory:")
    yield c
    c.close()


# --- profile ---


def test_profile_rejects_unknown_key(conn):
    with pytest.raises(ValueError):
        ProfileStore(conn).set("C001", "favorite_food", "phở", "2026-01-10")


def test_profile_same_value_is_noop(conn):
    store = ProfileStore(conn)
    a = store.set("C001", "honorific", "anh", "2026-01-10")
    b = store.set("C001", "honorific", "anh", "2026-02-10")
    assert a == b
    assert len(store.history("C001", "honorific")) == 1


def test_profile_new_value_supersedes_old(conn):
    store = ProfileStore(conn)
    old = store.set("C001", "address", "Q.7", "2026-01-10", session_id="S001")
    new = store.set("C001", "address", "Thủ Đức", "2026-09-02", session_id="S005")

    history = store.history("C001", "address")
    assert [h["value"] for h in history] == ["Q.7", "Thủ Đức"]
    assert history[0]["superseded_by"] == new and history[1]["superseded_by"] is None

    current = store.current("C001", "2026-09-02")
    assert [(f["key"], f["value"]) for f in current] == [("address", "Thủ Đức")]
    assert old != new


def test_profile_ttl_marks_stale(conn):
    store = ProfileStore(conn)
    store.set("C001", "address", "Q.7", "2026-01-01")
    store.set("C001", "honorific", "anh", "2026-01-01")

    facts = {f["key"]: f for f in store.current("C001", "2026-09-01")}
    assert facts["address"]["stale"] is True  # 243 days > 180
    assert facts["honorific"]["stale"] is False  # no TTL
    assert facts["address"]["age_days"] == 243


def test_profile_hides_facts_after_call_date(conn):
    store = ProfileStore(conn)
    store.set("C001", "address", "Q.7", "2026-05-01")
    assert store.current("C001", "2026-04-01") == []


def test_profile_forget(conn):
    store = ProfileStore(conn)
    store.set("C001", "address", "Q.7", "2026-01-10")
    store.set("C001", "address", "Thủ Đức", "2026-02-10")
    store.set("C001", "honorific", "chị", "2026-01-10")
    store.set("C002", "honorific", "anh", "2026-01-10")

    assert store.forget("C001", "address") == 2
    assert store.forget("C001") == 1
    assert len(store.current("C002", "2026-03-01")) == 1


# --- episodic ---


def test_episode_validates_channel_and_outcome(conn):
    store = EpisodeStore(conn)
    with pytest.raises(ValueError):
        store.open("S001", "C001", "zalo", "2026-01-10")
    store.open("S001", "C001", "zalo_oa", "2026-01-10")
    with pytest.raises(ValueError):
        store.close("S001", "tóm tắt", "done")
    assert store.close("S001", "tóm tắt", "hen_goi_lai") is True
    assert store.recent("C001")[0]["outcome"] == "hen_goi_lai"


def test_episode_open_twice_is_noop(conn):
    store = EpisodeStore(conn)
    store.open("S001", "C001", "hotline", "2026-01-10")
    store.open("S001", "C001", "hotline", "2026-01-10")
    assert len(store.recent("C001")) == 1


def test_event_needs_open_episode_and_known_type(conn):
    store = EpisodeStore(conn)
    with pytest.raises(ValueError):
        store.add_event("S001", "price_quoted", {}, source="tool")
    store.open("S001", "C001", "hotline", "2026-01-10")
    with pytest.raises(ValueError):
        store.add_event("S001", "something_else", {}, source="tool")
    with pytest.raises(ValueError):
        store.add_event("S001", "price_quoted", {}, source="guess")


def test_event_copies_episode_fields_and_strips_internal(conn):
    store = EpisodeStore(conn)
    store.open("S001", "C001", "hotline", "2026-01-10")
    store.add_event(
        "S001",
        "price_quoted",
        {"sku": "BED-01", "price_vnd": 5_000_000, "_internal_price_floor_vnd": 4_200_000,
         "items": [{"sku": "X", "_cost": 1}]},
        source="tool",
        turn=3,
    )
    (event,) = store.session_events("S001")
    assert event["customer_id"] == "C001" and event["channel"] == "hotline"
    assert event["call_date"] == "2026-01-10" and event["turn"] == 3
    assert event["payload"] == {"sku": "BED-01", "price_vnd": 5_000_000, "items": [{"sku": "X"}]}


def test_open_items_closed_across_calls(conn):
    store = EpisodeStore(conn)
    store.open("S001", "C001", "hotline", "2026-01-10")
    blocker = store.add_event("S001", "blocker_raised", {"text": "chờ vợ đồng ý"}, source="llm")
    store.add_event("S001", "question_open", {"text": "có giao Thủ Đức không"}, source="llm")
    assert len(store.open_items("C001")) == 2

    store.open("S002", "C001", "zalo_oa", "2026-01-20")
    store.add_event("S002", "blocker_resolved", {}, source="llm", ref_event_id=blocker)
    assert [e["type"] for e in store.open_items("C001")] == ["question_open"]


def test_closing_event_must_reference_matching_type_and_customer(conn):
    store = EpisodeStore(conn)
    store.open("S001", "C001", "hotline", "2026-01-10")
    store.open("S002", "C002", "hotline", "2026-01-10")
    question = store.add_event("S001", "question_open", {}, source="llm")
    other = store.add_event("S002", "blocker_raised", {}, source="llm")

    with pytest.raises(ValueError):
        store.add_event("S001", "blocker_resolved", {}, source="llm")  # no ref
    with pytest.raises(ValueError):
        store.add_event("S001", "blocker_resolved", {}, source="llm", ref_event_id=question)  # wrong type
    with pytest.raises(ValueError):
        store.add_event("S001", "blocker_resolved", {}, source="llm", ref_event_id=other)  # other customer


def test_episode_forget_cascades_events(conn):
    store = EpisodeStore(conn)
    store.open("S001", "C001", "hotline", "2026-01-10")
    store.add_event("S001", "product_advised", {"sku": "BED-01"}, source="tool")
    assert store.forget("C001") == 1
    assert store.events("C001") == []
