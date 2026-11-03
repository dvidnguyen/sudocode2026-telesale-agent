"""The only place that changes `state.customer`: decider answers → new customer (docs/architecture/identity.md §6.4).

Safety rules (§11):
- a known customer is never switched to another person; a denial → mismatch;
- a candidate is confirmed only at high confidence and only if still in the candidate list;
- an unclear answer changes nothing: candidates and the provisional id are kept;
- a failed decider call on a known customer sets `hint` (maybe not the owner) for that turn only;
- everyone ruled out stays in `ruled_out` (names included) so their names stay masked for the whole call;
- mid-confidence answers only set `hint` for the prompt.
"""

from __future__ import annotations

import time

from core.identity.decide import (
    FAILED, MAX_PHONES, UNCLEAR, Answer, Decider, active_people, labels_for, people_for, phone_key, questions_for,
)
from core.identity.extract import find_phones, mask
from core.identity.model import Candidate, CrmLookup, Customer
from core.memory.db import new_id

# Starting thresholds; tune with `python -m core.identity.bench`.
CONFIRM = 0.85  # speaker = one candidate / someone_else / OWNER
HINT = 0.5  # speaker mid-confidence → hint
RULE_OUT = 0.7  # denied_<label>
DENY = 0.7  # denies_owner → mismatch
DENY_HINT = 0.4  # denies_owner mid-confidence → hint
PHONE = 0.7  # phone_owner self / other_person
NOT_ASKED = 0.3  # agent_asked_who at or below → the agent has not asked yet


def provisional_id() -> str:
    return f"N-{new_id()}"


def _base(**fields) -> Customer:
    defaults = dict(candidates=[], ruled_out=[], ask_turn=1, asked=False, hint=None, evidence=[])
    return Customer(**{**defaults, **fields})


def known(record: dict, *, source: str, verified: bool, phone: str | None = None) -> Customer:
    """Known customer from a single CRM record (or a candidate)."""
    return _base(
        status="known", customer_id=record["customer_id"], provisional=False,
        name=record.get("name"), honorific=record.get("honorific"),
        phone=record.get("phone") or phone, verified=verified, source=source,
    )


def candidates(records: list[dict]) -> list[Candidate]:
    return [Candidate(customer_id=r["customer_id"], name=r["name"], honorific=r["honorific"]) for r in records]


def unknown(phone: str | None = None, source: str = "none", customer_id: str | None = None) -> Customer:
    return _base(
        status="unknown", customer_id=customer_id or provisional_id(), provisional=True, name=None,
        honorific=None, phone=phone, verified=False, source=source,
    )


def ambiguous(records: list[dict], *, source: str, phone: str | None = None) -> Customer:
    """Several possible customers: names only, provisional id until the speaker is confirmed."""
    return _base(
        status="ambiguous", customer_id=provisional_id(), provisional=True, name=None, honorific=None,
        phone=phone, verified=False, candidates=candidates(records), source=source,
    )


def from_crm(result: dict, *, source: str, verified: bool, phone: str | None = None) -> Customer | None:
    """Customer for a CRM hit (known or ambiguous); None when not found."""
    if not result.get("found"):
        return None
    if result.get("ambiguous"):
        return ambiguous(result["candidates"], source=source, phone=phone)
    return known(result, source=source, verified=verified, phone=phone)


async def identify_turn(
    customer: Customer, text: str, agent_asked: str, crm: CrmLookup, decider: Decider, *, turn: int
) -> tuple[Customer, dict]:
    """Apply one customer turn. Returns (customer, slot updates)."""
    check_asked = asking_due(customer, turn)
    customer = mark_asked(customer, turn)
    phones = find_phones(text)
    questions = questions_for(customer, len(phones), check_asked)
    if not questions:
        return customer, {}
    start = time.perf_counter()
    answers = await decider.ask(situation_for(customer, text, agent_asked, phones), questions)
    ms = round((time.perf_counter() - start) * 1000)
    return apply_answers(customer, answers, phones, crm, turn=turn, ms=ms)


def situation_for(customer: Customer, text: str, agent_asked: str, phones: list[str]) -> dict:
    """What the decider sees: status + last agent message + customer message, names and numbers masked.

    Names of everyone the call has considered are masked, ruled-out people included.
    """
    people = people_for(customer)
    names = {c["name"]: f"[{label}]" for label, c in people.items() if c.get("name")}
    situation = {
        "status": customer["status"],
        "agent_asked": mask(agent_asked, names, phones),
        "customer_said": mask(text, names, phones),
    }
    active = labels_for(customer)
    if ruled := [label for label in people if label not in active]:
        situation["ruled_out"] = ruled
    return situation


