"""Local review page for draft journeys (and later, labels). Standard library only.

    .venv/bin/python eval/review/server.py            # http://127.0.0.1:8765

Every decision is written at once to `eval/review/journeys.json` (atomic replace), so closing the tab or the
server never loses work. An approval holds only for the exact spec that was reviewed (`spec_hash`): editing a
journey in `data/journey_drafts.json` after approval puts it back to "cần duyệt lại".
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "BTC-Data-Vong1-TEAMS")]

from simulator.journey_drafts import build  # noqa: E402

HERE = Path(__file__).resolve().parent
STATE = HERE / "journeys.json"
ACTIONS = {"approve": "approved", "changes": "changes_requested", "reject": "rejected", "reset": "pending"}


def load_state() -> dict:
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}


def save_state(state: dict) -> None:
    fd, tmp = tempfile.mkstemp(dir=HERE, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, STATE)


def load_generated() -> dict:
    """Self-check report of generated candidates ({journey_id: row}) from REVIEW_CANDIDATES (a cand_report.json:
    issues, planned vs actual outcome, transcript per call); empty when the variable is not set."""
    path = os.environ.get("REVIEW_CANDIDATES")
    if not path or not Path(path).exists():
        return {}
    return {r["journey_id"]: r for r in json.loads(Path(path).read_text(encoding="utf-8"))["rows"]}


def view() -> dict:
    """Cards with their review status; a stale approval (spec edited afterwards) shows as `stale`.
    Cards of generated candidates also carry `generated` (self-check result + transcript)."""
    built, state, generated = build(), load_state(), load_generated()
    for card in built["cards"]:
        entry = state.get(card["journey_id"]) or {}
        status = entry.get("status", "pending")
        if status != "pending" and entry.get("spec_hash") != card["spec_hash"]:
            status = "stale"
        card["review"] = {"status": status, "history": entry.get("history", [])}
        if card["journey_id"] in generated:
            card["generated"] = generated[card["journey_id"]]
    built.pop("rows")
    return built


def decide(body: dict) -> dict:
    journey_id, action = body.get("journey_id"), body.get("action")
    note, reviewer = (body.get("note") or "").strip(), (body.get("reviewer") or "").strip()
    if action not in ACTIONS:
        raise ValueError(f"unknown action {action!r}")
    if not reviewer:
        raise ValueError("Nhập tên người duyệt trước khi bấm.")
    if action in ("changes", "reject") and not note:
        raise ValueError("Yêu cầu sửa / loại cần ghi lý do.")
    card = next((c for c in build()["cards"] if c["journey_id"] == journey_id), None)
    if card is None:
        raise ValueError(f"không có journey {journey_id!r}")
    if action == "approve" and not card["valid"]:
        raise ValueError("Journey còn lỗi kiểm tự động, không duyệt được.")
    state = load_state()
    entry = state.setdefault(journey_id, {"history": []})
    entry.update(status=ACTIONS[action], spec_hash=card["spec_hash"])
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
            self._send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/journeys":
            try:
                self._json(200, view())
            except Exception as exc:  # a broken spec file must show, not crash the page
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
    port = int(os.environ.get("REVIEW_PORT", "8765"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Review: http://127.0.0.1:{port}  (state: {STATE.relative_to(ROOT)})")
    server.serve_forever()


if __name__ == "__main__":
    main()
