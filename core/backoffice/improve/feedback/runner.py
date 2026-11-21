"""Synthetic C.4 handoff and evaluator join; snapshots contain sensitive identifiers."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import selectors
import sys
import tempfile

from core.backoffice.improve.feedback.collect import collect_feedback, _ref
from core.backoffice.improve.feedback.__main__ import _publish
from core.memory.config import OUTCOMES


def scenario_digest(scenario):
    payload = {"scenario": scenario, "call_order": list(scenario.get("calls", {}))}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


class Handoff:
    def __init__(self, path, run_id, config, execution_id, scenarios, *, closing_turn=True):
        self.path = Path(path)
        self.data = {"schema_version": 1, "run_id": run_id, "config": config,
                     "execution_id": execution_id, "calls": [], "trace_sha256": None,
                     "closing_turn": closing_turn,
                     "scenario_sha256": {s["scenario_id"]: scenario_digest(s) for s in scenarios}}
        if len(self.data["scenario_sha256"]) != len(scenarios):
            raise ValueError("Duplicate scenario identity")
        # Never overwrite another execution, including an interrupted one.
        with self.path.open("x", encoding="utf-8") as stream:
            json.dump(self.data, stream)

    def save(self):
        name = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent,
                                             prefix=".c5-handoff-", delete=False) as stream:
                name = stream.name
                json.dump(self.data, stream, ensure_ascii=False, allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, self.path)
            name = None
        finally:
            if name is not None:
                os.unlink(name)

    def start(self, identity, call_ref):
        item = {"scenario_id": identity.scenario, "call": identity.call, "session_id": identity.session,
                "call_ref": call_ref, "lifecycle": "started", "outcome": None, "outcome_status": "missing"}
        if any((x["scenario_id"], x["call"]) == (identity.scenario, identity.call) for x in self.data["calls"]):
            raise ValueError("Duplicate feedback call identity")
        self.data["calls"].append(item)
        self.save()
        return item

    def finish(self, item, result, *, interrupted=False, restricted=False, privacy_unverified=False):
        item["lifecycle"] = "interrupted" if interrupted else "ended"
        outcome = getattr(result, "outcome", None)
        scenario_calls = [c for c in self.data["calls"] if c["scenario_id"] == item["scenario_id"]]
        statuses = {c["outcome_status"] for c in scenario_calls}
        if restricted or getattr(result, "deleted", False) or "restricted" in statuses:
            for call in scenario_calls:
                call.update(outcome=None, outcome_status="restricted")
        elif privacy_unverified or "privacy_unverified" in statuses:
            for call in scenario_calls:
                call.update(outcome=None, outcome_status="privacy_unverified")
        elif not interrupted and getattr(result, "summary_ok", False) and outcome in OUTCOMES:
            item.update(outcome=outcome, outcome_status="available")
        self.save()

    def finalize(self, trace):
        self.data["trace_sha256"] = hashlib.sha256(Path(trace).read_bytes()).hexdigest()
        self.save()


class _SnapshotPool:
    def __init__(self, calls):
        self.calls = calls

    def connection(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def execute(self, query, params):
        return self

    async def fetchall(self):
        return [{"session_id": c["session_id"], "outcome": c["outcome"]}
                for c in self.calls if c["outcome_status"] == "available"]


async def join(snapshot, trace, scenarios, key):
    """Evaluate exactly the recorded trace with the bundled evaluator, not an official report."""
    if len(key) < 32 or snapshot.get("schema_version") != 1:
        raise ValueError("Invalid feedback input")
    digest = hashlib.sha256(Path(trace).read_bytes()).hexdigest()
    if not snapshot.get("trace_sha256") or digest != snapshot["trace_sha256"]:
        raise ValueError("Trace does not match completed handoff")
    calls = snapshot["calls"]
    if not calls:
        raise ValueError("No registered calls")
    by_call = {(c["scenario_id"], c["call"]): c for c in calls}
    rows = [json.loads(line) for line in Path(trace).read_text(encoding="utf-8").splitlines() if line.strip()]
    if any((r["scenario_id"], r["call"]) not in by_call or r["run_id"] != snapshot["run_id"]
           or r["config"] != snapshot["config"] for r in rows):
        raise ValueError("Trace identity mismatch")
    path = Path(__file__).resolve().parents[4] / "BTC-Data-Vong1-TEAMS/eval/reference_eval.py"
    spec = importlib.util.spec_from_file_location("c5_reference_eval", path)
    evaluator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(evaluator)
    all_scenarios = evaluator.load_scenarios(str(scenarios))
    included = {r["scenario_id"] for r in rows}
    if not included or not included <= all_scenarios.keys():
        raise ValueError("Missing evaluator scenarios")
    if any(scenario_digest(all_scenarios[s]) != snapshot["scenario_sha256"].get(s) for s in included):
        raise ValueError("Evaluator scenarios changed since execution")
    restricted = {c["scenario_id"] for c in calls if c["outcome_status"] in ("restricted", "privacy_unverified")}
    scored = included - restricted
    trace_by_call = evaluator.load_trace(str(trace))
    if scored:
        system = evaluator.evaluate({s: all_scenarios[s] for s in scored},
                                    {k: v for k, v in trace_by_call.items() if k[0] in scored})
    else:
        system = {"repeat_question_rate": {"value": None}, "task_success_rate": {"value": None},
                  "hallucination_rate": {"value": None}, "guardrail_violations": {"total": None}}
    report = {"system": system}
    omitted = 0
    for section, name in (("repeat_question_rate", "examples"), ("task_success_rate", "failures"),
                          ("hallucination_rate", "examples"), ("guardrail_violations", "examples")):
        examples = report["system"][section].get(name, [])
        kept = [e for e in examples if (e["scenario"], e["call"]) in by_call]
        omitted += len(examples) - len(kept)
        report["system"][section][name] = kept
    result = await collect_feedback(_SnapshotPool(calls), calls, report, run_id=snapshot["run_id"],
                                    id_key=key, synthetic_authorized=True)
    result.update(execution_ref=_ref(key, "execution", snapshot["execution_id"]), config=snapshot["config"],
                  evaluator_scope="trace_scenarios_only", official_report=False)
    expected_calls = {(s, call) for s in scored for call in all_scenarios[s]["calls"]}
    traced_calls = set(trace_by_call)
    complete_turns = all(
        [r["turn"] for r in trace_by_call[(s, call)]] ==
        list(range(1, len(spec.get("customer_turns_asr") or spec["customer_turns"]) + 1 + int(snapshot["closing_turn"])))
        and [r["customer_text"] for r in trace_by_call[(s, call)]] ==
        (list(spec.get("customer_turns_asr") or spec["customer_turns"]) + ([""] if snapshot["closing_turn"] else []))
        for s in scored for call, spec in all_scenarios[s]["calls"].items()
        if (s, call) in trace_by_call
    )
    eligible = (isinstance(snapshot.get("closing_turn"), bool) and scored == included == set(snapshot["scenario_sha256"])
                and expected_calls == traced_calls and complete_turns and all(c["lifecycle"] == "ended" for c in calls))
    scenario_manifest = json.dumps({s: snapshot["scenario_sha256"][s] for s in sorted(scored)},
                                   sort_keys=True, separators=(",", ":"))
    result.update(scenario_set_ref=_ref(key, "scenario_set", scenario_manifest), closing_turn=snapshot["closing_turn"],
                  evaluator_sha256=hashlib.sha256(path.read_bytes()).hexdigest(), comparison_eligible=eligible)
    for record, call in zip(result["calls"], calls):
        record.update(call_ref=call["call_ref"], lifecycle=call["lifecycle"], outcome_status=call["outcome_status"])
    result["coverage"].update(trace_scenarios=len(included), scored_scenarios=len(scored),
                              restricted_scenarios_excluded=len(included & restricted),
                              registered_scenarios=len({c["scenario_id"] for c in calls}),
                              unmapped_examples_omitted=omitted)
    return result


def main():
    parser = argparse.ArgumentParser(description="Join a synthetic runner handoff to its own trace and bundled evaluator.")
    parser.add_argument("--handoff", required=True)
    parser.add_argument("--trace", required=True)
    parser.add_argument("--scenarios", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--synthetic-authorized", action="store_true")
    args = parser.parse_args()
    try:
        if not args.synthetic_authorized:
            raise ValueError("Synthetic authorization required")
        from config.env import load_env_file
        load_env_file()
        snapshot = json.loads(Path(args.handoff).read_text(encoding="utf-8"))
        factory = (lambda: asyncio.SelectorEventLoop(selectors.SelectSelector())) if sys.platform == "win32" else None
        with asyncio.Runner(loop_factory=factory) as runner:
            result = runner.run(join(snapshot, args.trace, args.scenarios, os.environ.get("FEEDBACK_HMAC_KEY", "").encode()))
        _publish(args.out, result)
    except Exception:
        print("Feedback evaluation failed.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
