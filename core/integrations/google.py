"""Google Calendar and Google Sheets through community MCP servers, with a service account (`.env`).

- Google Calendar: `@cocal/google-calendar-mcp` (github.com/nspady/google-calendar-mcp), env
  `GOOGLE_SERVICE_ACCOUNT_KEY`; the calendar `GOOGLE_CALENDAR_ID` is shared with the service account.
- Google Sheets: `mcp-google-sheets` (github.com/xing5/mcp-google-sheets), env `SERVICE_ACCOUNT_PATH`; the price
  sheet `GOOGLE_PRICE_SHEET_ID` is shared with the service account (Editor).

Versions are pinned and only the tools used are enabled (`manage-accounts` is always on in the Calendar server; it
is never called). `Google` holds one background `MCPClient` for both; `calendar` / `sheet` are None until it is up.
"""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
import threading
from dataclasses import dataclass, field

from mcp import StdioServerParameters

from core.mcp.client import MCPClient

log = logging.getLogger(__name__)

CALENDAR = "google_calendar"
SHEETS = "google_sheets"
CALENDAR_PACKAGE = "@cocal/google-calendar-mcp@2.8.1"
SHEETS_PACKAGE = "mcp-google-sheets@0.6.3"
CALENDAR_TOOLS = ("get-freebusy", "create-event", "update-event", "delete-event", "list-events")
SHEETS_TOOLS = ("list_sheets", "get_sheet_data", "create_sheet", "update_cells")
TIMEZONE = "Asia/Ho_Chi_Minh"
START_TIMEOUT_S = 180  # first `npx` / `uvx` run downloads the package


def _env(*keys: str) -> dict[str, str]:
    return {k: os.environ[k] for k in ("PATH", "HOME", *keys) if os.environ.get(k)}


def calendar_spec() -> StdioServerParameters | None:
    """Google Calendar MCP server, or None when the key or calendar is not configured or `npx` is missing."""
    npx = shutil.which("npx")
    if not (npx and os.environ.get("GOOGLE_SERVICE_ACCOUNT_KEY") and os.environ.get("GOOGLE_CALENDAR_ID")):
        return None
    return StdioServerParameters(command=npx, args=["-y", CALENDAR_PACKAGE, "start", "--enable-tools",
                                                    ",".join(CALENDAR_TOOLS)], env=_env("GOOGLE_SERVICE_ACCOUNT_KEY"))


def sheets_spec() -> StdioServerParameters | None:
    """Google Sheets MCP server (mcp < 2: its 0.6.x code breaks on mcp 2.x), or None when not configured."""
    uvx = shutil.which("uvx")
    if not (uvx and os.environ.get("SERVICE_ACCOUNT_PATH") and os.environ.get("GOOGLE_PRICE_SHEET_ID")):
        return None
    return StdioServerParameters(command=uvx, args=["--with", "mcp<2", SHEETS_PACKAGE, "--include-tools",
                                                    ",".join(SHEETS_TOOLS)], env=_env("SERVICE_ACCOUNT_PATH"))


def configured() -> dict[str, bool]:
    """Which integrations have their settings (never the values)."""
    return {CALENDAR: calendar_spec() is not None, SHEETS: sheets_spec() is not None}


class Calendar:
    """The team callback calendar (`GOOGLE_CALENDAR_ID`)."""

    def __init__(self, client: MCPClient, calendar_id: str, server: str = CALENDAR):
        self._c, self.id, self._s = client, calendar_id, server

    async def busy(self, start: str, end: str, timeout_s: float = 3.0) -> list[tuple[str, str]]:
        """[(start, end)] busy intervals between local times `start` / `end` ('YYYY-MM-DDTHH:MM:SS')."""
        data = await self._c.call(self._s, "get-freebusy", {"calendars": [{"id": self.id}], "timeMin": start,
                                                             "timeMax": end, "timeZone": TIMEZONE}, timeout_s=timeout_s)
        if data.get("error"):
            raise RuntimeError(str(data["error"]))
        cal = (data.get("calendars") or {}).get(self.id) or {}
        return [(b["start"], b["end"]) for b in cal.get("busy") or []]

    async def create(self, event_id: str, summary: str, description: str, start: str, end: str,
                     timeout_s: float = 30.0) -> dict:
        return await self._c.call(self._s, "create-event", {
            "calendarId": self.id, "eventId": event_id, "summary": summary, "description": description,
            "start": start, "end": end, "timeZone": TIMEZONE}, timeout_s=timeout_s)

    async def move(self, event_id: str, start: str, end: str, summary: str, timeout_s: float = 30.0) -> dict:
        return await self._c.call(self._s, "update-event", {
            "calendarId": self.id, "eventId": event_id, "start": start, "end": end, "summary": summary,
            "timeZone": TIMEZONE}, timeout_s=timeout_s)

    async def delete(self, event_id: str, timeout_s: float = 30.0) -> dict:
        return await self._c.call(self._s, "delete-event", {"calendarId": self.id, "eventId": event_id},
                                  timeout_s=timeout_s)


