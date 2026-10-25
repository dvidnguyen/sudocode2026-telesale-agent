"""Memory mock for the harness; replace here when integrating team memory."""
from copy import deepcopy


class MockMemory:
    def __init__(self):
        self.records: dict[str, dict[str, dict]] = {}

    async def read(self, customer_id, session_id, cross_session=True):
        sessions = self.records.get(customer_id, {})
        selected = {k: v for k, v in sessions.items() if cross_session or k == session_id}
        facts = {}
        for record in selected.values():
            for write in record["writes"]:
                if write["op"] == "delete":
                    facts.pop(write["key"], None)
                else:
                    facts[write["key"]] = write
        return deepcopy({"facts": facts, "sessions": [{"session_id": k, **v} for k, v in selected.items()], "mock": True})

    async def write(self, customer_id, session_id, writes, messages, metadata=None):
        record = self.records.setdefault(customer_id, {}).setdefault(session_id, {"writes": [], "messages": [], "ended": False})
        record["writes"].extend(deepcopy(writes))
        record["messages"] = deepcopy(messages)
        metadata = metadata or {}
        record["date"] = metadata.get("on", "")
        record["channel"] = metadata.get("channel", "hotline")
        return {"ok": True, "count": len(writes)}

    async def end_session(self, session_id):
        count = 0
        for sessions in self.records.values():
            if session_id in sessions:
                record = sessions[session_id]
                record["ended"] = True
                record["summary"] = " ".join(m["content"] for m in record["messages"][-4:])[:800]
                count += 1
        return {"ok": True, "closed": count}
