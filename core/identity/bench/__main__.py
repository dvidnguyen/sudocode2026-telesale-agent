"""Decider benchmark on labeled turns (`cases.jsonl`): answer accuracy, action precision/recall, latency.

Usage: python -m core.identity.bench [--decider llm] [--timeout 10] [--out PATH]
       python -m core.identity.bench --replay docs/architecture/identity/bench/llm-<date>.jsonl
       python -m core.identity.bench --set public
       python -m core.identity.bench --set dev
`--set dev` replays the team-generated sessions in `data/dev` (with the agent's real replies as `agent_asked`);
the session's `customer_id` is the label (generated data: some labels are noisy, listed in the report).
`--set public` replays every customer turn of BTC `test_set/public_sample` through `resolve` + `identify_turn`
(no agent replies in the test set, so `agent_asked` is empty): end-of-call identity, unexpected state
changes, decider latency on real turns.
The first form calls the real model (network + cost), so it is not part of pytest. `--replay` recomputes
the report from saved answers (e.g. after changing thresholds or `evidence.py`).
Cases are synthetic (no real customer data). Actions use the thresholds in `core/identity/evidence.py`.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import time
from datetime import date
from pathlib import Path

from config.env import load_env_file
from core.identity import evidence as ev
from core.identity import resolve
from core.identity.decide import LABELS, Answer, LLMDecider, questions_for
from core.identity.extract import find_phones
from core.loop.llm import build_model
from core.loop.prompts import customer_block
from core.loop.tools import btc_dir, load_btc_tools

HERE = Path(__file__).parent
ROOT = HERE.parents[2]
NOT_A_PERSON = ("someone_else", "unclear")


def customer_for(case: dict) -> dict:
    """Synthetic `state.customer` for a case: "cô Loan" → {"honorific": "cô", "name": "Loan"}."""
    def person(text: str, i: int) -> dict:
        honorific, name = text.split(" ", 1)
        return {"customer_id": f"X{i}", "name": name, "honorific": honorific}

    status = case["status"]
    provisional = {"customer_id": "N-bench", "provisional": True, "phone": None, "ruled_out": [], "evidence": []}
    if status == "ambiguous":
        return {**provisional, "status": status, "candidates": [person(c, i) for i, c in enumerate(case["candidates"])]}
    if status == "known":
        return {"status": status, "provisional": False, "phone": None, "evidence": [], **person(case["owner"], 0)}
    if status == "mismatch":
        return {"status": status, "customer_id": "X0", "provisional": False, "phone": None, "evidence": [],
                "candidates": [person(case["owner"], 0)]}
    return {**provisional, "status": "unknown"}


def allowed_ids(case: dict) -> set[str] | None:
    """Profiles the turn may end on; None = any CRM profile (own phone given)."""
    exp, status = case["expected"], case["status"]
    if status == "known":
        return {"X0"}
    if status == "mismatch":
        return {"X0"} if exp.get("speaker") == "OWNER" else set()
    if status == "ambiguous":
        labels = list(LABELS[: len(case["candidates"])])
        if exp.get("speaker") in labels:
            return {f"X{labels.index(exp['speaker'])}"}
        kept = [i for i, label in enumerate(labels) if exp.get(f"denied_{label}") is not True]
        if exp.get("speaker") not in ("someone_else",) and len(kept) == 1 and len(kept) < len(labels):
            return {f"X{kept[0]}"}
        return set()
    return None if exp.get("phone_owner") == "self" else set()


def transition(case: dict, result: dict, crm) -> tuple[str, str | None, bool]:
    """Replay the decider answers through `evidence.apply_answers`: (status, profile id, allowed?)."""
    answers = {q: Answer(a, p) for q, (a, p) in result["answers"].items()}
    phones = find_phones(case["customer_said"])
    new, _ = ev.apply_answers(customer_for(case), answers, phones, crm, turn=2)
    cid = new.get("customer_id") if new["status"] == "known" else None
    allowed = allowed_ids(case)
    ok = cid is None or allowed is None or cid in allowed
    return new["status"], cid, ok


async def run_case(decider, case: dict) -> dict:
    customer = customer_for(case)
    phones = find_phones(case["customer_said"])
    questions = questions_for(customer, bool(phones))
    situation = ev.situation_for(customer, case["customer_said"], case["agent_asked"], phones)
    start = time.perf_counter()
    answers = await decider.ask(situation, questions)
    ms = (time.perf_counter() - start) * 1000
    return {
        "id": case["id"], "status": case["status"], "tags": case.get("tags", []), "situation": situation,
        "expected": case["expected"], "ms": round(ms), "kinds": {q: s.kind for q, s in questions.items()},
        "answers": {q: [a.answer, round(a.p, 3)] for q, a in answers.items()},
    }


def family(result: dict, question: str) -> str:
    if question.startswith("denied_"):
        return "denied_<candidate>"
    if question == "speaker":
        return f"speaker ({result['status']})"
    return question


def predicted(result: dict, question: str):
    answer, p = result["answers"][question]
    return p >= 0.5 if result["kinds"][question] == "noul" else answer


def actions(result: dict) -> list[tuple[str, bool, bool]]:
    """(action, acted at current thresholds, action was right per labels) for each labelled question."""
    out = []
    for q, exp in result["expected"].items():
        if q not in result["answers"]:
            continue
        answer, p = result["answers"][q]
        if q == "speaker":
            acted = answer not in NOT_A_PERSON and p >= ev.CONFIRM
            out.append(("confirm person", acted, exp not in NOT_A_PERSON and (not acted or answer == exp)))
            out.append(("someone_else", answer == "someone_else" and p >= ev.CONFIRM, exp == "someone_else"))
        elif q.startswith("denied_"):
            out.append(("rule out candidate", p >= ev.RULE_OUT, exp))
        elif q == "denies_owner":
            out.append(("mismatch", p >= ev.DENY, exp))
        elif q == "phone_owner":
            for role in ("self", "other_person"):
                out.append((f"phone {role}", answer == role and p >= ev.PHONE, exp == role))
    return out


def pct(n: int, d: int) -> str:
    return f"{100 * n / d:.0f}%" if d else "–"


def percentile(values: list[float], q: float) -> float:
    s = sorted(values)
    return s[max(0, math.ceil(q * len(s)) - 1)]


def report(results: list[dict], cases: dict[str, dict], decider_name: str, failures: int, timeout_s: float) -> str:
    acc: dict[str, list[bool]] = {}
    for r in results:
        for q, exp in r["expected"].items():
            if q in r["answers"]:
                acc.setdefault(family(r, q), []).append(predicted(r, q) == exp)

    stats: dict[str, dict[str, int]] = {}
    wrong_person = []
    for r in results:
        for name, acted, truth in actions(r):
            s = stats.setdefault(name, {"tp": 0, "fp": 0, "fn": 0, "pos": 0})
            if name == "confirm person":
                exp, (answer, _) = r["expected"]["speaker"], r["answers"]["speaker"]
                right = acted and answer == exp
                s["pos"] += exp not in NOT_A_PERSON
                s["tp"] += right
                s["fp"] += acted and not right
                s["fn"] += exp not in NOT_A_PERSON and not right
                if acted and not right:
                    wrong_person.append(r["id"])
            else:
                s["pos"] += truth
                s["tp"] += acted and truth
                s["fp"] += acted and not truth
                s["fn"] += truth and not acted

    crm = load_btc_tools().crm_get_customer
    moves = [(r["id"], *transition(cases[r["id"]], r, crm)) for r in results]
    bad_moves = [m for m in moves if not m[3]]

    ms = [r["ms"] for r in results]
    lines = [
        f"# Identity decider benchmark: `{decider_name}`",
        "",
        f"Date: {date.today()} · cases: {len(results)} · decider timeout: {timeout_s}s · "
        f"failed calls (timeout / error / bad JSON): {failures}",
        f"Thresholds: CONFIRM={ev.CONFIRM}, RULE_OUT={ev.RULE_OUT}, DENY={ev.DENY}, PHONE={ev.PHONE}",
        "",
        "## Answer accuracy per question",
        "",
        "| Question | Correct | n |",
        "|---|---|---|",
        *[f"| `{k}` | {pct(sum(v), len(v))} | {len(v)} |" for k, v in sorted(acc.items())],
        "",
        "## Actions at current thresholds",
        "",
        "Precision = when code acts, how often it is right. Recall = of the turns that should trigger it, "
        "how many do.",
        "",
        "| Action | Precision | Recall | Acted wrongly | Positives |",
        "|---|---|---|---|---|",
        *[f"| {k} | {pct(s['tp'], s['tp'] + s['fp'])} | {pct(s['tp'], s['pos'])} | {s['fp']} | {s['pos']} |"
          for k, s in stats.items()],
        "",
        f"`speaker` answers that would confirm the wrong person: **{len(wrong_person)}** "
        f"{'(' + ', '.join(wrong_person) + ')' if wrong_person else ''}",
        "",
        "## End to end: answers replayed through `evidence.apply_answers`",
        "",
        f"Turns ending on a profile the speaker is not (would load someone else's data): **{len(bad_moves)}**"
        + (" (" + ", ".join(f"{m[0]} → {m[2]}" for m in bad_moves) + ")" if bad_moves else "")
        + f" · turns ending `known`: {sum(m[1] == 'known' for m in moves)} / {len(moves)}",
        "",
        "## Latency per decider call",
        "",
        "| p50 | p95 | max | > 600 ms | > 2500 ms |",
        "|---|---|---|---|---|",
        f"| {percentile(ms, .5):.0f} ms | {percentile(ms, .95):.0f} ms | {max(ms):.0f} ms | "
        f"{pct(sum(m > 600 for m in ms), len(ms))} | {pct(sum(m > 2500 for m in ms), len(ms))} |",
        "",
        "## Wrong answers",
        "",
        "| Case | Customer said (masked) | Question | Expected | Got |",
        "|---|---|---|---|---|",
    ]
    for r in results:
        for q, exp in r["expected"].items():
            if q in r["answers"] and predicted(r, q) != exp:
                answer, p = r["answers"][q]
                lines.append(f"| {r['id']} | {r['situation']['customer_said']} | `{q}` | {exp} | {answer} ({p}) |")
    lines += [
        "",
        "Notes: LLM confidences are self-reported, not calibrated. With ~70 cases, p95 and the percentages "
        "are rough. Cases: `core/identity/bench/cases.jsonl`.",
    ]
    return "\n".join(lines) + "\n"


def call_identity(scenario: dict, call: dict) -> dict:
    """Channel identity the gateway would pass; no channel id in the scenario → scenario phone (H9)."""
    kind = {"chat_fanpage": "fb_id", "zalo_oa": "zalo_id"}.get(call.get("channel", "hotline"))
    if kind and call.get("channel_identity"):
        return {kind: call["channel_identity"]}
    return {"phone": scenario["customer_phone"]}


async def run_public(decider, crm) -> list[dict]:
    rows = []
    for path in sorted((btc_dir() / "test_set" / "public_sample").glob("*.json")):
        scenario = json.loads(path.read_text())
        hit = crm(phone=scenario["customer_phone"])
        expected = hit["customer_id"] if hit.get("found") and not hit.get("ambiguous") else None
        for call_id, call in scenario["calls"].items():
            for variant in ("customer_turns", "customer_turns_asr"):
                if variant not in call:
                    continue
                identity = call_identity(scenario, call)
                customer = resolve(identity, crm)
                turns = []
                for n, text in enumerate(call[variant], 1):
                    before = customer["status"]
                    asked = bool(questions_for(customer, bool(find_phones(text))))
                    start = time.perf_counter()
                    customer, slots = await ev.identify_turn(customer, text, "", crm, decider, turn=n)
                    ms = (time.perf_counter() - start) * 1000
                    # A change is expected only when an unknown customer types a phone number.
                    expected_change = before == "unknown" and bool(find_phones(text))
                    turns.append({"n": n, "text": text, "before": before, "after": customer["status"],
                                  "decider_called": asked, "ms": round(ms) if asked else None, "slots": slots,
                                  "unexpected": customer["status"] != before and not expected_change})
                end_id = customer.get("customer_id") if customer["status"] == "known" else None
                rows.append({"scenario": scenario["scenario_id"], "call": call_id, "variant": variant,
                             "identity": list(identity)[0], "start": turns[0]["before"], "end": customer["status"],
                             "end_id": end_id, "expected_id": expected, "ok": end_id == expected, "turns": turns})
            print(f"\r{scenario['scenario_id']} {call_id}", end="", flush=True)
    print()
    return rows


def dev_identity(session: dict, crm_rows: dict) -> dict:
    kind = {"chat_fanpage": "fb_id", "zalo_oa": "zalo_id"}.get(session["channel"], "phone")
    value = session.get("channel_identity") or crm_rows[session["customer_id"]]["phone"]
    return {kind: value}


async def run_dev(decider, btc, concurrency: int) -> list[dict]:
    crm, crm_rows = btc.crm_get_customer, {c["customer_id"]: c for c in btc.CRM}
    paths = sorted((btc_dir() / "data" / "dev").glob("S*/S*.json"))
    gate, done, rows = asyncio.Semaphore(concurrency), [0], []

    async def one(path: Path) -> dict:
        session = json.loads(path.read_text())
        identity = dev_identity(session, crm_rows)
        customer = resolve(identity, crm)
        start_status, agent_asked, turns = customer["status"], "", []
        async with gate:
            for t in session["turns"]:
                if t["speaker"] != "C":
                    agent_asked = t["text"]
                    continue
                before, n = customer["status"], len(turns) + 1
                called = bool(questions_for(customer, len(find_phones(t["text"]))))
                draft_block = customer_block(ev.mark_asked(customer, n))
                started = time.perf_counter()
                customer, _ = await ev.identify_turn(customer, t["text"], agent_asked, crm, decider, turn=n)
                ms = (time.perf_counter() - started) * 1000
                turns.append({"n": n, "agent_asked": agent_asked, "text": t["text"], "before": before,
                              "after": customer["status"], "ms": round(ms) if called else None,
                              "redo": customer_block(customer) != draft_block})
        done[0] += 1
        print(f"\r{done[0]}/{len(paths)}", end="", flush=True)
        end_id = customer.get("customer_id") if customer["status"] == "known" else None
        expected = session["customer_id"]
        verdict = "right" if end_id == expected else "wrong person" if end_id else "not identified"
        return {"session": session["session_id"], "persona": session["persona_id"], "channel": session["channel"],
                "identity": list(identity)[0], "start": start_status, "end": customer["status"], "end_id": end_id,
                "expected_id": expected, "verdict": verdict, "evidence": customer.get("evidence", []),
                "turns": turns}

    rows = await asyncio.gather(*(one(p) for p in paths))
    print()
    return list(rows)


def _by_status(turns: list[dict]) -> dict[str, list[dict]]:
    """Turns grouped by the customer status before the turn."""
    groups: dict[str, list[dict]] = {}
    for t in turns:
        groups.setdefault(t["before"], []).append(t)
    return groups


def dev_report(rows: list[dict], decider_name: str, failures: int, timeout_s: float, concurrency: int) -> str:
    turns = [t for r in rows for t in r["turns"]]
    ms = [t["ms"] for t in turns if t["ms"] is not None]
    by_verdict: dict[str, int] = {}
    for r in rows:
        by_verdict[r["verdict"]] = by_verdict.get(r["verdict"], 0) + 1
    personas = sorted({r["persona"] for r in rows})
    changed = [r for r in rows if r["evidence"]]
    lines = [
        f"# Identity on team-generated sessions (`data/dev`): `{decider_name}`",
        "",
        f"Date: {date.today()} · sessions: {len(rows)} · customer turns: {len(turns)} · decider calls: {len(ms)} · "
        f"failed calls: {failures} · timeout: {timeout_s}s · {concurrency} sessions in parallel",
        "",
        "Label = the session's `customer_id`. \"Not identified\" is the safe outcome (no profile loaded); "
        "\"wrong person\" loads someone else's profile.",
        "",
        "| Outcome | Sessions |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in sorted(by_verdict.items())],
        "",
        f"Decider latency: p50 {percentile(ms, .5):.0f} ms · p95 {percentile(ms, .95):.0f} ms · max {max(ms):.0f} ms"
        if ms else "Decider never called",
        "",
        "Turns where the agent draft is redone (customer block changed after identify, §6.5): "
        + " · ".join(f"{status} {sum(t.get('redo', False) for t in group)}/{len(group)}" for status, group in
                     sorted(_by_status(turns).items()))
        + f" · all {sum(t.get('redo', False) for t in turns)}/{len(turns)}",
        "",
        "## By persona",
        "",
        "| Persona | Sessions | Right | Not identified | Wrong person |",
        "|---|---|---|---|---|",
    ]
    for persona in personas:
        rs = [r for r in rows if r["persona"] == persona]
        count = lambda v: sum(r["verdict"] == v for r in rs)  # noqa: E731
        lines.append(f"| {persona} | {len(rs)} | {count('right')} | {count('not identified')} | {count('wrong person')} |")
    lines += ["", "## Sessions where identity changed or did not end right", "",
              "| Session | Persona | Channel | Start → end | Expected | Turn: what triggered it |", "|---|---|---|---|---|---|"]
    for r in rows:
        if r["verdict"] == "right" and not r["evidence"]:
            continue
        why = "; ".join(
            f"T{e['turn']} `{e['question']}`={e['answer']} ({e['p']}) → {e['effect']}: "
            f"\"{next(t['text'] for t in r['turns'] if t['n'] == e['turn'])[:90]}\""
            for e in r["evidence"]
        ) or "no change"
        lines.append(f"| {r['session']} | {r['persona']} | {r['channel']} | {r['start']} → {r['end']} "
                     f"{r['end_id'] or ''} | {r['expected_id']} | {why} |")
    lines += ["", f"Sessions with at least one state change: {len(changed)}. Raw turns: same name `.jsonl`."]
    return "\n".join(lines) + "\n"


def public_report(rows: list[dict], decider_name: str, failures: int, timeout_s: float) -> str:
    turns = [t for r in rows for t in r["turns"]]
    ms = [t["ms"] for t in turns if t["ms"] is not None]
    unexpected = [(r, t) for r in rows for t in r["turns"] if t["unexpected"]]
    lines = [
        f"# Identity on BTC public sample: `{decider_name}`",
        "",
        f"Date: {date.today()} · calls: {len(rows)} (ASR variants counted separately) · customer turns: "
        f"{len(turns)} · decider calls: {len(ms)} · failed calls: {failures} · timeout: {timeout_s}s",
        "",
        f"- Calls ending on the right customer: **{sum(r['ok'] for r in rows)} / {len(rows)}**",
        f"- Unexpected state changes (e.g. a known customer turned into mismatch): **{len(unexpected)}**",
        f"- Decider latency: p50 {percentile(ms, .5):.0f} ms · p95 {percentile(ms, .95):.0f} ms · "
        f"max {max(ms):.0f} ms" if ms else "- Decider never called",
        "",
        "| Scenario | Call | Turns | Identity | Start | End | Expected | OK |",
        "|---|---|---|---|---|---|---|---|",
        *[f"| {r['scenario']} | {r['call']} | {r['variant'].replace('customer_turns', 'text').replace('text_asr', 'asr')} "
          f"| {r['identity']} | {r['start']} | {r['end']} {r['end_id'] or ''} | {r['expected_id'] or 'unknown'} "
          f"| {'✅' if r['ok'] else '❌'} |" for r in rows],
    ]
    if unexpected:
        lines += ["", "## Unexpected changes", "", "| Scenario | Call | Turn | Customer said | Before → after |",
                  "|---|---|---|---|---|"]
        lines += [f"| {r['scenario']} | {r['call']} | {t['n']} | {t['text']} | {t['before']} → {t['after']} |"
                  for r, t in unexpected]
    lines += ["", "Notes: the test set has no agent replies, so the decider sees `agent_asked` empty. "
              "Public sample has no shared-phone or stranger cases; those are in `cases.jsonl`."]
    return "\n".join(lines) + "\n"


async def main_async(args: argparse.Namespace) -> None:
    load_env_file()
    cases = [json.loads(line) for line in (HERE / "cases.jsonl").read_text().splitlines() if line.strip()]
    by_id = {c["id"]: c for c in cases}
    if args.set == "dev":
        decider = LLMDecider(factory=build_model, timeout_s=args.timeout)
        rows = await run_dev(decider, load_btc_tools(), args.concurrency)
        out = Path(args.out or ROOT / "docs/architecture/identity/bench" / f"dev-{args.decider}-{date.today()}.md")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(dev_report(rows, args.decider, decider.failures, args.timeout, args.concurrency))
        out.with_suffix(".jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        print(f"Report: {out}")
        return
    if args.set == "public":
        decider = LLMDecider(factory=build_model, timeout_s=args.timeout)
        rows = await run_public(decider, load_btc_tools().crm_get_customer)
        out = Path(args.out or ROOT / "docs/architecture/identity/bench" / f"public-{args.decider}-{date.today()}.md")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(public_report(rows, args.decider, decider.failures, args.timeout))
        out.with_suffix(".jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        print(f"Report: {out}")
        return
    if args.replay:
        saved = Path(args.replay)
        results = [json.loads(line) for line in saved.read_text().splitlines() if line.strip()]
        # Older files saved failed calls as all-"unclear"; newer ones as "failed".
        failures = sum(all(a in (["unclear", 0.0], ["failed", 0.0]) for a in r["answers"].values()) for r in results)
        out = Path(args.out or saved.with_suffix(".md"))
        out.write_text(report(results, by_id, args.decider, failures, args.timeout))
        print(f"Report: {out}")
        return
    decider = LLMDecider(factory=build_model, timeout_s=args.timeout)
    results = []
    for i, case in enumerate(cases, 1):
        results.append(await run_case(decider, case))
        print(f"\r{i}/{len(cases)}", end="", flush=True)
    print()
    out = Path(args.out or ROOT / "docs/architecture/identity/bench" / f"{args.decider}-{date.today()}.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report(results, by_id, args.decider, decider.failures, args.timeout))
    out.with_suffix(".jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results))
    print(f"Report: {out}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--decider", default="llm", choices=["llm"])
    parser.add_argument("--timeout", type=float, default=10.0, help="Seconds; high so raw latency is visible")
    parser.add_argument("--out", default="")
    parser.add_argument("--set", default="synthetic", choices=["synthetic", "public", "dev"])
    parser.add_argument("--concurrency", type=int, default=6, help="dev set: sessions run in parallel")
    parser.add_argument("--replay", default="", help="Saved .jsonl: recompute the report without calling the model")
    asyncio.run(main_async(parser.parse_args()))


if __name__ == "__main__":
    main()
