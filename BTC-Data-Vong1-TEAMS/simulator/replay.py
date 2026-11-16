"""Replay every tool call of generated sessions on a fresh BTC mock world per journey and compare with the transcript.

A transcript's tool results must be exactly what BTC's `eval/mock_tools.py` returns for the recorded arguments on the
call date, in a world holding only `crm_seed` and the journey's own earlier calls. A difference means the simulator
changed a result (a fallback that is not in the recorded args), or the result came from state outside the journey
(another journey, a failed attempt). Order / callback / ticket ids are matched by creation order, since the mock
numbers them across the whole run.

    PYTHONPATH=.:BTC-Data-Vong1-TEAMS python -m simulator.replay [--journeys J018,J050]
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from simulator.agent_tools import _strip_internal
from simulator.context_loader import load_mock_tools, resolve_source_root

ID_RX = re.compile(r"^(OD|CB|HT)\d+$")
NEW_IDS = {"order.create": "order_id", "schedule.callback": "callback_id", "handoff.transfer": "ticket_id"}


def _fresh_tools(source_root: Path):
    return load_mock_tools.__wrapped__(source_root)  # uncached: a new module, a new mock world


def _map_ids(value: object, ids: dict[str, str]) -> object:
    if isinstance(value, str) and ID_RX.match(value):
        return ids.get(value, value)
    if isinstance(value, dict):
        return {k: _map_ids(v, ids) for k, v in value.items()}
    if isinstance(value, list):
        return [_map_ids(v, ids) for v in value]
    return value


def replay_journey(source_root: Path, sessions: list[dict]) -> list[str]:
    """Differences between recorded and replayed tool results of one journey (sessions in call order)."""
    tools, ids, out = _fresh_tools(source_root), {}, []
    for session in sessions:
        for turn in session["turns"]:
            for call in turn.get("tool_calls") or []:
                func = tools.TOOLS.get(call["name"])
                if func is None:  # a made-up tool name: the runner answers unknown_tool, which is the truth
                    if (call.get("result") or {}) != {"error": "unknown_tool"}:
                        out.append(f"{turn['turn_id']} {call['name']}: not a BTC tool")
                    continue
                try:
                    got = _strip_internal(func(**_map_ids(call.get("args", {}), ids)))  # type: ignore[arg-type]
                except (TypeError, ValueError, KeyError) as exc:
                    got = {"error": "bad_args", "detail": str(exc)}
                recorded = call.get("result") or {}
                key = NEW_IDS.get(call["name"])
                if key and key in recorded and key in got:
                    ids[recorded[key]] = got[key]
                if _map_ids(recorded, ids) != got:
                    out.append(f"{turn['turn_id']} {call['name']}({json.dumps(call.get('args'), ensure_ascii=False)[:80]}): "
                               f"transcript {json.dumps(recorded, ensure_ascii=False)[:120]} ≠ BTC "
                               f"{json.dumps(got, ensure_ascii=False)[:120]}")
    return out


def repair_journey(source_root: Path, sessions: list[dict]) -> list[str]:
    """Fix records written before the simulator stopped altering tool results, in place on `sessions`:
    - catalog.search whose result came from a hidden retry without `category`: record the call that ran (no category);
    - a result written by the mock before BTC 11/2026 that lacks keys the current mock adds: take the current result.
    Returns what was fixed; anything else stays a replay failure (regenerate the journey)."""
    tools, ids, fixed = _fresh_tools(source_root), {}, []
    for session in sessions:
        for turn in session["turns"]:
            for call in turn.get("tool_calls") or []:
                func, args, recorded = tools.TOOLS.get(call["name"]), call.get("args", {}), call.get("result") or {}
                if func is None:
                    continue
                got = _strip_internal(func(**_map_ids(args, ids)))
                key = NEW_IDS.get(call["name"])
                if key and key in recorded and key in got:
                    ids[recorded[key]] = got[key]
                if _map_ids(recorded, ids) == got:
                    continue
                back = {v: k for k, v in ids.items()}
                if call["name"] == "catalog.search" and "category" in args:
                    plain = {k: v for k, v in args.items() if k != "category"}
                    if _strip_internal(func(**plain)) == recorded:
                        call["args"] = plain
                        fixed.append(f"{turn['turn_id']} catalog.search: bỏ category {args['category']!r} (lời gọi thật)")
                        continue
                newer = _map_ids(got, back)
                if _covers(newer, recorded):
                    call["result"] = newer
                    fixed.append(f"{turn['turn_id']} {call['name']}: kết quả theo mock BTC 11/2026")
    return fixed


def _covers(new: object, old: object) -> bool:
    """`new` has every key / item of `old` with the same value, and maybe more keys (a newer mock version)."""
    if isinstance(old, dict) and isinstance(new, dict):
        return all(k in new and _covers(new[k], v) for k, v in old.items())
    if isinstance(old, list) and isinstance(new, list):
        return len(old) == len(new) and all(_covers(n, o) for n, o in zip(new, old))
    return new == old


def replay_failures(source_root: Path, out_dir: Path, journeys: set[str] | None = None) -> dict[str, list[str]]:
    """journey → tool results the BTC mock does not reproduce."""
    from simulator.quality_report import load_sessions

    by_journey: dict[str, list[dict]] = {}
    for session in load_sessions(out_dir):
        if journeys is None or session["journey_id"] in journeys:
            by_journey.setdefault(session["journey_id"], []).append(session)
    out = {}
    for journey, sessions in sorted(by_journey.items()):
        diffs = replay_journey(source_root, sorted(sessions, key=lambda s: int(s["session_no"])))
        if diffs:
            out[journey] = [f"replay {d}" for d in diffs]
    return out


def _repair(source_root: Path, out_dir: Path, journeys: set[str] | None) -> None:
    by_journey: dict[str, list[Path]] = {}
    for path in sorted(out_dir.glob("S*/S*.json")):
        session = json.loads(path.read_text(encoding="utf-8"))
        if journeys is None or session["journey_id"] in journeys:
            by_journey.setdefault(session["journey_id"], []).append(path)
    for journey, paths in sorted(by_journey.items()):
        loaded = sorted(((p, json.loads(p.read_text(encoding="utf-8"))) for p in paths), key=lambda x: int(x[1]["session_no"]))
        fixed = repair_journey(source_root, [s for _, s in loaded])
        if fixed:
            for path, session in loaded:
                path.write_text(json.dumps(session, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(journey, *fixed, sep="\n  sửa ")


def main() -> None:
    from simulator.generation.batch_run import DEFAULT_OUT_DIR

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--journeys", default="")
    ap.add_argument("--repair", action="store_true", help="fix records listed in repair_journey, in place")
    a = ap.parse_args()
    root = resolve_source_root()
    wanted = {j.strip() for j in a.journeys.split(",") if j.strip()} or None
    if a.repair:
        _repair(root, root / DEFAULT_OUT_DIR, wanted)
    found = replay_failures(root, root / DEFAULT_OUT_DIR, wanted)
    for journey, diffs in found.items():
        print(journey, *diffs, sep="\n  ")
    print(f"{len(found)} journey có kết quả tool không khớp BTC mock")


if __name__ == "__main__":
    main()
