"""Replay a trace through several observers and measure how much they agree (observer bias check).

    .venv/bin/python eval/runners/observer_agreement.py TRACE.jsonl \\
        --observers openai/gpt-4.1-mini,deepseek/deepseek-v4-flash [--rules] [--out report.json]

Each trace turn is rebuilt (customer text as the model saw it, tool calls and results, the reply) and given to every
observer, so the observers see identical text and any difference is theirs, not the agent's run-to-run noise.
`rules` = no model: only the rule-based claims (price / promo / stock / freeship), the part no model touches.

Reported per observer pair: intent agreement; claim agreement on the model-added fields (`MODEL_CLAIMS`: delivery /
return days, warranty, fee, restock, policy version, is_human) and on the rule fields; question slots; `facts_used`
overlap. Disagreements go to `--out` for a human to read: where two observers differ, at least one is wrong.

The Call Brief is rebuilt from what the trace keeps of it (`_brief` at the first turn of a call: slot names, products, blockers; not the fact values), so labels can differ
slightly from the original run; the comparison between observers is still like for like.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from config.env import load_env_file  # noqa: E402

load_env_file(ROOT / ".env")

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage  # noqa: E402

from core.llm.factory import build_model  # noqa: E402
from core.agent.observe import MODEL_CLAIMS, call_products, focus_sku_of, observe_turn, turn_messages  # noqa: E402


def brief_of(row: dict) -> dict | None:
    """Call Brief as far as the trace keeps it (turn 1 of a call): slots known, products, blockers."""
    b = row.get("_brief")
    if not b:
        return None
    return {"must_not_ask": b.get("must_not_ask") or [], "profile_facts": {k: {"value": ""} for k in b.get("facts") or []},
            "open_blockers": b.get("blockers") or [], "products_advised": [{"sku": s} for s in b.get("products") or []]}


def turn_of(row: dict) -> list[BaseMessage]:
    """The messages of one trace turn, as the observer got them (masked / normalised customer text)."""
    seen = row.get("_customer_text_norm") or row.get("customer_text") or ""
    out: list[BaseMessage] = [HumanMessage(seen)]
    for i, call in enumerate(row.get("tool_calls") or []):
        name = str(call["name"]).replace(".", "__")
        cid = f"t{row['turn']}-{i}"
        out.append(AIMessage("", tool_calls=[{"name": name, "args": call.get("args") or {}, "id": cid}]))
        out.append(ToolMessage(json.dumps(call.get("result") or {}, ensure_ascii=False), tool_call_id=cid, name=name))
    out.append(AIMessage(row.get("agent_text") or ""))
    return out


def calls_of(rows: list[dict]) -> dict[tuple, list[dict]]:
    calls: dict[tuple, list[dict]] = {}
    for r in sorted(rows, key=lambda r: (r["scenario_id"], r["call"], r["turn"])):
        calls.setdefault((r["scenario_id"], r["call"]), []).append(r)
    return calls


async def extract(model, rows: list[dict], sem: asyncio.Semaphore) -> dict[tuple, dict]:
    """{(scenario, call, turn): {"intent", "claims", "questions", "facts_used"}} for one observer."""
    out: dict[tuple, dict] = {}

    async def one(key, history, brief, n, turn, on):
        async with sem:
            note = await observe_turn(model, n, turn, brief, focus_sku=focus_sku_of(history, brief),
                                      products=call_products(history, brief), on=on)
        out[key] = {"intent": note.intent, "source": note.source,
                    "claims": sorted({(c["field"].split(":")[0], str(c["value"])) for c in note.claims}),
                    "questions": sorted(q["slot"] for q in note.questions), "facts_used": sorted(note.facts_used)}

    jobs = []
    for (sid, call), turns in calls_of(rows).items():
        history: list[BaseMessage] = []
        brief = None
        for row in turns:
            brief = brief_of(row) or brief
            turn = turn_of(row)
            history += turn
            n, _ = turn_messages(history)
            jobs.append(one((sid, call, row["turn"]), list(history), brief, n, turn, None))
    await asyncio.gather(*jobs)
    return out


def jaccard(a: set, b: set) -> float:
    return 1.0 if not (a | b) else len(a & b) / len(a | b)


def compare(a: dict, b: dict) -> dict:
    keys = sorted(set(a) & set(b))
    model_claim = lambda x: {c for c in x["claims"] if c[0] in MODEL_CLAIMS}  # noqa: E731
    rule_claim = lambda x: {c for c in x["claims"] if c[0] not in MODEL_CLAIMS}  # noqa: E731
    out = {"turns": len(keys), "intent_agree": sum(a[k]["intent"] == b[k]["intent"] for k in keys),
           "model_claims": {"both": 0, "a_only": 0, "b_only": 0}, "rule_claims": {"both": 0, "a_only": 0, "b_only": 0},
           "question_slots_agree": sum(a[k]["questions"] == b[k]["questions"] for k in keys),
           "facts_used_jaccard": round(sum(jaccard(set(a[k]["facts_used"]), set(b[k]["facts_used"])) for k in keys) / max(1, len(keys)), 3),
           "disagreements": []}
    for k in keys:
        for name, pick in (("model_claims", model_claim), ("rule_claims", rule_claim)):
            x, y = pick(a[k]), pick(b[k])
            out[name]["both"] += len(x & y)
            out[name]["a_only"] += len(x - y)
            out[name]["b_only"] += len(y - x)
            if x != y:
                out["disagreements"].append({"turn": list(k), "kind": name, "a_only": sorted(x - y), "b_only": sorted(y - x)})
        if a[k]["intent"] != b[k]["intent"]:
            out["disagreements"].append({"turn": list(k), "kind": "intent", "a": a[k]["intent"], "b": b[k]["intent"]})
    return out


async def main_async(args) -> int:
    rows = [json.loads(line) for line in Path(args.trace).read_text(encoding="utf-8").splitlines() if line.strip()]
    sem = asyncio.Semaphore(args.concurrency)
    names = [n for n in args.observers.split(",") if n]
    models = {"rules": None}
    for name in names:
        provider, _, model = name.partition("/")
        models[name] = build_model(provider, model or None)
    wanted = (["rules"] if args.rules else []) + names
    extracted = dict(zip(wanted, await asyncio.gather(*(extract(models[n], rows, sem) for n in wanted))))
    report = {"trace": args.trace, "turns": len(rows), "observers": wanted, "pairs": {}}
    for i, x in enumerate(wanted):
        for y in wanted[i + 1:]:
            cmp = compare(extracted[x], extracted[y])
            report["pairs"][f"{x} vs {y}"] = cmp
            n = cmp["turns"]
            mc, rc = cmp["model_claims"], cmp["rule_claims"]
            print(f"\n{x}  vs  {y}   ({n} lượt, cùng văn bản)")
            print(f"  intent giống nhau        {cmp['intent_agree']}/{n}")
            print(f"  claim do model thêm      cả hai {mc['both']} | chỉ {x}: {mc['a_only']} | chỉ {y}: {mc['b_only']}")
            print(f"  claim từ luật            cả hai {rc['both']} | chỉ {x}: {rc['a_only']} | chỉ {y}: {rc['b_only']}")
            print(f"  slot câu hỏi giống nhau  {cmp['question_slots_agree']}/{n}")
            print(f"  facts_used (Jaccard)     {cmp['facts_used_jaccard']}")
    report["sources"] = {n: dict(Counter(v["source"] for v in extracted[n].values())) for n in wanted}
    report["extractions"] = {n: {"|".join(map(str, k)): v for k, v in extracted[n].items()} for n in wanted}  # for observer_worksheet.py
    if args.out:
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\n→ {args.out}")
    return 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("trace")
    ap.add_argument("--observers", required=True, help="comma list of provider/model (openai/gpt-4.1-mini,deepseek/deepseek-v4-flash)")
    ap.add_argument("--rules", action="store_true", help="also compare against rules only (no model)")
    ap.add_argument("--concurrency", type=int, default=6)
    ap.add_argument("--out")
    raise SystemExit(asyncio.run(main_async(ap.parse_args())))


if __name__ == "__main__":
    main()
