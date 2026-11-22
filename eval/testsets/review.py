"""Local review page for the labelled scenarios (test set v1 + dev). Standard library only.

    .venv/bin/python -m eval.testsets.review            # http://127.0.0.1:8766

Shows each scenario as BTC's scorer will read it (customer turns, must_not_ask, must_carry_over, success_if,
ground_truth_facts, memory_expectation) next to the evidence each label came from. Decisions go to
`eval/testsets/review_state.json` at once (atomic replace). An approval holds only for the exact labels reviewed
(`spec_hash`, from `_manifest.json`): rebuilding with different labels puts the card back to "cần duyệt lại".
Test v1 counts as frozen when every card in it is approved.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from eval.testsets.build_from_dev import OUT, ROOT, spec_hash

HERE = Path(__file__).resolve().parent
STATE = HERE / "review_state.json"
ACTIONS = {"approve": "approved", "changes": "changes_requested", "reject": "rejected", "reset": "pending"}


def load_state() -> dict:
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}


def save_state(state: dict) -> None:
    fd, tmp = tempfile.mkstemp(dir=HERE, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, STATE)


SETS = {**OUT, "report_v1": HERE / "report_v1"}  # the held-out set, reviewed after it is built


def scenarios(set_name: str) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(SETS[set_name].glob("J*.json"))]


def view() -> dict:
    state = load_state()
    sets = {}
    for name in SETS:
        cards = []
        for scn in scenarios(name):
            h = spec_hash(scn)
            entry = state.get(scn["scenario_id"]) or {}
            status = entry.get("status", "pending")
            if status != "pending" and entry.get("spec_hash") != h:
                status = "stale"
            cards.append({"set": name, "spec_hash": h, "scenario": scn,
                          "review": {"status": status, "history": entry.get("history", [])}})
        sets[name] = cards
    frozen = bool(sets["test_v1"]) and all(c["review"]["status"] == "approved" for c in sets["test_v1"])
    return {"sets": sets, "test_v1_frozen": frozen}


def decide(body: dict) -> dict:
    sid, action = body.get("scenario_id"), body.get("action")
    note, reviewer = (body.get("note") or "").strip(), (body.get("reviewer") or "").strip()
    if action not in ACTIONS:
        raise ValueError(f"unknown action {action!r}")
    if not reviewer:
        raise ValueError("Nhập tên người duyệt trước khi bấm.")
    if action in ("changes", "reject") and not note:
        raise ValueError("Yêu cầu sửa / loại cần ghi lý do.")
    card = next((c for cards in view()["sets"].values() for c in cards if c["scenario"]["scenario_id"] == sid), None)
    if card is None:
        raise ValueError(f"không có kịch bản {sid!r}")
    state = load_state()
    entry = state.setdefault(sid, {"history": []})
    entry.update(status=ACTIONS[action], spec_hash=card["spec_hash"], set=card["set"])
    entry["history"].append({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "by": reviewer,
                             "action": action, "note": note, "spec_hash": card["spec_hash"]})
    save_state(state)
    return {"ok": True, "status": ACTIONS[action]}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, kind: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, data) -> None:
        self._send(code, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        if self.path in ("/", "/index.html"):
            self._send(200, (HERE / "review.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/scenarios":
            try:
                self._json(200, view())
            except Exception as exc:  # a broken file must show, not crash the page
                self._json(500, {"error": f"{type(exc).__name__}: {exc}"})
        else:
            self._send(404, b"not found", "text/plain")

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/api/decision":
            self._send(404, b"not found", "text/plain")
            return
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            self._json(200, decide(body))
        except ValueError as exc:
            self._json(400, {"error": str(exc)})

    def log_message(self, fmt, *args) -> None:  # quiet
        pass


def main() -> None:
    port = int(os.environ.get("REVIEW_PORT", "8766"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Review nhãn: http://127.0.0.1:{port}  (state: {STATE.relative_to(ROOT)})")
    server.serve_forever()


if __name__ == "__main__":
    main()