def asking_due(customer: Customer, turn: int) -> bool:
    """The agent was told to ask who is speaking on `ask_turn` and has had its reply since."""
    return customer.get("status") in ("ambiguous", "mismatch") and not customer.get("asked") \
        and turn > customer.get("ask_turn", 1)


def mark_asked(customer: Customer, turn: int) -> Customer:
    """Assume the agent asked once it had its turn; `agent_asked_who` can undo this in `apply_answers`."""
    return {**customer, "asked": True} if asking_due(customer, turn) else customer


def _exclude(ruled_out: list[Candidate], people) -> list[Candidate]:
    """`ruled_out` plus `people` not already in it (names only)."""
    ids = {c["customer_id"] for c in ruled_out}
    added = [Candidate(customer_id=c["customer_id"], name=c.get("name") or "", honorific=c.get("honorific") or "")
             for c in people if c["customer_id"] not in ids]
    return [*ruled_out, *added]


def apply_answers(
    customer: Customer, answers: dict[str, Answer], phones: list[str], crm: CrmLookup, *, turn: int, ms: int = 0
) -> tuple[Customer, dict]:
    """Thresholds + safety rules → (customer, slot updates). Pure apart from the CRM lookup."""
    t = _Turn(customer, answers, phones, crm, turn, ms)
    other = t.phone_with("other_person")
    slots = {"delivery_phone": other[1]} if other else {}
    status = customer["status"]
    if status == "known":
        new = t.known()
    elif status == "ambiguous":
        new = t.ambiguous()
    elif status == "mismatch":
        new = t.mismatch()
    else:
        new = t.unknown()
    return t.not_asked(new), slots


