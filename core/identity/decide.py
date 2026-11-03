"""Semantic judgments for the identify step, behind one interface (`Decider`).

A decider answers typed questions about one masked turn: `choice` (one label from a fixed list) or
`noul` (probability that a statement is true). It never changes state; `evidence.py` does.

- `questions_for`: question set per customer status (docs/architecture/identity.md §6.3).
- `LLMDecider`: chat model with JSON output (baseline). `FakeDecider`: fixed answers for tests.
- A Jev decider plugs in here later with the same `ask` signature.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal, Protocol

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from core.identity.model import Customer

log = logging.getLogger(__name__)
LABELS = "ABCDEFGH"


@dataclass(frozen=True)
class Question:
    kind: Literal["choice", "noul"]
    instructions: str
    options: dict[str, str] = field(default_factory=dict)  # choice only: label → meaning


@dataclass(frozen=True)
class Answer:
    answer: str  # choice: chosen label; noul: "yes" | "no"
    p: float  # choice: probability of `answer`; noul: probability of "yes"


UNCLEAR = Answer("unclear", 0.0)  # no signal: never triggers an action
FAILED = Answer("failed", 0.0)  # decider call failed (timeout / error / bad JSON): no signal, turn not judged


class Decider(Protocol):
    async def ask(self, situation: dict, questions: dict[str, Question]) -> dict[str, Answer]: ...


def active_people(customer: Customer) -> list[dict]:
    """People the speaker may still be: candidates (ambiguous) or the profile owner (known / mismatch)."""
    status = customer.get("status")
    if status == "ambiguous":
        return customer.get("candidates", [])
    if status == "known":
        return [{"customer_id": customer.get("customer_id"), "name": customer.get("name") or "",
                 "honorific": customer.get("honorific") or ""}]
    if status == "mismatch":
        return customer.get("candidates", [])[:1]
    return []


def people_for(customer: Customer) -> dict[str, dict]:
    """Placeholder label → person, for everyone this call has considered (active + ruled out).

    "OWNER" for the known / mismatch profile owner; "A", "B"... for the others, assigned by customer_id
    so a candidate keeps its letter when others are ruled out.
    """
    active = active_people(customer)
    owner = active[0] if customer.get("status") in ("known", "mismatch") and active else None
    others = {c["customer_id"]: c for c in [*active, *customer.get("ruled_out", [])]}
    if owner:
        others.pop(owner["customer_id"], None)
    people = {"OWNER": owner} if owner else {}
    people.update(zip(LABELS, sorted(others.values(), key=lambda c: c["customer_id"])))
    return people


def labels_for(customer: Customer) -> dict[str, dict]:
    """Placeholder label → person, for the active people only (questions are asked about them)."""
    active = {c["customer_id"] for c in active_people(customer)}
    return {label: c for label, c in people_for(customer).items() if c["customer_id"] in active}


MAX_PHONES = 3  # phones per message that get a `phone_owner` question


def phone_key(n: int) -> str:
    """Question id for the n-th phone in a message: "phone_owner", "phone_owner_2"..."""
    return "phone_owner" if n == 1 else f"phone_owner_{n}"


def phone_owner(n: int) -> Question:
    return Question("choice", f"Whose phone number is [PHONE_{n}] in the customer's message?", {
        "self": "the speaker's own number (to reach or identify the speaker)",
        "other_person": "someone else's number: delivery recipient, relative, friend",
        "unclear": "cannot tell",
    })


AGENT_ASKED_WHO = Question(
    "noul", "Does the agent's last message ask who the speaker is (their name, or which of the people they are)?"
)


def questions_for(customer: Customer, phones: int, check_asked: bool = False) -> dict[str, Question]:
    """Questions to ask about this turn (`phones` = phone numbers in the message); empty = no decider call.

    `check_asked`: also ask whether the agent asked who is speaking (turn right after it was told to).
    """
    status = customer.get("status")
    labels = labels_for(customer)
    questions: dict[str, Question] = {}
    if status == "ambiguous":
        options = {label: f"the speaker is [{label}]" for label in labels}
        options["someone_else"] = "the speaker says they are none of the candidates (another person)"
        options["unclear"] = "the message does not show who is speaking"
        questions["speaker"] = Question(
            "choice", "Several people share this phone. Who is speaking in the customer's message?", options
        )
        for label in labels:
            questions[f"denied_{label}"] = Question("noul", f"Does the speaker say they are NOT [{label}]?")
    elif status == "known":
        questions["denies_owner"] = Question(
            "noul",
            "The profile owner is [OWNER]. Does the speaker deny being [OWNER], or present themselves as "
            "another person (relative, someone else using this phone)? Talking about themselves "
            "(job, budget, family) or refusing something else is NOT a denial.",
        )
    elif status == "mismatch":
        questions["speaker"] = Question("choice", "The speaker may not be the profile owner [OWNER]. Who is speaking?", {
            "OWNER": "the speaker is [OWNER] after all",
            "someone_else": "the speaker is another person",
            "unclear": "the message does not show who is speaking",
        })
    if check_asked and status in ("ambiguous", "mismatch"):
        questions["agent_asked_who"] = AGENT_ASKED_WHO
    for n in range(1, min(phones, MAX_PHONES) + 1):
        questions[phone_key(n)] = phone_owner(n)
    return questions


@dataclass
class FakeDecider:
    """Returns fixed answers (missing questions → UNCLEAR); records every call for assertions."""

    answers: dict[str, Answer] = field(default_factory=dict)
    calls: list[tuple[dict, dict]] = field(default_factory=list)

    async def ask(self, situation: dict, questions: dict[str, Question]) -> dict[str, Answer]:
        self.calls.append((situation, questions))
        return {q: self.answers.get(q, UNCLEAR) for q in questions}


LLM_SYSTEM = """You judge one turn of a Vietnamese sales call to track WHO is speaking.
Names and phone numbers are masked: [A], [B], [OWNER]... are people; [PHONE_1] is a phone number.
`ruled_out` lists people the speaker has already been found not to be.
A placeholder may be a false substitution inside an ordinary word; judge by meaning.
Use the agent's last message as context: "ừ/ok/đúng rồi" confirms a yes/no question but does not pick
an option in an A-or-B question.
Return only JSON: {"<question_id>": {"answer": "<label or yes/no>", "confidence": <0..1>}, ...}"""


class LLMDecider:
    """Baseline decider: one chat-model call per turn, JSON answers with self-reported confidence.

    `model` or `factory` (built lazily on first call, so a graph can be built without API keys).
    Error or bad JSON → retried `retries` times; timeout is not retried. Still failing → every question FAILED.
    """

    def __init__(
        self,
        model: BaseChatModel | None = None,
        factory: Callable[[], BaseChatModel] | None = None,
        timeout_s: float = 8.0,
        retries: int = 1,
    ):
        self._model, self._factory, self.timeout_s, self.retries = model, factory, timeout_s, retries
        self.failures = 0  # calls that ended in timeout / error / invalid JSON

    def _llm(self):
        if self._model is None:
            self._model = self._factory()
        return self._model.bind(temperature=0, max_tokens=300, response_format={"type": "json_object"})

    async def ask(self, situation: dict, questions: dict[str, Question]) -> dict[str, Answer]:
        prompt = json.dumps({"situation": situation, "questions": {
            q: {"type": spec.kind, "instructions": spec.instructions,
                **({"options": spec.options} if spec.options else {"answer": "yes | no"})}
            for q, spec in questions.items()
        }}, ensure_ascii=False)
        for attempt in range(1 + self.retries):
            try:
                reply = await asyncio.wait_for(
                    self._llm().ainvoke([SystemMessage(LLM_SYSTEM), HumanMessage(prompt)]), self.timeout_s
                )
                raw = json.loads(re.sub(r"^```(?:json)?|```$", "", reply.text.strip()).strip())
                if isinstance(raw, dict):
                    return {q: _parse(raw.get(q), spec) for q, spec in questions.items()}
                log.warning("identity decider failed (attempt %d): JSON is not an object", attempt + 1)
            except Exception as exc:  # timeout, network, invalid JSON
                log.warning("identity decider failed (attempt %d): %s", attempt + 1, type(exc).__name__)
                if isinstance(exc, TimeoutError):
                    break
        self.failures += 1
        return {q: FAILED for q in questions}


def _parse(item, spec: Question) -> Answer:
    if not isinstance(item, dict):
        return UNCLEAR
    answer = str(item.get("answer", "")).strip()
    try:
        confidence = min(max(float(item.get("confidence", 0)), 0.0), 1.0)
    except (TypeError, ValueError):
        return UNCLEAR
    if spec.kind == "noul":
        if answer.lower() not in ("yes", "no"):
            return UNCLEAR
        return Answer("yes", confidence if answer.lower() == "yes" else 1 - confidence)
    return Answer(answer, confidence) if answer in spec.options else UNCLEAR
