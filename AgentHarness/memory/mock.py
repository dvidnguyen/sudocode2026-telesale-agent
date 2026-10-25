"""Process-local memory with ordered, idempotent events and a stable JSON contract."""

import hashlib
import json
from copy import deepcopy
from datetime import datetime, timezone

from AgentHarness.memory.models import MemoryResult, MemorySession, MemoryWrite


class MockMemory:
    def __init__(self):
        self.records: dict[str, dict[str, dict]] = {}
        self.events: dict[str, dict] = {}

    async def read(self, customer_id, session_id, cross_session=True):
        sessions = self.records.get(customer_id, {})
        selected = {
            key: value
            for key, value in sessions.items()
            if cross_session or key == session_id
        }
        events = sorted(
            (event for session in selected.values() for event in session["writes"]),
            key=lambda event: event["sequence"],
        )
        facts = {}
        for event in events:
            if event["op"] == "delete":
                facts.pop(event["key"], None)
            else:
                facts[event["key"]] = event
        result = MemoryResult.model_validate(
            {
                "facts": facts,
                "sessions": [
                    {"session_id": key, **value} for key, value in selected.items()
                ],
                "mock": True,
            }
        )
        return result.model_dump(mode="json")

    def _event(self, customer_id, session_id, write, metadata):
        payload = {"source": "mock", "on": metadata.get("on"), **write}
        payload.setdefault("customer_id", customer_id)
        payload.setdefault("source_session_id", session_id)
        event = MemoryWrite.model_validate(payload).model_dump(mode="json")
        if (
            event["customer_id"] != customer_id
            or event["source_session_id"] != session_id
        ):
            raise ValueError("Memory event identity mismatch")
        identity = json.dumps([metadata.get("request_id"), event], sort_keys=True)
        digest = hashlib.sha256(identity.encode()).hexdigest()
        # Opaque identifiers must not resemble phone/account numbers to redaction.
        generated_id = "mem_" + "_".join(
            digest[index : index + 8] for index in range(0, len(digest), 8)
        )
        event["event_id"] = event["event_id"] or generated_id
        return event

    async def write(self, customer_id, session_id, writes, messages, metadata=None):
        metadata = metadata or {}
        header = MemorySession(
            session_id=session_id,
            messages=messages,
            date=metadata.get("on"),
            channel=metadata.get("channel", "hotline"),
        )
        batch = {}
        for write in writes:
            event = self._event(customer_id, session_id, write, metadata)
            previous = batch.get(event["event_id"]) or self.events.get(
                event["event_id"]
            )
            if previous:
                comparable = {
                    **previous,
                    "sequence": event["sequence"],
                    "occurred_at": event["occurred_at"],
                }
                if comparable != event:
                    return {"error": "event_id_conflict"}
            batch[event["event_id"]] = event
        record = self.records.setdefault(customer_id, {}).setdefault(
            session_id,
            {
                "writes": [],
                "messages": [],
                "ended": False,
                "summary": "Lịch sử từ bộ nhớ mock",
            },
        )
        count = 0
        for event_id, event in batch.items():
            if event_id in self.events:
                continue
            event["sequence"] = len(self.events) + 1
            event["occurred_at"] = (
                event["occurred_at"] or datetime.now(timezone.utc).isoformat()
            )
            self.events[event_id] = deepcopy(event)
            record["writes"].append(deepcopy(event))
            count += 1
        record.update(
            messages=deepcopy(header.messages),
            date=header.date.isoformat() if header.date else None,
            channel=header.channel,
        )
        return {"ok": True, "count": count}

    async def end_session(self, session_id):
        count = 0
        for sessions in self.records.values():
            if session_id in sessions:
                record = sessions[session_id]
                record["ended"] = True
                record["summary"] = " ".join(
                    message["content"] for message in record["messages"][-4:]
                )[:800]
                count += 1
        return {"ok": True, "closed": count}
