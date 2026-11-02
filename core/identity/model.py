"""Identity types: channel identity in, customer state out (stored as `state.customer`)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal, TypedDict

Status = Literal["known", "ambiguous", "unknown", "mismatch"]
IDENTITY_KINDS = ("zalo_id", "fb_id", "phone")  
CrmLookup = Callable[..., dict]  # BTC `crm.get_customer(phone=, zalo_id=, fb_id=)`


class Candidate(TypedDict):
    customer_id: str
    name: str
    honorific: str


class Customer(TypedDict, total=False):
    status: Status
    customer_id: str  # CRM id, or "N-<uuid7>" for a provisional customer
    provisional: bool
    name: str | None
    honorific: str | None
    phone: str | None  # caller phone when known; used for tool args, never read back to the customer
    verified: bool  # False when the link comes from what the customer typed
    candidates: list[Candidate]  # ambiguous / mismatch only; names only, no history
    confirm_attempts: int
    source: str  # caller_id | channel_id | customer_said | none
    merged_from: str  # provisional id this customer was resolved from (re-key later)
