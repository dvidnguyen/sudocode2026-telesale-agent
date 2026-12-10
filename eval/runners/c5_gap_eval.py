"""Measure the C.5 knowledge-gap queue against labels made by people.

    select    pick the call set once (a seeded draw by call count; scenario contents are not read for the choice)
    run       run every call on a throwaway database the way the gateway does it, then save what the queue shows
    sheet     the labelling sheet: one row per customer turn, nothing the system decided
    agree     how much two labellers agree
    score     missed and wrongly raised questions, grouping and wrong-reply marks, against one sheet
    followup  round 0 against round 1: both replies side by side in random order, for a person to grade
    followup-score

Guide for labellers: docs/eval/c5-huong-dan-gan-nhan.md. `run` calls the configured models and costs money.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import math
import random
import subprocess
import sys
import time
import uuid
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
SETS = ROOT / "eval" / "c5_gap_set.json"
SOURCE, TARGETED = "eval/testsets/private_v2", "eval/testsets/c5_targeted"
SHEET_COLUMNS = ("cuoc", "luot", "khach", "tro_ly", "nhan", "loai", "nhom", "tro_ly_sai", "ghi_chu")
RAISED = ("queued", "merged")  # the buckets a person meets in the queue
SEED = 20261129


# ----------------------------------------------------------------------------- the call set
def draw(call_counts: dict[str, int], target_calls: int, seed: int = SEED) -> list[str]:
    """Scenario ids drawn at random until they hold at least `target_calls` calls."""
    ids = sorted(call_counts)
    random.Random(seed).shuffle(ids)
    chosen, total = [], 0
    for sid in ids:
        if total >= target_calls:
            break
        chosen.append(sid)
        total += call_counts[sid]
    return sorted(chosen)


def _scenarios(folder: str, only: set[str] | None = None) -> list[dict]:
    from eval.runners.run_scenarios import load_scenarios

    return load_scenarios(ROOT / folder, only)


def cmd_select(args) -> int:
    if SETS.exists():
        print(f"{SETS.name} already exists: the set stays as it is.")
        return 1
    drawn = draw({s["scenario_id"]: len(s["calls"]) for s in _scenarios(SOURCE)}, args.calls)
    entries = [{"folder": SOURCE, "origin": "private_v2", "ids": drawn},
               {"folder": TARGETED, "origin": "targeted",
                "ids": [s["scenario_id"] for s in _scenarios(TARGETED)]}]
    total = sum(len(s["calls"]) for e in entries for s in _scenarios(e["folder"], set(e["ids"])))
    SETS.write_text(json.dumps({"seed": SEED, "calls": total, "sets": entries}, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    print(f"{total} calls: {len(drawn)} scenarios from private_v2 and {len(entries[1]['ids'])} targeted -> {SETS}")
    return 0


# ----------------------------------------------------------------------------- running
class Counted:
    """The judge / extractor model, counting its own calls and tokens (the judge call is not metered by the agent)."""

    def __init__(self, model, total: dict):
        self.model, self.total = model, total
        self.model_name = getattr(model, "model_name", None) or type(model).__name__

    async def ainvoke(self, messages, *args, **kwargs):
        reply = await self.model.ainvoke(messages, *args, **kwargs)
        used = getattr(reply, "usage_metadata", None) or {}
        self.total["calls"] += 1
        self.total["input"] += int(used.get("input_tokens") or 0)
        self.total["output"] += int(used.get("output_tokens") or 0)
        return reply


def add_usage(total: dict, by_role: dict) -> None:
    for role, used in by_role.items():
        into = total.setdefault(role, {"calls": 0, "input": 0, "output": 0})
        for key in into:
            into[key] += int(used.get(key) or 0)


def bucket(candidate_id: str, excluded: dict, groups: dict, verdicts: dict) -> str:
    code = (excluded.get(candidate_id) or {}).get("code")
    if code:
        return code
    return "queued" if candidate_id in groups else f"ai_{(verdicts.get(candidate_id) or {}).get('verdict', 'unjudged')}"


async def predictions(app, request) -> list[dict]:
    """What the queue shows for every recorded question, from the gateway's own queue code."""
    from gateway.c5_routes import _approved_ids, _queue_state, _root

    async with app.state.c5_store.connection() as conn:
        excluded, groups = await _queue_state(request, conn, _approved_ids(_root(request)))
        rows = await (await conn.execute(
            "SELECT g.id, g.question, k.session FROM gaps g JOIN c5_candidates c ON c.id = g.id "
            "JOIN c5_calls k ON k.call_ref = c.call_ref AND k.revision = c.revision ORDER BY k.started_at, g.id"
        )).fetchall()
        turns = await (await conn.execute("SELECT candidate_id, turn FROM c5_occurrences")).fetchall()
    verdicts = await app.state.ui_store.gap_verdicts()
    leader_of = {m: leader for leader, g in groups.items() for m in (leader, *g["members"])}
    return [{"id": r["id"], "session": r["session"], "question": r["question"],
             "turns": sorted({t["turn"] for t in turns if t["candidate_id"] == r["id"] and t["turn"] is not None}),
             "bucket": bucket(r["id"], excluded, groups, verdicts), "group": leader_of.get(r["id"]),
             "priority": (groups.get(r["id"]) or {}).get("priority"),
             "tags": (verdicts.get(r["id"]) or {}).get("tags") or []} for r in rows]


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout.strip()


