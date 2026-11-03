"""The only place that changes `state.customer`. Pure functions: (customer, evidence) → new customer.

Safety rules (docs/architecture/identity.md §8):
- a known customer is never switched to another person; a different self-introduction → mismatch;
- ambiguous / mismatch resolve only on a name that matches exactly one candidate;
- after MAX_CONFIRM unanswered confirmations → unknown with a fresh provisional id (fail closed).
"""

from __future__ import annotations

from core.identity.decide import phone_role
from core.identity.extract import find_phones, mentions_name, says_relative, stated_name
from core.identity.model import Candidate, CrmLookup, Customer
from core.memory.db import new_id

MAX_CONFIRM = 2


def provisional_id() -> str:
    return f"N-{new_id()}"


def known(record: dict, *, source: str, verified: bool, phone: str | None = None) -> Customer:
    """Known customer from a single CRM record (or a candidate)."""
    return Customer(
        status="known", customer_id=record["customer_id"], provisional=False,
        name=record.get("name"), honorific=record.get("honorific"),
        phone=record.get("phone") or phone, verified=verified,
        candidates=[], confirm_attempts=0, source=source,
    )


def candidates(records: list[dict]) -> list[Candidate]:
    return [Candidate(customer_id=r["customer_id"], name=r["name"], honorific=r["honorific"]) for r in records]


def unknown(phone: str | None = None, source: str = "none") -> Customer:
    return Customer(
        status="unknown", customer_id=provisional_id(), provisional=True, name=None, honorific=None,
        phone=phone, verified=False, candidates=[], confirm_attempts=0, source=source,
    )


def from_crm(result: dict, *, source: str, verified: bool, phone: str | None = None) -> Customer | None:
    """Customer for a CRM hit (known or ambiguous); None when not found."""
    if not result.get("found"):
        return None
    if result.get("ambiguous"):
        return Customer(
            status="ambiguous", customer_id=provisional_id(), provisional=True, name=None, honorific=None,
            phone=phone, verified=False, candidates=candidates(result["candidates"]),
            confirm_attempts=0, source=source,
        )
    return known(result, source=source, verified=verified, phone=phone)


def identify_turn(
    customer: Customer, text: str, crm: CrmLookup, *, agent_has_spoken: bool = True
) -> tuple[Customer, dict]:
    """Apply evidence from one customer turn. Returns (customer, slot updates)."""
    status = customer.get("status")
    if status == "known":
        return _known_turn(customer, text)
    if status in ("ambiguous", "mismatch"):
        return _confirm_turn(customer, text, agent_has_spoken), {}
    return _unknown_turn(customer, text, crm)


def _known_turn(customer: Customer, text: str) -> tuple[Customer, dict]:
    slots = {}
    for phone in find_phones(text):
        if phone != customer.get("phone") and phone_role(text).answer == "other":
            slots["delivery_phone"] = phone
    name = stated_name(text)
    owner = customer.get("name") or ""
    if says_relative(text) or (name and not mentions_name(name, owner)):
        owner_ref = Candidate(customer_id=customer["customer_id"], name=owner, honorific=customer.get("honorific") or "")
        return {**customer, "status": "mismatch", "candidates": [owner_ref], "confirm_attempts": 0}, slots
    return customer, slots


def _confirm_turn(customer: Customer, text: str, agent_has_spoken: bool) -> Customer:
    hits = [c for c in customer.get("candidates", []) if mentions_name(text, c["name"])]
    if len(hits) == 1:
        resolved = known(hits[0], source="customer_said", verified=False, phone=customer.get("phone"))
        if customer.get("provisional"):
            resolved["merged_from"] = customer["customer_id"]
        return resolved
    named_other = customer["status"] == "mismatch" and (stated_name(text) or says_relative(text))
    attempts = customer.get("confirm_attempts", 0) + (1 if agent_has_spoken else 0)
    if named_other or attempts >= MAX_CONFIRM:
        return unknown(phone=customer.get("phone") if customer["status"] == "ambiguous" else None, source="customer_said")
    return {**customer, "confirm_attempts": attempts}


def _unknown_turn(customer: Customer, text: str, crm: CrmLookup) -> tuple[Customer, dict]:
    slots = {}
    for phone in find_phones(text):
        if phone_role(text).answer == "other":
            slots["delivery_phone"] = phone
            continue
        found = from_crm(crm(phone=phone), source="customer_said", verified=False, phone=phone)
        if found is None:
            return {**customer, "phone": phone}, slots
        if customer.get("provisional"):
            found["merged_from"] = customer["customer_id"]
        return found, slots
    return customer, slots
