"""Call-start identification: channel identity → initial `state.customer`. Deterministic, no LLM."""

from __future__ import annotations

from core.identity.evidence import from_crm, known, unknown
from core.identity.model import IDENTITY_KINDS, CrmLookup, Customer


def resolve(identity: dict, crm: CrmLookup) -> Customer:
    """`identity` = {"phone"?, "zalo_id"?, "fb_id"?, "verified"?} from the gateway."""
    phone = identity.get("phone")
    verified = identity.get("verified", True)
    ambiguous = None
    for kind in IDENTITY_KINDS:
        value = identity.get(kind)
        if not value:
            continue
        source = "caller_id" if kind == "phone" else "channel_id"
        found = from_crm(crm(**{kind: value}), source=source, verified=verified, phone=phone)
        if found is None:
            continue
        if found["status"] == "known":
            return found
        ambiguous = ambiguous or found
    if ambiguous is None:
        return unknown(phone=phone, source="caller_id" if phone else "none")
    # Shared phone: another channel id may still point at exactly one candidate.
    ids = {c["customer_id"] for c in ambiguous["candidates"]}
    for kind in ("zalo_id", "fb_id"):
        value = identity.get(kind)
        hit = crm(**{kind: value}) if value else {}
        if hit.get("found") and not hit.get("ambiguous") and hit["customer_id"] in ids:
            return known(hit, source="channel_id", verified=verified, phone=phone)
    return ambiguous
