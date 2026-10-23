"""Process-local memory fixture, deliberately independent of LangGraph checkpoints."""
from copy import deepcopy

from mcp.server.fastmcp import FastMCP

server = FastMCP("mcp-memory-mock")
records: dict[str, dict[str, dict]] = {}


@server.tool(name="memory.read")
def read(customer_id: str, session_id: str, cross_session: bool = True) -> dict:
    sessions = records.get(customer_id, {})
    selected = {k: v for k, v in sessions.items() if cross_session or k == session_id}
    facts = {}
    for value in selected.values():
        for w in value["writes"]:
            if w["op"] == "delete":
                facts.pop(w["key"], None)
            else:
                facts[w["key"]] = w
    return deepcopy({"facts": facts, "sessions": [{"session_id": k, **v} for k, v in selected.items()], "mock": True})


@server.tool(name="memory.write")
def write(customer_id: str, session_id: str, writes: list[dict], messages: list[dict], metadata: dict | None = None) -> dict:
    record = records.setdefault(customer_id, {}).setdefault(session_id, {"writes": [], "messages": [], "ended": False})
    record["writes"].extend(deepcopy(writes))
    record["messages"] = deepcopy(messages)
    metadata = metadata or {}
    record["date"] = metadata.get("on", "")
    record["channel"] = metadata.get("channel", "hotline")
    return {"ok": True, "count": len(writes)}


@server.tool(name="memory.end_session")
def end_session(session_id: str) -> dict:
    count = 0
    for sessions in records.values():
        if session_id in sessions:
            record = sessions[session_id]
            record["ended"] = True
            record["summary"] = " ".join(m["content"] for m in record["messages"][-4:])[:800]
            count += 1
    return {"ok": True, "closed": count}


def main():
    import logging
    logging.getLogger("mcp").setLevel(logging.WARNING)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
