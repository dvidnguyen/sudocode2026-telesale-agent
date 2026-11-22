"""Call-start identification: channel identity → initial `state.customer`. Deterministic, no LLM.

Every identity the gateway passes is looked up, then the hits are compared (docs/architecture/identity/README.md §4):
hits that agree → known; hits that point at different people → ambiguous over all of them (`identity_conflict`).
"""

from __future__ import annotations

from core.identity.evidence import ambiguous, from_crm, known, unknown
from core.identity.model import IDENTITY_KINDS, CrmLookup, Customer


def resolve(identity: dict, crm: CrmLookup) -> Customer:
    """`identity` = {"phone"?, "zalo_id"?, "fb_id"?, "verified"?} from the gateway."""
    phone = identity.get("phone")
    verified = identity.get("verified", True)
    given = [kind for kind in IDENTITY_KINDS if identity.get(kind)]
    hits = {kind: hit for kind in given if (hit := crm(**{kind: identity[kind]})).get("found")}
    if not hits:
        return unknown(phone=phone, source=given[0] if given else "none")

    single = {kind: hit for kind, hit in hits.items() if not hit.get("ambiguous")}
    shared = {kind: hit for kind, hit in hits.items() if hit.get("ambiguous")}
    single_ids = {hit["customer_id"] for hit in single.values()}
    # One person, and every shared phone includes them (e.g. shared phone + that person's Zalo).
    if len(single_ids) == 1 and all(single_ids <= _ids(hit) for hit in shared.values()):
        kind, hit = next(iter(single.items()))
        return known(hit, source=kind, verified=verified, phone=phone)
    if not single and len(shared) == 1:
        kind, hit = next(iter(shared.items()))
        return from_crm(hit, source=kind, verified=verified, phone=phone)
    return _conflict(hits, phone)


def _ids(hit: dict) -> set[str]:
    return {c["customer_id"] for c in hit["candidates"]} if hit.get("ambiguous") else {hit["customer_id"]}


def _conflict(hits: dict[str, dict], phone: str | None) -> Customer:
    """Identities point at different people: ask like a shared phone, over everyone found."""
    people: dict[str, dict] = {}
    for hit in hits.values():
        for record in hit["candidates"] if hit.get("ambiguous") else [hit]:
            people.setdefault(record["customer_id"], record)
    customer = ambiguous(list(people.values()), source=next(iter(hits)), phone=phone)
    seen = "; ".join(f"{kind}={','.join(sorted(_ids(hit)))}" for kind, hit in hits.items())
    entry = {"turn": 0, "question": "identity_conflict", "answer": seen, "p": 1.0, "effect": "ambiguous", "ms": 0}
    return {**customer, "evidence": [entry]}
