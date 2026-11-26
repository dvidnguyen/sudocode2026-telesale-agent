"""Orders shipped to the address the customer last gave: scripted calls with the real model, automatic mode.

    HARNESS_OBSERVER_PROVIDER=openai HARNESS_OBSERVER_MODEL=gpt-4.1-mini HARNESS_JUDGE=off \\
    PYTHONPATH=. python -m eval.runners.address_cases --set dev --repeat 3 --out eval/runs/<name>/dev.json

Cases: eval/testsets/address/cases.json (`dev` = used while fixing, `blind` = written before the fix; `heldout` = by gpt-4.1 after the
code was frozen).
Stops a call at the first order. Result per call: `ok` (order on the expected address), `short` (right
place, part of the address left out), `wrong` (order on another address),
`early` (order before the customer gave that address: another fault, no read-back), `none` (no order). `errors` = address errors the tool returned.
Needs Postgres (throwaway schema, as run_scenarios) unless `--no-db`.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
from collections import Counter
from contextlib import asynccontextmanager
from pathlib import Path

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

import run_eval
from app import CallAgent
from config.env import load_env_file
from core.agent import pii
from core.agent.normalize import fold
from core.memory.connect import MemoryDB
from eval.runners.run_scenarios import production_agents

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "eval" / "testsets" / "address" / "cases.json"
PHONE, ON = "0984726714", "2026-10-15"
NUDGES = ["Đúng rồi em, em lên đơn đi."] * 2  # after the script, so that a call that only needs one more yes gets it
FILLERS = {"so", "nha", "duong", "p", "phuong", "q", "quan"}
CASE_TIMEOUT_S = 90
ADDRESS_ERRORS = {"invalid_address", "address_unconfirmed", "address_changed", "missing_address"}


def place(text: str) -> str:
    """Folded words without the fillers people drop or add ("số", "đường", "P.")."""
    return " ".join(w for w in re.findall(r"\w+", fold(text)) if w not in FILLERS)


def same(wanted: str, address: str) -> bool:
    return " ".join(place(wanted).split()[:3]) in place(address)


async def play(agent, sid: str, case: dict) -> dict:
    await agent.start_call(sid, {"phone": PHONE}, ON)
    config = agent._config(sid)
    if case.get("brief_address"):
        customer = (await agent.graph.aget_state(config)).values["customer"]
        fact = {"value": case["brief_address"], "observed_at": "2026-09-20", "stale": False}
        brief = {"is_returning": True, "customer_id": customer["customer_id"], "n_previous_sessions": 1, "must_not_ask": ["address"],
                 "last_session": {"date": "2026-09-20", "channel": "hotline", "summary": "Khách mua quạt, đã giao.", "outcome": "chot_don"},
                 "profile_facts": {"address": fact}, "suggested_opening": "Dạ em chào chị Hoa ạ."}
        await agent.graph.aupdate_state(config, {"brief": brief})
    said, errors, seen = [], [], 0
    for n, text in enumerate([*case["turns"], *NUDGES], 1):
        reply = await agent.respond(sid, text)
        said.append([text, reply])
        values = (await agent.graph.aget_state(config)).values
        messages = values["messages"]
        calls = {c["id"]: c for m in messages if isinstance(m, AIMessage) for c in m.tool_calls}
        for m in messages[seen:]:
            if not isinstance(m, ToolMessage) or m.name != "order__create":
                continue
            result = json.loads(m.content)
            if result.get("error"):
                errors.append([n, result["error"], calls[m.tool_call_id]["args"].get("address")])
            elif result.get("order_id"):
                address = pii.restore(str((result.get("_args") or {}).get("address")), values.get("pii"))
                right = same(case["expect"], address) and not (case.get("not") and same(case["not"], address))
                if not right and (words := set(place(address).split())) and words <= set(place(" ".join(case["turns"])).split()) \
                        and not (case.get("not") and same(case["not"], address)) and len(words & set(place(case["expect"]).split())) >= 2:
                    right = None  # the right place, not all of the address
                given = next((i for i, t in enumerate(case["turns"], 1) if case["expect"] in t), 0)  # 0 = remembered address
                result = "ok" if right else "short" if right is None else "early" if n < given else "wrong"
                return {"result": result, "turn": n, "address": address, "errors": errors, "said": said}
        seen = len(messages)
    return {"result": "none", "turn": None, "address": None, "errors": errors, "said": said}


@asynccontextmanager
async def in_memory(_scenario: dict, _mode: str):
    """The same agent without Postgres: checkpoints in memory, no long-term memory, in-process BTC tools."""
    agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), observer=run_eval.build_observer())
    try:
        yield agent, None
    finally:
        agent.close()


async def main_async(a) -> dict:
    cases = [c for c in json.loads(CASES.read_text(encoding="utf-8")) if c["set"] == a.set and (not a.ids or c["id"] in a.ids)]
    make = in_memory if a.no_db else production_agents(retriever=None, observer=run_eval.build_observer())
    gate, rows = asyncio.Semaphore(a.workers), []

    async def one(case: dict, r: int) -> None:
        async with gate, make({"scenario_id": f"addr-{case['id']}-{r}", "calls": {}}, "full") as (agent, _m):
            try:
                for attempt in range(2):  # a model request that hangs (network) is played again once
                    try:
                        out = await asyncio.wait_for(play(agent, f"addr-{case['id']}-{r}-{attempt}", case), CASE_TIMEOUT_S)
                        break
                    except asyncio.TimeoutError:
                        out = {"result": "error", "errors": [[0, "timeout", ""]], "turn": None, "address": None, "said": []}
            except Exception as exc:
                out = {"result": "error", "errors": [[0, type(exc).__name__, str(exc)[:120]]], "turn": None, "address": None, "said": []}
        rows.append({"id": case["id"], "kind": case["kind"], "run": r, **out})
        print(case["id"], r, out["result"], out["turn"], out["address"], out["errors"], flush=True)

    await asyncio.gather(*(one(c, r) for c in cases for r in range(a.repeat)))
    return {"set": a.set, "repeat": a.repeat, "summary": dict(Counter(x["result"] for x in rows)),
            "address_errors": sum(e[1] in ADDRESS_ERRORS for x in rows for e in x["errors"]),
            "rows": sorted(rows, key=lambda x: (x["id"], x["run"]))}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--set", choices=["dev", "blind", "heldout", "heldout2"], default="dev")
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--no-db", action="store_true", help="no Postgres: checkpoints in memory, no long-term memory")
    ap.add_argument("--ids", nargs="*")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    load_env_file(".env")
    out = asyncio.run(main_async(a))
    print(out["summary"], "address errors:", out["address_errors"])
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
