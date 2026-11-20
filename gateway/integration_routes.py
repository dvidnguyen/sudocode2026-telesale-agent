"""Google Calendar / Google Sheets integrations (đề bonus: MCP servers that exist outside the project).

`open_integrations(app, pool)` (lifespan): starts both servers in the background (`core.integrations.google.Google`),
the callback mirror loop (every `SYNC_EVERY_S`, or at once after a booking) and the price check loop. Nothing here
blocks startup or a turn; with no Google settings everything stays off.

Routes: status, run the price check now, sync callbacks now, reset the calendar (supervisor, demo cleanup).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os

from fastapi import APIRouter, Depends, HTTPException, Request

from core.integrations import calendar_sync, price_sheet
from core.integrations.calendar_sync import CallbackHooks, CallbackMirror
from core.integrations.google import Google, configured
from gateway.deps import optional_user, supervisor_or_open

log = logging.getLogger(__name__)
router = APIRouter(prefix="/integrations", tags=["integrations"], dependencies=[Depends(optional_user)])
SYNC_EVERY_S = 15
PRICE_EVERY_S = int(os.environ.get("PRICE_CHECK_MINUTES", "15")) * 60


def _customer_id(app):
    """phone → CRM customer id (None when unknown or shared), through the agent's catalog tools."""
    def lookup(phone: str | None) -> str | None:
        agent = getattr(app.state, "agent", None)
        if agent is None or not phone:
            return None
        found = agent.crm(phone=phone)
        return found.get("customer_id") if found.get("found") and not found.get("ambiguous") else None
    return lookup


async def open_integrations(app, pool) -> None:
    google = Google().start()
    mirror = CallbackMirror(pool, calendar=None, crm=_customer_id(app))
    await mirror.init()
    hooks = CallbackHooks(google, mirror)
    hooks.wake = asyncio.Event()
    app.state.google, app.state.callback_mirror, app.state.callbacks = google, mirror, hooks
    app.state.price_check = None
    app.state.integration_tasks = [asyncio.create_task(_mirror_loop(google, mirror, hooks.wake), name="calendar-mirror"),
                                   asyncio.create_task(_price_loop(app, google), name="price-check")]


async def close_integrations(app) -> None:
    for task in getattr(app.state, "integration_tasks", []) or []:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await task
    google = getattr(app.state, "google", None)
    if google is not None:
        await asyncio.to_thread(google.close)


async def _mirror_loop(google: Google, mirror: CallbackMirror, wake: asyncio.Event) -> None:
    while True:
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(wake.wait(), SYNC_EVERY_S)
        wake.clear()
        if not (calendar_sync.enabled() and google.calendar):
            continue
        mirror.calendar = google.calendar
        try:
            stats = await mirror.sync_once()
            if any(stats.values()):
                log.info("calendar mirror: %s", stats)
        except Exception as exc:
            log.warning("calendar mirror failed: %s", type(exc).__name__)


async def _price_loop(app, google: Google) -> None:
    while True:
        if google.sheet is not None:
            try:
                app.state.price_check = await price_sheet.check(google.sheet)
            except Exception as exc:
                app.state.price_check = {"error": type(exc).__name__}
            await asyncio.sleep(PRICE_EVERY_S)
        else:
            await asyncio.sleep(10)  # server still starting (or off)


def _google(request: Request) -> Google:
    google = getattr(request.app.state, "google", None)
    if google is None:
        raise HTTPException(503, {"code": "integrations_off", "message": "chưa mở phần kết nối Google"})
    return google


async def status(app) -> dict:
    """What the Dashboard shows: which integration is set up / up, callbacks on the calendar, the price check."""
    google = getattr(app.state, "google", None)
    mirror = getattr(app.state, "callback_mirror", None)
    calendar = {"configured": configured()["google_calendar"], "server": (google.status if google else {}).get("google_calendar", "off"),
                "sync": calendar_sync.enabled(), "slot_check": bool(getattr(app.state, "callbacks", None) and app.state.callbacks.check_slots)}
    if mirror is not None:
        with contextlib.suppress(Exception):
            calendar["events"] = await mirror.summary()
    check = getattr(app.state, "price_check", None) or {}
    sheet = {"configured": configured()["google_sheets"], "server": (google.status if google else {}).get("google_sheets", "off"),
             "counts": check.get("counts"), "checked_at": check.get("checked_at"), "error": check.get("error")}
    return {"google_calendar": calendar, "google_sheets": sheet}


@router.get("")
async def get_status(request: Request) -> dict:
    return await status(request.app)


@router.post("/price-check")
async def price_check(request: Request) -> dict:
    google = _google(request)
    if google.sheet is None:
        raise HTTPException(409, {"code": "not_ready", "message": f"Google Sheets chưa sẵn sàng: {google.status}"})
    request.app.state.price_check = await price_sheet.check(google.sheet)
    return request.app.state.price_check


@router.post("/calendar/sync")
async def calendar_sync_now(request: Request) -> dict:
    google = _google(request)
    if not calendar_sync.enabled():
        raise HTTPException(409, {"code": "sync_off", "message": "GOOGLE_CALENDAR_SYNC đang tắt"})
    if google.calendar is None:
        raise HTTPException(409, {"code": "not_ready", "message": f"Google Calendar chưa sẵn sàng: {google.status}"})
    mirror = request.app.state.callback_mirror
    mirror.calendar = google.calendar
    return await mirror.sync_once()


@router.post("/calendar/reset", dependencies=[Depends(supervisor_or_open)])
async def calendar_reset(request: Request) -> dict:
    """Delete the callback events this gateway created (demo cleanup); later bookings sync again."""
    google = _google(request)
    if google.calendar is None:
        raise HTTPException(409, {"code": "not_ready", "message": f"Google Calendar chưa sẵn sàng: {google.status}"})
    mirror = request.app.state.callback_mirror
    mirror.calendar = google.calendar
    return await mirror.reset()