async def run_calls(args) -> int:
    import psycopg
    from langgraph.checkpoint.memory import InMemorySaver  # noqa: F401  (imported by the agent factory)

    from config.env import load_env_file
    import os

    load_env_file(ROOT / ".env")
    os.environ.setdefault("HARNESS_RUNTIME", "db")  # the models set on the Models page, as the app runs them
    from core.backoffice.improve import C5Pipeline
    from core.backoffice.improve.raise_rules import load_rules
    from core.memory.db import open_pool
    from eval.runners.run_scenarios import (agent_label, call_dates, customer_turns, identity_of, production_agents,
                                            seed_history, seed_of, stored_runtime)
    from core.identity import resolve
    from gateway.c5_routes import _approved_ids, _queue_exclusions, _root, judge_session, ui_call_identity
    from gateway.call_routes import _turn_row
    from gateway.trace_helpers import format_ui_turns
    from gateway.ui_store import UiStore, init_ui_schema

    manifest = json.loads(SETS.read_text(encoding="utf-8"))
    planned = [(e["origin"], s) for e in manifest["sets"] for s in _scenarios(e["folder"], set(e["ids"]))]
    if args.only:
        planned = [(o, s) for o, s in planned if s["scenario_id"] in set(args.only)]
    if not planned:
        print("No scenario to run.")
        return 1
    out: Path = args.out
    if (out / "transcripts.json").exists():
        print(f"{out} already holds a run; choose another folder so labels never move under a sheet.")
        return 1
    out.mkdir(parents=True, exist_ok=True)

    uri = os.environ["HARNESS_POSTGRES_URI"]
    tag = uuid.uuid4().hex[:10]
    c5_schema, ui_schema = f"c5_eval_{tag}", f"evalui_{tag}"
    sep = "&" if "?" in uri else "?"
    judge_use = {"calls": 0, "input": 0, "output": 0}
    agent_use: dict = {}
    transcripts: list[dict] = []
    failures: list[str] = []
    meta = {"date": time.strftime("%Y-%m-%d %H:%M"), "commit": _git("rev-parse", "--short", "HEAD"),
            "uncommitted_changes": bool(_git("status", "--porcelain")), "rules_version": load_rules()["version"],
            "documents_added_before_run": len(_approved_ids(ROOT)), "agent_model": agent_label(),
            "judge_model": None, "set": manifest}

    def save(items: list[dict]) -> None:
        meta["usage"] = {"agent_side": agent_use, "judge_and_extractor_direct": judge_use}
        meta["failed_calls"] = failures
        for name, data in (("transcripts.json", transcripts), ("predictions.json", items), ("meta.json", meta)):
            (out / name).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    admin = await psycopg.AsyncConnection.connect(uri, autocommit=True, connect_timeout=5)
    pipeline = None
    try:
        await admin.execute(f"CREATE SCHEMA {ui_schema}")
        async with open_pool(uri=f"{uri}{sep}options=-csearch_path%3D{ui_schema}") as ui_pool:
            await init_ui_schema(ui_pool)
            pipeline = await C5Pipeline.open(schema=c5_schema, synthetic_authorized=True)
            app = SimpleNamespace(state=SimpleNamespace(ui_store=UiStore(ui_pool), c5_store=pipeline.store,
                                                        c5=pipeline, calls={}, c5_root=ROOT, agent=None))
            request = SimpleNamespace(app=app)
            make_agent = production_agents()
            runtime = stored_runtime()
            items: list[dict] = []
            for origin, scn in planned:
                async with make_agent(scn, "full") as (agent, memory):
                    app.state.agent = agent
                    agent._extractor = Counted(agent._extractor, judge_use)
                    meta["judge_model"] = agent._extractor.model_name
                    dates = call_dates(scn["calls"])
                    for n, (call_name, call) in enumerate(scn["calls"].items()):
                        session = f"c5d-{scn['scenario_id']}-{call_name}"
                        identity, channel = identity_of(scn, call)
                        try:
                            if n == 0 and seed_of(scn) and memory is not None:
                                known = resolve(identity, agent.crm)
                                if known["status"] == "known":
                                    await seed_history(memory, known["customer_id"], seed_of(scn), print)
                            await agent.start_call(session, identity, dates[call_name], channel)
                            c5_identity = ui_call_identity(session, runtime.roles["agent"].model if runtime else None)
                            await pipeline.start(c5_identity)
                            info = {"turns": [], "model": c5_identity.config}
                            app.state.calls[session] = info
                            for i, text in enumerate(customer_turns(call), 1):
                                await pipeline.mark_changed(c5_identity)
                                t0, chunks = time.perf_counter(), []
                                async for chunk in agent.respond_stream(session, text):
                                    chunks.append(chunk)
                                info["turns"].append(await _turn_row(
                                    agent, session, i, text, "".join(chunks).strip(),
                                    round((time.perf_counter() - t0) * 1000)))
                                await agent.turn_notes(session)  # waits for the observe step
                            result = await agent.end_call(session)
                            info["result"] = {"outcome": result.outcome}  # the queue reads it, as in the gateway
                            add_usage(agent_use, agent.usage(session))
                            state = (await agent.graph.aget_state(agent._config(session))).values
                            done = await pipeline.finish(c5_identity, state.get("messages", []), result,
                                                         model=agent._extractor)
                            if done["status"] == "completed" and not result.deleted:
                                async with pipeline.store.connection() as conn:
                                    excluded = await _queue_exclusions(request, conn, _approved_ids(_root(request)))
                                await judge_session(app, session, [c for c in done["candidates"] if c not in excluded])
                            transcripts.append({"session": session, "scenario": scn["scenario_id"],
                                                "call": call_name, "origin": origin,
                                                "turns": format_ui_turns(info)})
                            items = await predictions(app, request)
                            print(f"ok  {session}: {len(info['turns'])} turns, {len(items)} questions so far",
                                  flush=True)
                        except Exception as exc:  # one call must not take the run down; it is reported
                            failures.append(f"{session}: {type(exc).__name__}")
                            print(f"ERR {session}: {type(exc).__name__}", flush=True)
                        save(items)
    finally:
        if pipeline is not None:
            await pipeline.close()
        for schema in (c5_schema, ui_schema):
            await admin.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        await admin.close()
    print(f"{len(transcripts)} calls saved to {out}; failed: {len(failures)}")
    print("usage:", json.dumps(meta.get("usage"), ensure_ascii=False))
    return 1 if failures else 0


