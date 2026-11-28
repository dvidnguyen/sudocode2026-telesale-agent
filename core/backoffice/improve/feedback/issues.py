"""C.5 issue queue: one JSON line per event a person should review (open → triaged → approved / rejected →
applied → verified, docs/plan-tracking/m1/c5-cai-tien.md). Raised by `CallAgent` at the end of a turn.

Sources:
- `approve:block_final`: the model called `order__create` twice in a turn and Jev refused both (the turn ended
  with the fixed reply). Either the model pushes orders the customer did not agree to (prompt / tool description)
  or Jev refuses a real agreement (judge input / threshold) or the scenario label is wrong: the reviewer decides.

Only masked text goes in: phones become [PHONE], addresses the call knows become [ADDRESS], tool args are the
judge's whitelist (no address, no phone). The file is local (`logs/` is not committed).
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from core.agent.judge.state import scrub_address
from core.observability.tracing import scrub

ROOT = Path(__file__).resolve().parents[4]
ISSUES_FILE = Path(os.environ.get("HARNESS_C5_ISSUES", ROOT / "logs" / "c5_issues.jsonl"))
CATEGORIES = ("prompt", "tool_description", "judge_input", "judge_threshold", "label_error", "knowledge_gap",
              "retrieval", "handoff", "unclear")


def block_final_issue(session_id: str, turn: int, customer_text: str, heard: str, events: list[dict],
                      addresses: tuple[str, ...] = (), revision: str = "") -> dict | None:
    """Ticket for a turn whose `order__create` was refused twice (`judge_events` action `block_final`), or None."""
    final = [e for e in events if (e.get("decision") or {}).get("action") == "block_final"]
    if not final:
        return None
    mask = lambda text: scrub(scrub_address(text or "", addresses))  # noqa: E731
    tools = sorted({e.get("tool") for e in final})
    key = f"{session_id}|{turn}|{'|'.join(tools)}"
    return {
        "id": hashlib.sha1(key.encode()).hexdigest()[:12],
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "approve:block_final", "status": "open", "severity": "medium",
        "trace": {"session_id": session_id, "langsmith_thread": session_id, "turn": turn, "revision": revision,
                  "judge_version": final[-1].get("version"), "judge_model": final[-1].get("model")},
        "evidence": {
            "customer_said": mask(customer_text) or "(lượt chốt: khách không nói gì)",
            "customer_heard": mask(heard),
            "refused_calls": [{"tool": e.get("tool"), "answers": e.get("answers"), "decision": e.get("decision"),
                               "judge_state": scrub(e.get("state"))} for e in events
                              if (e.get("decision") or {}).get("action") in ("block", "block_final")],
        },
        "proposed_category": None,  # set by the reviewer, one of CATEGORIES
        "candidates": ["prompt", "tool_description", "judge_input", "label_error"],
        "impact": "Không tạo đơn: lượt kết thúc bằng câu cố định. Nếu khách thật sự muốn mua thì mất đơn; nếu không "
                  "thì model đang cố tạo đơn khách không đồng ý.",
        "review": {"decision": None, "reason": None, "reviewer": None, "decided_at": None},
        "verification": {"regression_case": None, "before_after": None, "rollback_version": None},
    }


def verify_block_issue(session_id: str, turn: int, customer_text: str, heard: str, events: list[dict],
                       addresses: tuple[str, ...] = ()) -> dict | None:
    """Ticket for a reply Jev blocked (`guard_events` of kind `jev`). The reviewer sets `review.decision` to
    `jev_right` or `jev_wrong`; `eval.runners.judge_cases_from_issues` turns reviewed tickets into calibration cases."""
    blocked = [e for e in events if "jev" in (e.get("kinds") or []) and (e.get("judge") or {}).get("findings")]
    if not blocked:
        return None
    judge = blocked[0]["judge"]
    mask = lambda text: scrub(scrub_address(text or "", addresses))  # noqa: E731
    return {
        "id": hashlib.sha1(f"{session_id}|{turn}|jev".encode()).hexdigest()[:12],
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "verify:block", "status": "open", "severity": "medium",
        "trace": {"session_id": session_id, "langsmith_thread": session_id, "turn": turn, "revision": "",
                  "judge_version": judge.get("version"), "judge_model": judge.get("model")},
        "evidence": {"customer_said": mask(customer_text), "customer_heard": mask(heard),
                     "removed": mask(blocked[0].get("removed")), "findings": judge["findings"],
                     "answers": judge.get("answers"), "judge_state": scrub(judge.get("state"))},
        "proposed_category": None,
        "candidates": ["prompt", "tool_description", "judge_input", "judge_threshold"],
        "impact": "Câu trả lời bị chặn và viết lại. Jev sai thì khách chờ thêm và có thể nghe câu kém hơn.",
        "review": {"decision": None, "reason": None, "reviewer": None, "decided_at": None},
        "verification": {"regression_case": None, "before_after": None, "rollback_version": None},
    }


def append_issue(issue: dict, path: Path | None = None) -> None:
    """Append one ticket to `path` (default `ISSUES_FILE`); skipped when a ticket with the same id is there."""
    path = path or ISSUES_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and any(json.loads(line).get("id") == issue["id"]
                             for line in path.read_text(encoding="utf-8").splitlines() if line.strip()):
        return
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(issue, ensure_ascii=False) + "\n")
