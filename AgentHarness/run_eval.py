"""Public-scenario harness runner. Evaluator labels never enter the agent context."""

from __future__ import annotations

import argparse
import asyncio
import json
import platform
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path
from time import perf_counter

from AgentHarness.apps.bootstrap import create_service
from AgentHarness.contracts.models import ChatRequest
from AgentHarness.guardrails import clean


async def run(args):
    out = Path(args.out)
    if out.exists():
        raise FileExistsError(
            "Output exists; choose a new --out to keep runs reproducible"
        )
    work = out.parent / (out.stem + "_artifacts")
    if (work / "trace.jsonl").exists():
        raise FileExistsError("Artifacts already exist; choose another output name")
    started = perf_counter()
    counts = {"scenarios": 0, "turns": 0, "fallbacks": 0}
    async with create_service(args.provider, work) as service:
        for path in sorted(Path(args.scenarios).glob("*.json")):
            if path.name.startswith("_"):
                continue
            scenario = json.loads(path.read_text(encoding="utf-8"))
            current = date(2026, 10, 15)
            if args.limit and counts["scenarios"] >= args.limit:
                break
            counts["scenarios"] += 1
            for call, spec in sorted(scenario["calls"].items()):
                current = (
                    date.fromisoformat(spec["call_date"])
                    if spec.get("call_date")
                    else current + timedelta(days=spec.get("days_later", 0))
                )
                session = scenario["scenario_id"] + "-" + call
                channel = spec.get("channel", "hotline")
                identity = spec.get("channel_identity") or scenario["customer_phone"]
                # Seed only explicit history from the scenario, never facts_established/success_if.
                history = spec.get("seed_history", [])
                if history and args.config == "full":
                    crm = await service.tools.call(
                        "crm.get_customer", {"phone": scenario["customer_phone"]}
                    )
                    cid = crm.get("customer_id")
                    if cid:
                        items = history if isinstance(history, list) else [history]
                        for i, entry in enumerate(items):
                            facts = entry.get(
                                "facts", entry.get("facts_established", {})
                            )
                            writes = [
                                {
                                    "key": k,
                                    "value": v,
                                    "op": "set",
                                    "source": f"seed_history#{i}",
                                    "source_kind": "seed",
                                    "customer_id": cid,
                                    "on": entry.get("date", current.isoformat()),
                                }
                                for k, v in facts.items()
                            ]
                            await service.memory.write(
                                cid,
                                f"seed-{scenario['scenario_id']}-{i}",
                                clean(writes),
                                [
                                    {
                                        "role": "assistant",
                                        "content": clean(entry.get("summary", "")),
                                    }
                                ],
                                metadata={
                                    "on": entry.get("date", current.isoformat()),
                                    "channel": entry.get("channel", "hotline"),
                                },
                            )
                turns = spec.get("customer_turns_asr", spec.get("customer_turns", []))
                for index, text in enumerate(turns, 1):
                    result = await service.chat(
                        ChatRequest(
                            request_id=f"{service.run_id}:{session}:{index}",
                            session_id=session,
                            scenario_id=scenario["scenario_id"],
                            call=call,
                            channel=channel,
                            channel_identity=identity,
                            call_date=current,
                            text=text,
                            config=args.config,
                            input_mode=spec.get("input_mode", "clean"),
                        )
                    )
                    counts["turns"] += 1
                    counts["fallbacks"] += result.status == "fallback"
                    if args.turn_delay:
                        await asyncio.sleep(args.turn_delay)
                await service.end_session(session)
            print(
                json.dumps({"scenario": scenario["scenario_id"], **counts}), flush=True
            )
        metadata = {
            **counts,
            "run_id": service.run_id,
            "model": service.llm.model,
            "parameters": getattr(service.llm, "parameters", {}),
            "config": args.config,
            "memory": "mock",
            "rag": "mock",
            "elapsed_seconds": round(perf_counter() - started, 2),
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "official_latency_sample": False,
            "notes": "Buffered guarded answers. Small-sample smoke results, not official p95. PII is redacted.",
        }
    out.parent.mkdir(parents=True, exist_ok=True)
    if (work / "trace.jsonl").exists():
        shutil.copyfile(work / "trace.jsonl", out)
    else:
        out.write_text("", encoding="utf-8")
    (work / "run_metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(metadata, ensure_ascii=False, indent=2))


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenarios", required=True)
    parser.add_argument(
        "--config", choices=["full", "baseline_no_memory"], required=True
    )
    parser.add_argument("--out", required=True)
    parser.add_argument(
        "--provider", choices=["fake", "gemini", "openai", "deepseek"], default=None
    )
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument(
        "--turn-delay",
        type=float,
        default=0,
        help="Seconds between customer turns for quota-limited Gemini keys",
    )
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
