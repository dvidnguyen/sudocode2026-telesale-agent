"""Identity types: channel identity in, customer state out (stored as `state.customer`)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal, TypedDict

Status = Literal["known", "ambiguous", "unknown", "mismatch"] 
IDENTITY_KINDS = ("zalo_id", "fb_id", "phone")  # lookup order: channel ids first
CrmLookup = Callable[..., dict]  # BTC `crm.get_customer(phone=, zalo_id=, fb_id=)`


class Candidate(TypedDict):
    customer_id: str
    name: str
    honorific: str


class Customer(TypedDict, total=False):
    status: Status
    customer_id: str  # CRM id, or "N-<uuid7>" for a provisional customer; kept for the whole call
    provisional: bool
    name: str | None
    honorific: str | None
    phone: str | None  # caller phone when known; used for tool args, never read back to the customer
    verified: bool  # False when the link comes from what the customer typed
    candidates: list[Candidate]  # ambiguous: remaining candidates; mismatch: the profile owner. Names only
    ruled_out: list[Candidate]  # people the speaker is not (denied, or another candidate was confirmed); names stay masked
    ask_turn: int  # customer turn on which the agent is told to ask who is speaking
    asked: bool  # the agent has asked who is speaking in this call (ambiguous / mismatch)
    hint: dict | None  # mid-confidence signal for the prompt, e.g. {"kind": "maybe_not_owner", "p": 0.6}
    evidence: list[dict]  # state changes: {"turn", "question", "answer", "p", "effect", "ms"}
    source: str  # identity kind that found the customer: phone | zalo_id | fb_id | customer_said | none
    merged_from: str  # provisional id this customer was resolved from (re-key later)