class _Turn:
    """One turn's answers applied to one customer state."""

    def __init__(self, customer: Customer, answers: dict[str, Answer], phones: list[str], crm: CrmLookup,
                 turn: int, ms: int):
        self.c, self.a, self.phones, self.crm, self.turn, self.ms = customer, answers, phones, crm, turn, ms

    def log(self, new: Customer, question: str, effect: str) -> Customer:
        """`new` with one evidence entry appended."""
        a = self.ans(question)
        entry = {"turn": self.turn, "question": question, "answer": a.answer, "p": round(a.p, 3),
                 "effect": effect, "ms": self.ms}
        return {**new, "evidence": [*new.get("evidence", []), entry]}

    def ans(self, question: str) -> Answer:
        return self.a.get(question, UNCLEAR)

    def phone_with(self, role: str) -> tuple[str, str] | None:
        """(question id, phone) of the first phone in the message whose owner is `role` at ≥ PHONE."""
        for n, phone in enumerate(self.phones[:MAX_PHONES], 1):
            a = self.ans(phone_key(n))
            if a.answer == role and a.p >= PHONE:
                return phone_key(n), phone
        return None

    def phone_hint(self) -> dict | None:
        unclear = any(self.ans(phone_key(n)).p < PHONE for n in range(1, min(len(self.phones), MAX_PHONES) + 1))
        return {"kind": "phone_unclear"} if unclear else None

    def not_asked(self, new: Customer) -> Customer:
        """Agent confidently did not ask who is speaking (status unchanged) → tell it to ask on this turn."""
        a = self.a.get("agent_asked_who")
        if a is None or a.answer != "yes" or a.p > NOT_ASKED or new["status"] != self.c["status"]:
            return new
        return self.log({**new, "asked": False, "ask_turn": self.turn}, "agent_asked_who", "not_asked")

    def provisional(self) -> str:
        return self.c["customer_id"] if self.c.get("provisional") else provisional_id()

    def resolve(self, pick: Candidate, base: Customer) -> Customer:
        """Ambiguous → known as `pick` (unverified: the customer said so); the other candidates are ruled out."""
        resolved = known(pick, source="customer_said", verified=False, phone=self.c.get("phone"))
        others = [c for c in base.get("candidates", []) if c["customer_id"] != pick["customer_id"]]
        return {**resolved, "merged_from": self.c["customer_id"], "ruled_out": _exclude(base.get("ruled_out", []), others),
                "evidence": base.get("evidence", [])}

    def from_own_phone(self, base: Customer) -> Customer | None:
        """Speaker gave their own phone (not the current one) and CRM knows it → known (unverified) / ambiguous."""
        mine = self.phone_with("self")
        if mine is None or mine[1] == self.c.get("phone"):
            return None
        question, phone = mine
        found = from_crm(self.crm(phone=phone), source="customer_said", verified=False, phone=phone)
        if found is None:
            return None
        if found["status"] == "ambiguous":
            found = {**found, "customer_id": self.provisional(), "ask_turn": self.turn}
        elif self.c.get("provisional"):
            found["merged_from"] = self.c["customer_id"]
        found_ids = {c["customer_id"] for c in active_people(found)}
        left = [c for c in active_people(base) if c["customer_id"] not in found_ids]
        found = {**found, "ruled_out": _exclude(base.get("ruled_out", []), left), "evidence": base.get("evidence", [])}
        return self.log(found, question, found["status"])

    def known(self) -> Customer:
        # A phone never switches a known customer; only a denial does (→ mismatch).
        deny = self.ans("denies_owner").p
        if deny >= DENY:
            owner = Candidate(customer_id=self.c["customer_id"], name=self.c.get("name") or "",
                              honorific=self.c.get("honorific") or "")
            new = {**self.c, "status": "mismatch", "candidates": [owner], "asked": False,
                   "ask_turn": self.turn, "hint": None}
            return self.log(new, "denies_owner", "mismatch")
        hint = {"kind": "maybe_not_owner", "p": round(deny, 2)} if deny >= DENY_HINT else None
        if self.ans("denies_owner") == FAILED:  # turn not judged: hold back personal data until the next one
            hint = {"kind": "maybe_not_owner", "p": None, "reason": "decider_failed"}
        return {**self.c, "hint": hint}

    def ambiguous(self) -> Customer:
        labels = labels_for(self.c)
        new: Customer = {**self.c, "hint": None}
        for label, c in labels.items():
            if self.ans(f"denied_{label}").p >= RULE_OUT:
                new = self.log({**new, "ruled_out": _exclude(new.get("ruled_out", []), [c])},
                               f"denied_{label}", "ruled_out")
        out = {c["customer_id"] for c in new.get("ruled_out", [])}
        remaining = {label: c for label, c in labels.items() if c["customer_id"] not in out}
        new["candidates"] = list(remaining.values())
        speaker = self.ans("speaker")
        someone_else = speaker.answer == "someone_else" and speaker.p >= CONFIRM
        if someone_else or not remaining:
            if someone_else:
                new = self.log(new, "speaker", "unknown")
            gone = unknown(phone=self.c.get("phone"), source="customer_said", customer_id=self.provisional())
            return {**gone, "ruled_out": _exclude(new.get("ruled_out", []), remaining.values()),
                    "evidence": new.get("evidence", [])}
        if speaker.answer in remaining and speaker.p >= CONFIRM:
            return self.resolve(remaining[speaker.answer], self.log(new, "speaker", "known"))
        # Elimination: everyone else was denied and the speaker answer does not point elsewhere.
        points_elsewhere = speaker.p >= HINT and speaker.answer not in remaining and speaker.answer != "unclear"
        if len(remaining) == 1 and len(remaining) < len(labels) and not points_elsewhere:
            return self.resolve(next(iter(remaining.values())), new)
        if (own := self.from_own_phone(new)) is not None:
            return own
        new["hint"] = self.speaker_hint(remaining) or self.phone_hint()
        return new

    def speaker_hint(self, remaining: dict) -> dict | None:
        speaker = self.ans("speaker")
        if not HINT <= speaker.p < CONFIRM:
            return None
        if speaker.answer in remaining:
            c = remaining[speaker.answer]
            return {"kind": "maybe_candidate", "name": f"{c['honorific']} {c['name']}".strip(), "p": round(speaker.p, 2)}
        if speaker.answer == "someone_else":
            return {"kind": "maybe_someone_else", "p": round(speaker.p, 2)}
        return None

    def mismatch(self) -> Customer:
        speaker = self.ans("speaker")
        if speaker.answer == "OWNER" and speaker.p >= CONFIRM:
            back = {**self.c, "status": "known", "candidates": [], "asked": False, "hint": None}
            return self.log(back, "speaker", "known")
        if speaker.answer == "someone_else" and speaker.p >= CONFIRM:
            ruled_out = _exclude(self.c.get("ruled_out", []), self.c.get("candidates", [])[:1])
            gone = {**unknown(source="customer_said"), "ruled_out": ruled_out, "evidence": self.c.get("evidence", [])}
            return self.log(gone, "speaker", "unknown")
        if (own := self.from_own_phone(self.c)) is not None:
            return own
        hint = self.speaker_hint({}) or self.phone_hint()
        return {**self.c, "hint": hint}

    def unknown(self) -> Customer:
        if (own := self.from_own_phone(self.c)) is not None:
            return own
        mine = self.phone_with("self")
        if mine and mine[1] != self.c.get("phone"):  # own phone, not in CRM: keep it on the provisional customer
            return self.log({**self.c, "phone": mine[1], "hint": None}, mine[0], "phone_recorded")
        return {**self.c, "hint": self.phone_hint()}
