"""In-memory stand-ins for the two community servers: same tool names and result shapes (tests only)."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP


def fake_calendar(busy: list[tuple[str, str]] | None = None) -> tuple[FastMCP, dict]:
    """Google Calendar MCP fake; `state["events"]`: event id → args of the last create / update."""
    state: dict = {"events": {}, "busy": list(busy or []), "calls": []}
    mcp = FastMCP("fake-google-calendar")

    @mcp.tool(name="get-freebusy")
    def freebusy(calendars: list, timeMin: str, timeMax: str, timeZone: str | None = None) -> dict:
        state["calls"].append(("get-freebusy", timeMin, timeMax))
        cal = calendars[0]["id"]
        return {"timeMin": timeMin, "timeMax": timeMax,
                "calendars": {cal: {"busy": [{"start": s, "end": e} for s, e in state["busy"]]}}}

    @mcp.tool(name="create-event")
    def create(calendarId: str, summary: str, start: str, end: str, eventId: str | None = None,
               description: str | None = None, timeZone: str | None = None) -> dict:
        state["calls"].append(("create-event", eventId))
        if eventId in state["events"]:
            return {"error": "409 already exists"}
        state["events"][eventId] = {"summary": summary, "description": description, "start": start, "end": end}
        return {"event": {"id": eventId}}

    @mcp.tool(name="update-event")
    def update(calendarId: str, eventId: str, start: str | None = None, end: str | None = None,
               summary: str | None = None, timeZone: str | None = None) -> dict:
        state["calls"].append(("update-event", eventId))
        state["events"][eventId].update({k: v for k, v in (("start", start), ("end", end), ("summary", summary)) if v})
        return {"event": {"id": eventId}}

    @mcp.tool(name="delete-event")
    def delete(calendarId: str, eventId: str) -> dict:
        state["calls"].append(("delete-event", eventId))
        return {"deleted": state["events"].pop(eventId, None) is not None}

    return mcp, state


def fake_sheets(tabs: dict[str, list[list]] | None = None) -> tuple[FastMCP, dict]:
    """Google Sheets MCP fake; `state["tabs"]`: tab → rows."""
    state: dict = {"tabs": {"Trang tính1": []} | (tabs or {})}
    mcp = FastMCP("fake-google-sheets")

    @mcp.tool(name="list_sheets")
    def list_sheets(spreadsheet_id: str) -> list[str]:
        return list(state["tabs"])

    @mcp.tool(name="create_sheet")
    def create_sheet(spreadsheet_id: str, title: str) -> dict:
        state["tabs"][title] = []
        return {"title": title}

    @mcp.tool(name="update_cells")
    def update_cells(spreadsheet_id: str, sheet: str, range: str, data: list) -> dict:
        state["tabs"][sheet] = [list(r) for r in data]
        return {"updatedCells": sum(len(r) for r in data)}

    @mcp.tool(name="get_sheet_data")
    def get_sheet_data(spreadsheet_id: str, sheet: str, range: str | None = None) -> dict:
        return {"spreadsheetId": spreadsheet_id, "valueRanges": [{"range": sheet, "values": state["tabs"][sheet]}]}

    return mcp, state
