"""Which scenario sets may be used to fix the agent and which to report numbers, and a ledger of every run.

    eval/testsets/protocol.json   role per set (fix | used | report), with the reason
    eval/runs/ledger.jsonl        one line per run_eval on a registered set (date, commit, instrument, model, hash)

Why: numbers measured on scenarios the agent was tuned on are not an estimate of how it does on new ones. `fix` sets
may be read failure by failure. A `report` set is read only as an aggregate, run once per round; once its failures
have been used to change the agent it becomes `used` and can no longer be quoted. Sets are matched by the hash of
their scenario files, so a copy under another name (test_v2 = test_v1_1) shares its history.

Rules are in docs/eval/eval-protocol.md.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "eval" / "testsets" / "protocol.json"
LEDGER = ROOT / "eval" / "runs" / "ledger.jsonl"


def set_hash(directory: Path) -> str:
    """Hash of the scenario files of a set (names and contents)."""
    h = hashlib.sha1()
    for f in sorted(directory.glob("J*.json")) + sorted(directory.glob("SAMPLE*.json")):
        h.update(f.name.encode())
        h.update(f.read_bytes())
    return h.hexdigest()[:12]


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:
        return ""


def known_sets() -> dict[str, dict]:
    """{hash: {"names": [...], "role", "reason"}} from `protocol.json` (hash computed from the folders now)."""
    out: dict[str, dict] = {}
    cfg = json.loads(PROTOCOL.read_text(encoding="utf-8")) if PROTOCOL.exists() else {"sets": {}}
    for name, info in cfg["sets"].items():
        folder = ROOT / "eval" / "testsets" / name
        if not folder.is_dir():
            continue
        entry = out.setdefault(set_hash(folder), {"names": [], "role": info["role"], "reason": info.get("reason", "")})
        entry["names"].append(name)
        if info["role"] == "used":  # one copy that was used makes every copy used
            entry["role"] = "used"
            entry["reason"] = info.get("reason", entry["reason"])
    return out


class ProtocolError(RuntimeError):
    """A `report` run that would not be a clean measurement (use `--force` only with a written reason)."""


def _lines() -> list[dict]:
    if not LEDGER.exists():
        return []
    return [json.loads(line) for line in LEDGER.read_text(encoding="utf-8").splitlines() if line.strip()]


def runs_on(hash_: str, run_id: str = "") -> int:
    """Runs recorded for the set. With `run_id`, one batch (full + baseline) counts once."""
    lines = [ln for ln in _lines() if ln.get("hash") == hash_]
    if run_id:
        return len({ln.get("run_id") or ln["at"] for ln in lines if (ln.get("run_id") or "") != run_id})
    return len(lines)


def _family(label: str) -> str:
    return (label or "").split("/")[0].strip().lower()


def check_report(role: str, *, dirty: bool, observer: str, model: str, rag: str, force: bool) -> list[str]:
    """Reasons a `report` run is not a clean measurement; empty when it is (or when `force` is set)."""
    if role != "report":
        return []
    problems = []
    if dirty:
        problems.append("cây làm việc có thay đổi chưa commit")
    if observer and model and _family(observer) == _family(model):
        problems.append(f"observer trùng họ với agent ({observer} / {model})")
    if rag == "none":
        problems.append("RAG đang tắt")
    return [] if force else problems


def register(scenarios: Path, *, out: str, config: str, observer: str, instrument: str, model: str, judge: str,
             n_scenarios: int, run_id: str = "", rag: str = "", rag_via: str = "", parallel: int = 1,
             no_closing_turn: bool = False, force: bool = False, log=print) -> dict | None:
    """Print the set's role and add a line to the ledger. None when the folder is not a registered set."""
    if not scenarios.is_dir():
        return None
    hash_ = set_hash(scenarios)
    info = known_sets().get(hash_)
    if info is None:
        return None
    role, dirty = info["role"], bool(_git("status", "--porcelain", "--untracked-files=no"))
    problems = check_report(role, dirty=dirty, observer=observer, model=model, rag=rag, force=force)
    if problems:
        raise ProtocolError("tập report chưa đủ điều kiện đo: " + "; ".join(problems)
                            + ". Sửa rồi chạy lại, hoặc `--force` (ghi vào sổ).")
    before = runs_on(hash_) if role != "report" else runs_on(hash_, run_id)
    entry = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "set": "/".join(info["names"]), "hash": hash_, "role": role, "config": config,
             "n_scenarios": n_scenarios, "run_no": before + 1, "commit": _git("rev-parse", "--short", "HEAD"),
             "dirty": dirty, "observer": observer, "instrument": instrument, "model": model, "judge": judge, "out": out,
             "run_id": run_id, "rag": rag, "rag_via": rag_via, "parallel": parallel,
             "no_closing_turn": no_closing_turn, "forced": bool(force and check_report(role, dirty=dirty, observer=observer,
                                                                                       model=model, rag=rag, force=False))}
    if entry["forced"]:
        log("!! --force trên tập report: lần chạy này không còn là phép đo sạch; ghi lý do ở báo cáo.")
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    names = "/".join(info["names"])
    if role == "report":
        log(f"== tập BÁO CÁO {names} (lần chạy thứ {before + 1}): chỉ đọc số tổng; thất bại ở đây KHÔNG dùng để sửa agent. {info['reason']}".strip())
        if before:
            log(f"!! tập này đã chạy {before} lần: mỗi lần đọc xong rồi sửa thì số đo kém giá trị hơn. Ghi rõ ở báo cáo.")
    elif role == "used":
        log(f"!! tập {names} đã dùng để sửa agent ({before} lần chạy trong sổ): không trích số này làm kết quả báo cáo. {info['reason']}".strip())
    else:
        log(f"== tập SỬA {names}: được đọc từng ca (lần chạy thứ {before + 1} trong sổ).")
    return entry
