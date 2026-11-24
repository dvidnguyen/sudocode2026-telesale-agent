"""Google Calendar / Google Sheets integration: slots, price sheet, the callback mirror (real Postgres), the
`schedule__callback` slot check and the MCP wrappers over in-memory fakes of the two community servers."""

from __future__ import annotations

import json
from datetime import datetime

import pytest

from core.integrations import calendar_sync, price_sheet, slots
from core.integrations.calendar_sync import CallbackHooks, CallbackMirror
from core.integrations.google import Calendar, PriceSheet, values_of
from core.integrations.tests.fakes import fake_calendar, fake_sheets
from core.mcp.client import MCPClient
from core.memory.tests.conftest import schema_uri  # noqa: F401

CAL = "team@group.calendar.google.com"


# --- slots -------------------------------------------------------------------------------------------------------
def test_hours_follow_ln01_ln02():
    assert slots.hours_of(datetime(2026, 10, 15).date()) == (8, 21)  # Thursday
    assert slots.hours_of(datetime(2026, 10, 18).date()) == (9, 18)  # Sunday
    assert slots.hours_of(datetime(2026, 10, 26).date()) is None     # closed (LN-02)
    assert slots.hours_of(datetime(2026, 11, 11).date()) == (7, 23)  # sale day
    assert not slots.open_at(datetime(2026, 10, 15, 20, 50))           # slot would end after 21:00
    assert slots.open_at(datetime(2026, 10, 15, 20, 45))


def test_free_slots_skip_busy_and_closed_times():
    busy = [("2026-10-15T19:00:00+07:00", "2026-10-15T19:30:00+07:00")]
    start = datetime(2026, 10, 15, 19, 0)
    assert not slots.is_free(start, busy)
    assert slots.is_free(start, busy, capacity=2)
    assert slots.free_slots(start, busy) == [datetime(2026, 10, 15, 19, 30), datetime(2026, 10, 15, 19, 45),
                                             datetime(2026, 10, 15, 20, 0)]
    late = slots.free_slots(datetime(2026, 10, 25, 20, 40), [])  # Sunday evening → Tuesday (Monday 26/10 closed)
    assert late[0] == datetime(2026, 10, 27, 8, 0)
    assert slots.local("2026-10-15T12:00:00Z") == datetime(2026, 10, 15, 19, 0)


# --- price sheet -------------------------------------------------------------------------------------------------
def test_seed_rows_cover_every_sellable_sku_with_variant_prices():
    prices = price_sheet.catalog_prices()
    rows = price_sheet.seed_rows(prices)
    assert rows[0] == price_sheet.HEADER and len(rows) == len(prices) + 1
    run = next(r for r in rows if r[0] == "SKU-SN-RUN1-38-DEN")
    assert run[4] == 1290000  # list price + delta 0
    assert price_sheet.compare(rows, prices)["counts"] == {"match": len(prices), "mismatch": 0, "missing": 0,
                                                            "extra": 0, "unreadable": 0}


def test_compare_reports_edits_by_header_name():
    prices = {sku: {"name": sku, "size": "", "color": "", "price": p}
              for sku, p in (("SKU-A", 100000), ("SKU-B", 200000), ("SKU-C", 300000))}
    rows = [["Giá niêm yết (đ)", "SKU"], ["1.500.000đ", "sku-a"], ["", "SKU-B"], ["99", "SKU-X"]]
    out = price_sheet.compare(rows, prices)
    assert out["counts"] == {"match": 0, "mismatch": 1, "missing": 1, "extra": 1, "unreadable": 1}
    assert {r["sku"]: r["status"] for r in out["rows"]} == {"SKU-A": "mismatch", "SKU-B": "unreadable",
                                                            "SKU-X": "extra", "SKU-C": "missing"}


def test_values_of_reads_the_result_shapes():
    assert values_of([["a", 1]]) == [["a", 1]]
    assert values_of({"values": [["a"]]}) == [["a"]]
    assert values_of({"valueRanges": [{"values": [["b"]]}]}) == [["b"]]


# --- MCP wrappers over the fakes ---------------------------------------------------------------------------------
async def test_calendar_and_sheet_wrappers_through_mcp():
    cal_server, cal_state = fake_calendar([("2026-10-15T19:00:00+07:00", "2026-10-15T19:15:00+07:00")])
    sheet_server, sheet_state = fake_sheets()
    with MCPClient({"google_calendar": cal_server, "google_sheets": sheet_server}) as client:
        cal = Calendar(client, CAL)
        assert await cal.busy("2026-10-15T18:00:00", "2026-10-15T21:00:00") == [
            ("2026-10-15T19:00:00+07:00", "2026-10-15T19:15:00+07:00")]
        sheet = PriceSheet(client, "sheet-1")
        await sheet.write(price_sheet.TAB, price_sheet.seed_rows())
        assert "Trang tính1" in sheet_state["tabs"]  # the user's own tab is left alone
        report = await price_sheet.check(sheet)
        assert report["counts"]["mismatch"] == 0 and report["counts"]["missing"] == 0
        sheet_state["tabs"][price_sheet.TAB][1][4] = "1.000đ"
        assert (await price_sheet.check(sheet))["counts"]["mismatch"] == 1


# --- callback mirror (Postgres) ------------------------------------------------------------------------------------
@pytest.fixture
async def mirror_pool(schema_uri):  # noqa: F811
    from core.btc.state import DDL
    from core.memory.db import open_pool

    async with open_pool(uri=schema_uri) as pool:
        async with pool.connection() as conn:
            await conn.execute(DDL)
        yield pool


async def _book(pool, seq: int, cb: dict) -> None:
    async with pool.connection() as conn:
        await conn.execute("INSERT INTO btc_state (kind, seq, data) VALUES ('callback', %s, %s)",
                           (seq, json.dumps(cb, ensure_ascii=False)))