class PriceSheet:
    """The price list spreadsheet (`GOOGLE_PRICE_SHEET_ID`)."""

    def __init__(self, client: MCPClient, sheet_id: str, server: str = SHEETS):
        self._c, self.id, self._s = client, sheet_id, server

    async def tabs(self) -> list[str]:
        data = await self._c.call(self._s, "list_sheets", {"spreadsheet_id": self.id}, timeout_s=60)
        if isinstance(data, list):
            return [str(t) for t in data]
        found = data.get("result") or data.get("sheets") or ([data["text"]] if data.get("text") else [])
        return [str(t) for t in found]

    async def read(self, tab: str) -> list[list]:
        data = await self._c.call(self._s, "get_sheet_data", {"spreadsheet_id": self.id, "sheet": tab}, timeout_s=60)
        return values_of(data)

    async def write(self, tab: str, rows: list[list]) -> dict:
        if tab not in await self.tabs():
            await self._c.call(self._s, "create_sheet", {"spreadsheet_id": self.id, "title": tab}, timeout_s=60)
        last = chr(ord("A") + max(len(r) for r in rows) - 1)
        return await self._c.call(self._s, "update_cells", {"spreadsheet_id": self.id, "sheet": tab,
                                                             "range": f"A1:{last}{len(rows)}", "data": rows}, timeout_s=120)


def values_of(data) -> list[list]:
    """Rows from a `get_sheet_data` result (a bare 2D list, or {"values": [...]}, or the API's valueRanges shape)."""
    if isinstance(data, list):
        return [list(r) for r in data]
    if not isinstance(data, dict):
        return []
    if isinstance(data.get("values"), list):
        return [list(r) for r in data["values"]]
    for key in ("result", "valueRanges", "data"):
        inner = data.get(key)
        if isinstance(inner, list) and inner and isinstance(inner[0], dict):
            return values_of(inner[0])
        if isinstance(inner, (list, dict)):
            return values_of(inner)
    return []


@dataclass
class Google:
    """Background holder: `start()` returns at once; `calendar` / `sheet` appear when the servers are up."""

    calendar: Calendar | None = None
    sheet: PriceSheet | None = None
    status: dict = field(default_factory=dict)  # server → "off" | "starting" | "ready" | "error: <type>"

    def start(self) -> Google:
        specs = {name: spec for name, spec in ((CALENDAR, calendar_spec()), (SHEETS, sheets_spec())) if spec}
        self.status = {CALENDAR: "off", SHEETS: "off"} | {name: "starting" for name in specs}
        if specs:
            threading.Thread(target=self._connect, args=(specs,), name="google-mcp", daemon=True).start()
        return self

    def _connect(self, specs: dict) -> None:
        for name, spec in specs.items():  # one client per server: a failure of one leaves the other usable
            client = MCPClient({name: spec}, timeout_s=30)
            try:
                client.start()
            except Exception as exc:
                self.status[name] = f"error: {type(exc).__name__}"
                log.warning("%s MCP server did not start: %s", name, type(exc).__name__)
                continue
            self.status[name] = "ready"
            if name == CALENDAR:
                self.calendar = Calendar(client, os.environ["GOOGLE_CALENDAR_ID"])
            else:
                self.sheet = PriceSheet(client, os.environ["GOOGLE_PRICE_SHEET_ID"])

    def close(self) -> None:
        for part in (self.calendar, self.sheet):
            if part is not None:
                part._c.close()

    async def wait(self, timeout_s: float = START_TIMEOUT_S) -> None:
        """Until no server is still starting (CLI / tests)."""
        for _ in range(int(timeout_s * 4)):
            if "starting" not in self.status.values():
                return
            await asyncio.sleep(0.25)