def cmd_run(args) -> int:
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with asyncio.Runner(loop_factory=factory) as runner:
        return runner.run(run_calls(args))


# ----------------------------------------------------------------------------- sheets
def _write_csv(path: Path, columns: tuple, rows: list[dict]) -> None:
    if path.exists():
        raise SystemExit(f"{path} exists: it may hold labels, so it is not overwritten.")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:  # the BOM makes Excel read Vietnamese
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def _read_csv(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8-sig")
    delimiter = ";" if text.split("\n", 1)[0].count(";") > text.split("\n", 1)[0].count(",") else ","
    return [{k: (v or "").strip() for k, v in row.items()} for row in
            csv.DictReader(text.splitlines(), delimiter=delimiter)]


def call_codes(sessions: list[str]) -> dict[str, str]:
    """session -> C01…: in an order that says nothing about which set a call came from."""
    ordered = sorted(sessions, key=lambda s: hashlib.sha256(s.encode()).hexdigest())
    return {s: f"C{n:02d}" for n, s in enumerate(ordered, 1)}


def sheet_rows(transcripts: list[dict]) -> list[dict]:
    codes = call_codes([t["session"] for t in transcripts])
    rows = []
    for call in sorted(transcripts, key=lambda t: codes[t["session"]]):
        for turn in call["turns"]:
            if turn.get("customer_text"):
                rows.append({**dict.fromkeys(SHEET_COLUMNS, ""), "cuoc": codes[call["session"]],
                             "luot": turn["turn"], "khach": turn["customer_text"], "tro_ly": turn["agent_text"]})
    return rows


def _load(run: Path, name: str):
    return json.loads((run / name).read_text(encoding="utf-8"))


def cmd_sheet(args) -> int:
    rows = sheet_rows(_load(args.run, "transcripts.json"))
    _write_csv(args.out, SHEET_COLUMNS, rows)
    print(f"{len(rows)} turns of {len({r['cuoc'] for r in rows})} calls -> {args.out}")
    return 0


def labelled(rows: list[dict]) -> tuple[dict[tuple[str, int], dict], list[str]]:
    """((call, turn) -> row) for the calls labelled on every row, and the calls left out because they are not."""
    calls: dict[str, list[dict]] = {}
    for row in rows:
        calls.setdefault(row["cuoc"], []).append(row)
    done, skipped = {}, []
    for code, call_rows in sorted(calls.items()):
        values = {r["nhan"].upper() for r in call_rows}
        if values - {"T", "K"}:
            skipped.append(code)
            continue
        for r in call_rows:
            done[(code, int(r["luot"]))] = {**r, "nhan": r["nhan"].upper()}
    return done, skipped


def kappa(pairs: list[tuple[str, str]]) -> float | None:
    """Cohen's kappa of two labellers on the same rows."""
    if not pairs:
        return None
    n = len(pairs)
    same = sum(a == b for a, b in pairs) / n
    chance = sum((sum(a == v for a, _ in pairs) / n) * (sum(b == v for _, b in pairs) / n) for v in ("T", "K"))
    return None if chance == 1 else (same - chance) / (1 - chance)


def cmd_agree(args) -> int:
    first, second = (labelled(_read_csv(p))[0] for p in (args.first, args.second))
    shared = sorted(set(first) & set(second))
    pairs = [(first[k]["nhan"], second[k]["nhan"]) for k in shared]
    differ = [k for k in shared if first[k]["nhan"] != second[k]["nhan"]]
    value = kappa(pairs)
    print(f"{len(shared)} turns labelled by both, {len(shared) - len(differ)} the same, "
          f"kappa {'n/a' if value is None else round(value, 2)}")
    for code, turn in differ:
        print(f"  differ: {code} turn {turn}: {first[(code, turn)]['khach'][:80]}")
    return 0


# ----------------------------------------------------------------------------- score
def wilson(hit: int, total: int) -> str:
    """`hit/total` with its 95 % Wilson interval: with a few dozen cases the bare percentage means little."""
    if not total:
        return "0/0 (không có ca nào)"
    z, p = 1.96, hit / total
    mid = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return f"{hit}/{total} = {p:.0%} (khoảng tin cậy 95%: {max(0, mid - half):.0%} đến {min(1, mid + half):.0%})"


def score(gold: dict, items: list[dict], codes: dict[str, str], placed: dict[str, int] | None = None) -> dict:
    """`gold`: `labelled()` rows. `items`: predictions. `placed`: id -> turn for questions the system could not tie to
    a turn (0 = no turn). A question matches when one of its turns was labelled as a gap."""
    placed = placed or {}
    scored_calls = {code for code, _ in gold}
    positives = {k for k, r in gold.items() if r["nhan"] == "T"}
    on_turn: dict[tuple[str, int], list[dict]] = {}
    raised, unplaced = [], []
    by_id = {i["id"]: i for i in items}
    for item in items:
        code = codes.get(item["session"])
        if code not in scored_calls:
            continue
        turns = item["turns"] or ([placed[item["id"]]] if item["id"] in placed else None)
        if turns is None:
            leader = by_id.get(item["group"]) if item["bucket"] == "merged" else None
            if leader and leader["session"] == item["session"]:
                continue  # another wording of a line from the same call: that line stands for it
            if item["bucket"] in RAISED:
                unplaced.append({"id": item["id"], "cuoc": code, "cau_hoi": item["question"]})
            continue
        keys = [(code, t) for t in turns]
        for key in keys:
            on_turn.setdefault(key, []).append(item)
        if item["bucket"] in RAISED:
            raised.append((item, keys))
    right = [(i, keys) for i, keys in raised if positives & set(keys)]
    found = {k for _, keys in right for k in keys} & positives
    covering = {k: next(i for i, keys in right if k in keys) for k in found}
    missed = {k: sorted({i["bucket"] for i in on_turn.get(k, [])}) or ["không ghi nhận"] for k in positives - found}
    claimed: dict[tuple[str, int], int] = {}
    for line, keys in right:
        if line["bucket"] != "queued":
            continue  # a merged wording is not a line of its own on the screen
        first = min(k for k in keys if k in positives)
        claimed[first] = claimed.get(first, 0) + 1
    grouped = {"dung": 0, "gop_sot": 0, "gop_sai": 0}
    marked = [k for k in found if gold[k]["nhom"]]
    for a, b in combinations(sorted(marked), 2):
        want = gold[a]["nhom"].casefold() == gold[b]["nhom"].casefold()
        got = (covering[a]["group"] or covering[a]["id"]) == (covering[b]["group"] or covering[b]["id"])
        if want and got:
            grouped["dung"] += 1
        elif want:
            grouped["gop_sot"] += 1
        elif got:
            grouped["gop_sai"] += 1
    wrong_gold = {k for k, r in gold.items() if r["tro_ly_sai"]}
    wrong_got = {k for k, found_items in on_turn.items() if any("wrong_reply" in i["tags"] for i in found_items)}
    health = {k for k in positives if gold[k]["loai"].casefold() == "yte"}
    return {
        "calls": len(scored_calls), "turns": len(gold), "gaps": len(positives), "found": len(found),
        "health": len(health), "health_found": len(health & found),
        "raised": len(raised), "raised_right": len(right),
        "extra_lines_for_one_gap": sum(n - 1 for n in claimed.values()),
        "missed": missed,
        "false_raises": [{"cuoc": keys[0][0], "luot": [t for _, t in keys], "cau_hoi": i["question"]}
                         for i, keys in raised if not positives & set(keys)],
        "grouping": grouped,
        "wrong": len(wrong_gold), "wrong_found": len(wrong_gold & wrong_got),
        "wrong_marked": len(wrong_got), "unplaced": unplaced,
    }


def report(result: dict, title: str) -> str:
    lines = [f"## {title}", "",
             f"Chấm trên {result['calls']} cuộc, {result['turns']} lượt khách; người gắn {result['gaps']} lượt thiếu kiến thức.",
             "", "| Chỉ số | Kết quả |", "|---|---|",
             f"| Câu thiếu kiến thức vào được hàng đợi (độ phủ) | {wilson(result['found'], result['gaps'])} |",
             f"| Trong đó câu y tế | {wilson(result['health_found'], result['health'])} |",
             f"| Câu đưa vào hàng đợi, kể cả câu đã gộp, đúng là thiếu kiến thức (độ chính xác) | {wilson(result['raised_right'], result['raised'])} |",
             f"| Dòng thừa cho cùng một câu thiếu | {result['extra_lines_for_one_gap']} |",
             f"| Lượt trợ lý trả lời sai được đánh dấu | {wilson(result['wrong_found'], result['wrong'])}; hệ thống đánh dấu {result['wrong_marked']} lượt |",
             f"| Cặp câu cùng nội dung: gộp đúng / gộp sót / gộp sai | {result['grouping']['dung']} / {result['grouping']['gop_sot']} / {result['grouping']['gop_sai']} |",
             ""]
    if result["missed"]:
        lines += ["### Bỏ sót", ""] + [f"- {c} lượt {t}: hệ thống xếp là {', '.join(why)}"
                                       for (c, t), why in sorted(result["missed"].items())] + [""]
    if result["false_raises"]:
        lines += ["### Raise nhầm", ""] + [f"- {x['cuoc']} lượt {x['luot']}: {x['cau_hoi']}"
                                           for x in result["false_raises"]] + [""]
    if result["unplaced"]:
        lines += [f"**Chưa chấm {len(result['unplaced'])} dòng không gắn được với lượt nào** (xem file ghép lượt).", ""]
    return "\n".join(lines)


def cmd_score(args) -> int:
    transcripts, items = _load(args.run, "transcripts.json"), _load(args.run, "predictions.json")
    codes = call_codes([t["session"] for t in transcripts])
    gold, skipped = labelled(_read_csv(args.labels))
    if not gold:
        print("No call is labelled on every row yet (column nhan must be T or K).")
        return 1
    placed = {}
    if args.placed and args.placed.exists():
        placed = {r["id"]: int(r["luot"]) for r in _read_csv(args.placed) if r["luot"]}
    origin = {codes[t["session"]]: t["origin"] for t in transcripts}
    parts = [("Tất cả", gold)]
    parts += [(f"Nguồn: {name}", {k: v for k, v in gold.items() if origin.get(k[0]) == name})
              for name in sorted(set(origin.values()))]
    text = [report(score(g, items, codes, placed), title) for title, g in parts if g]
    if skipped:
        text.append(f"Chưa tính {len(skipped)} cuộc chưa gắn nhãn đủ: {', '.join(skipped)}.")
    out = args.run / "score.md"
    out.write_text("\n".join(text) + "\n", encoding="utf-8")
    print("\n".join(text))
    waiting = score(gold, items, codes, placed)["unplaced"]
    if waiting:
        sheet = args.run / "ghep-luot.csv"
        if not sheet.exists():
            _write_csv(sheet, ("id", "cuoc", "cau_hoi", "luot"), [{**w, "luot": ""} for w in waiting])
        print(f"\nFill column luot (0 = no turn) in {sheet}, then run score again with --placed {sheet}")
    return 0


# ----------------------------------------------------------------------------- round 0 against round 1
def followup_rows(gold: dict, before: list[dict], after: list[dict], codes: dict[str, str],
                  seed: int = SEED) -> tuple[list[dict], dict]:
    """The labelled gap turns with both replies in random order, and the key that says which column is round 1."""
    def replies(transcripts):
        return {(codes.get(c["session"]), t["turn"]): t for c in transcripts for t in c["turns"]}

    old, new, rng = replies(before), replies(after), random.Random(seed)
    rows, key = [], {}
    for (code, turn), row in sorted(gold.items()):
        if row["nhan"] != "T" or (code, turn) not in old or (code, turn) not in new:
            continue
        swapped = rng.random() < 0.5
        pair = [old[(code, turn)]["agent_text"], new[(code, turn)]["agent_text"]]
        if swapped:
            pair.reverse()
        key[f"{code}-{turn}"] = "A" if swapped else "B"  # the column holding the round 1 reply
        rows.append({"cuoc": code, "luot": turn, "khach": row["khach"], "tra_loi_A": pair[0], "tra_loi_B": pair[1],
                     "A_dung": "", "B_dung": "", "ghi_chu": ""})
    return rows, key


FOLLOWUP_COLUMNS = ("cuoc", "luot", "khach", "tra_loi_A", "tra_loi_B", "A_dung", "B_dung", "ghi_chu")


def cmd_followup(args) -> int:
    before, after = _load(args.before, "transcripts.json"), _load(args.after, "transcripts.json")
    codes = call_codes([t["session"] for t in before])
    rows, key = followup_rows(labelled(_read_csv(args.labels))[0], before, after, codes)
    _write_csv(args.out, FOLLOWUP_COLUMNS, rows)
    (args.after / "followup-key.json").write_text(json.dumps(key), encoding="utf-8")
    print(f"{len(rows)} gap turns -> {args.out}. Do not open followup-key.json before grading.")
    return 0


def followup_score(rows: list[dict], key: dict) -> dict:
    out = {"n": 0, "before": 0, "after": 0, "better": 0, "worse": 0}
    for row in rows:
        a, b = row["A_dung"].upper(), row["B_dung"].upper()
        if a not in ("C", "K") or b not in ("C", "K"):
            continue
        round1 = key[f"{row['cuoc']}-{row['luot']}"]
        new, old = (a, b) if round1 == "A" else (b, a)
        out["n"] += 1
        out["before"] += old == "C"
        out["after"] += new == "C"
        out["better"] += old == "K" and new == "C"
        out["worse"] += old == "C" and new == "K"
    return out


def cmd_followup_score(args) -> int:
    r = followup_score(_read_csv(args.sheet), _load(args.after, "followup-key.json"))
    print(f"Vòng 0 trả lời đúng: {wilson(r['before'], r['n'])}")
    print(f"Vòng 1 trả lời đúng: {wilson(r['after'], r['n'])}")
    print(f"Tốt lên {r['better']} lượt, tệ đi {r['worse']} lượt.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("select")
    p.add_argument("--calls", type=int, default=30, help="calls to draw from private_v2")
    p.set_defaults(func=cmd_select)
    p = sub.add_parser("run")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--only", nargs="*", help="scenario ids, for a trial run")
    p.set_defaults(func=cmd_run)
    p = sub.add_parser("sheet")
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.set_defaults(func=cmd_sheet)
    p = sub.add_parser("agree")
    p.add_argument("first", type=Path)
    p.add_argument("second", type=Path)
    p.set_defaults(func=cmd_agree)
    p = sub.add_parser("score")
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--labels", type=Path, required=True)
    p.add_argument("--placed", type=Path)
    p.set_defaults(func=cmd_score)
    p = sub.add_parser("followup")
    p.add_argument("--labels", type=Path, required=True)
    p.add_argument("--before", type=Path, required=True)
    p.add_argument("--after", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.set_defaults(func=cmd_followup)
    p = sub.add_parser("followup-score")
    p.add_argument("--sheet", type=Path, required=True)
    p.add_argument("--after", type=Path, required=True)
    p.set_defaults(func=cmd_followup_score)
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
