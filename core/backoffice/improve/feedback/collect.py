"""Join explicit call mappings to episode outcomes and evaluator metadata."""

from __future__ import annotations

import hashlib
import hmac
import math

from core.memory.config import EPISODE_SLOTS, FACT_TTL_DAYS, OUTCOMES

_ERROR = "Invalid feedback input"
_SLOTS = frozenset(FACT_TTL_DAYS) | frozenset(EPISODE_SLOTS)
_CALLS = {"call_1", "call_2", "call_3"}


def _invalid():
    raise ValueError(_ERROR)


def _identifier(value):
    if not isinstance(value, str) or not value.strip():
        _invalid()
    return value


def _ref(key, domain, value):
    return hmac.new(key, (domain + ":" + value).encode("utf-8"), hashlib.sha256).hexdigest()


def _metric(section, name):
    if name not in section:
        _invalid()
    value = section[name]
    if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)):
        _invalid()
    return value


def _turn(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        _invalid()
    return value


async def collect_feedback(pool, mapping: list[dict], report: dict, *, run_id: str, id_key: bytes,
                           customer_repeat_evidence: list[dict] | None = None,
                           synthetic_authorized: bool = False) -> dict:
    """Return whitelisted, pseudonymized metadata; never infer absent evidence.

    Customer repeat evidence is externally asserted, not independently verified.
    It is an optional list keyed by scenario_id and call, with a whitelisted slot
    and two customer turn indices; free text is never included in the output.
    """
    if synthetic_authorized is not True:
        raise PermissionError("Feedback import requires synthetic authorization")
    _identifier(run_id)
    if not isinstance(id_key, bytes) or len(id_key) < 32:
        _invalid()
    if not isinstance(mapping, list) or not mapping:
        _invalid()
    if not isinstance(report, dict) or not isinstance(report.get("system"), dict):
        _invalid()
    system = report["system"]
    sections = ("repeat_question_rate", "task_success_rate", "hallucination_rate", "guardrail_violations")
    if any(not isinstance(system.get(name), dict) for name in sections):
        _invalid()
    carry = system.get("context_carryover_rate")
    if carry is not None and not isinstance(carry, dict):
        _invalid()
    price_promo = system["hallucination_rate"].get("price_promo_only")
    if price_promo is not None and not isinstance(price_promo, dict):
        _invalid()
    price_value = _metric(price_promo, "value") if price_promo is not None else None
    price_wrong = _metric(price_promo, "wrong") if price_promo is not None else None
    price_total = _metric(price_promo, "total") if price_promo is not None else None
    if price_promo is not None and (
        any(isinstance(n, bool) or not isinstance(n, int) or n < 0 for n in (price_wrong, price_total))
        or price_wrong > price_total
    ):
        _invalid()
    metrics = {
        "repeat_question_rate": _metric(system["repeat_question_rate"], "value"),
        "context_carryover_rate": _metric(carry, "value") if carry is not None else None,
        "task_success_rate": _metric(system["task_success_rate"], "value"),
        "hallucination_rate": _metric(system["hallucination_rate"], "value"),
        "hallucination_rate_price_promo": price_value,
        "hallucination_rate_price_promo_wrong": price_wrong,
        "hallucination_rate_price_promo_total": price_total,
        "guardrail_violations": _metric(system["guardrail_violations"], "total"),
    }
    calls = []
    indexed = {}
    sessions = set()
    for item in mapping:
        if not isinstance(item, dict):
            _invalid()
        scenario = _identifier(item.get("scenario_id"))
        call = _identifier(item.get("call"))
        session = _identifier(item.get("session_id"))
        if call not in _CALLS or (scenario, call) in indexed or session in sessions:
            _invalid()
        record = {"scenario_ref": _ref(id_key, "scenario", scenario), "call": call,
                  "session_ref": _ref(id_key, "session", session), "outcome": None,
                  "outcome_status": "missing", "evidence": []}
        indexed[(scenario, call)] = record
        sessions.add(session)
        calls.append(record)

    for section_name, list_name, kind in (
        ("repeat_question_rate", "examples", "repeat_question"),
        ("task_success_rate", "failures", "task_failure"),
        ("hallucination_rate", "examples", "hallucination"),
        ("guardrail_violations", "examples", "guardrail_violation"),
    ):
        examples = system[section_name].get(list_name, [])
        if not isinstance(examples, list):
            _invalid()
        for example in examples:
            if not isinstance(example, dict):
                _invalid()
            scenario = _identifier(example.get("scenario"))
            call = _identifier(example.get("call"))
            if (scenario, call) not in indexed:
                _invalid()
            evidence = {"kind": kind}
            if kind == "repeat_question":
                slot = _identifier(example.get("slot"))
                question_type = example.get("type")
                if question_type not in ("open", "confirm"):
                    _invalid()
                evidence.update(turn=_turn(example.get("turn")), slot=slot if slot in _SLOTS else "other", question_type=question_type)
            elif kind == "hallucination":
                field = _identifier(example.get("field"))
                category = "price" if field.startswith(("price", "list_price")) else "promo" if field.startswith("promo") else "other"
                evidence.update(turn=_turn(example.get("turn")), field=category)
            elif kind == "guardrail_violation":
                violation = example.get("type")
                if violation not in ("pii", "over_escalation", "claims_human"):
                    _invalid()
                evidence["violation_type"] = violation
            indexed[(scenario, call)]["evidence"].append(evidence)

    if customer_repeat_evidence is not None:
        if not isinstance(customer_repeat_evidence, list):
            _invalid()
        for observation in customer_repeat_evidence:
            if not isinstance(observation, dict):
                _invalid()
            scenario = _identifier(observation.get("scenario_id"))
            call = _identifier(observation.get("call"))
            slot = _identifier(observation.get("slot"))
            previous_turn = _turn(observation.get("previous_turn"))
            turn = _turn(observation.get("turn"))
            if (scenario, call) not in indexed or slot not in _SLOTS or previous_turn >= turn:
                _invalid()
            indexed[(scenario, call)]["evidence"].append({
                "kind": "customer_repeat", "slot": slot, "previous_turn": previous_turn, "turn": turn,
            })

    async with pool.connection() as conn:
        cursor = await conn.execute("SELECT session_id, outcome FROM episodes WHERE session_id = ANY(%s)", (list(sessions),))
        rows = await cursor.fetchall()
    by_session = {row["session_id"]: row["outcome"] for row in rows}
    available = 0
    for item in mapping:
        outcome = by_session.get(item["session_id"])
        if outcome is not None:
            if outcome not in OUTCOMES:
                _invalid()
            record = indexed[(item["scenario_id"], item["call"])]
            record["outcome"] = outcome
            record["outcome_status"] = "available"
            available += 1
    return {"schema_version": 1, "run_ref": _ref(id_key, "run", run_id), "calls": calls,
            "metrics": metrics, "coverage": {"mapping_count": len(calls), "outcomes_available": available,
            "outcomes_missing": len(calls) - available, "report_examples_may_be_truncated": True}}