CB1 = {"callback_id": "CB0001", "customer_phone": "0984726714", "callback_at": "2026-10-15T19:00",
       "moved_from": None, "note": "giao về 52 Điện Biên Phủ, gọi 0984726714"}


async def test_mirror_syncs_only_new_callbacks_once_without_free_text(mirror_pool, monkeypatch):
    monkeypatch.setenv("GOOGLE_CALENDAR_SYNC", "on")
    await _book(mirror_pool, 0, {**CB1, "callback_id": "CB0000"})  # booked before the feature was on
    server, state = fake_calendar()
    with MCPClient({"google_calendar": server}) as client:
        mirror = CallbackMirror(mirror_pool, Calendar(client, CAL), crm=lambda phone: "C001")
        await mirror.init()
        assert await mirror.sync_once() == {"synced": 0, "moved": 0, "errors": 0}  # watermark set now
        await _book(mirror_pool, 1, CB1)
        assert (await mirror.sync_once())["synced"] == 1
        assert (await mirror.sync_once())["synced"] == 0  # once
        (event,) = state["events"].values()
        assert event["start"] == "2026-10-15T19:00:00" and event["end"] == "2026-10-15T19:15:00"
        text = event["summary"] + event["description"]
        assert "C001" in text and "***6714" in text and "0984726714" not in text and "Điện Biên Phủ" not in text

        # same call, new time: the first event moves
        await _book(mirror_pool, 2, {**CB1, "callback_id": "CB0002", "callback_at": "2026-10-15T20:00"})
        mirror.replaces["CB0002"] = "CB0001"
        assert (await mirror.sync_once())["moved"] == 1
        (event,) = state["events"].values()
        assert event["start"] == "2026-10-15T20:00:00"
        assert await mirror.summary() == {"synced": 1, "moved": 1, "failed": 0, "retrying": 0}

        # demo reset: our events are deleted; a new CB0001 after a BTC reset is a new callback
        assert (await mirror.reset())["deleted"] == 1 and state["events"] == {}
        await _book(mirror_pool, 3, CB1)
        assert (await mirror.sync_once())["synced"] == 1


async def test_mirror_retries_a_failed_create_and_a_crash_does_not_duplicate(mirror_pool):
    class Flaky:
        def __init__(self):
            self.created, self.fail = {}, True

        async def create(self, event_id, **fields):
            if self.fail:
                self.fail = False
                raise TimeoutError
            if event_id in self.created:
                return {"error": "409 already exists"}
            self.created[event_id] = fields
            return {"event": {"id": event_id}}

    mirror = CallbackMirror(mirror_pool, Flaky())
    await mirror.init()
    await mirror.pending()  # watermark
    await _book(mirror_pool, 1, CB1)
    assert (await mirror.sync_once())["errors"] == 1
    assert (await mirror.sync_once())["synced"] == 1
    assert calendar_sync.event_id("CB0001@x") == calendar_sync.event_id("CB0001@x")
    assert set(calendar_sync.event_id("CB0001@x")) <= set("0123456789abcdefghijklmnopqrstuv")


# --- schedule__callback slot check ---------------------------------------------------------------------------------
async def test_a_full_slot_asks_the_customer_and_a_kept_time_is_booked():
    from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

    from core.agent.graph import build_graph
    from core.agent.tests.test_graph import HOA, FakeDecider, FakeToolModel

    server, _ = fake_calendar([("2026-10-15T19:00:00+07:00", "2026-10-15T19:15:00+07:00")])
    booked = []

    class Hooks(CallbackHooks):
        def booked(self, callback_id, replaces=None):
            booked.append((callback_id, replaces))

    def call(at):
        return AIMessage("", tool_calls=[{"name": "schedule__callback", "args": {"callback_at": at}, "id": f"c-{at}"}])

    with MCPClient({"google_calendar": server}) as client:
        hooks = Hooks()
        hooks.google = type("G", (), {"calendar": Calendar(client, CAL)})()
        from core.agent.tools import build_tools, in_memory_client

        tools = build_tools(in_memory_client(), callbacks=hooks)
        model = FakeToolModel(messages=iter([call("2026-10-15T19:00"), call("2026-10-15T19:00"),
                                                    call("2026-10-15T19:30"), AIMessage("xong")]))
        out = await build_graph(model=model, tools=tools, decider=FakeDecider()).ainvoke(
            {"messages": [HumanMessage("7h tối gọi anh")], "on": "2026-10-15", "customer": HOA})
    results = [json.loads(m.content) for m in out["messages"] if isinstance(m, ToolMessage)]
    assert results[0]["error"] == "slot_busy" and results[0]["free"][0] == "2026-10-15T19:15"
    assert results[1]["callback_id"]  # the customer kept 19:00 after hearing it is full
    assert results[2]["callback_id"] and booked == [(results[1]["callback_id"], None),
                                                    (results[2]["callback_id"], results[1]["callback_id"])]


async def test_the_guard_does_not_force_a_booking_after_slot_busy():
    from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

    from core.agent.nodes import make_guard

    msgs = [HumanMessage("7h tối gọi anh"),
            AIMessage("", tool_calls=[{"name": "schedule__callback", "args": {"callback_at": "2026-10-15T19:00"}, "id": "c1"}]),
            ToolMessage('{"error": "slot_busy", "free": ["2026-10-15T19:15"]}', tool_call_id="c1", name="schedule__callback"),
            AIMessage("Dạ em đã đặt lịch gọi lại cho anh lúc 7h15 rồi ạ.")]
    out = await make_guard()({"messages": msgs})
    assert out["guard_note"] and out["guard_force_tool"] == ""
