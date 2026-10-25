from __future__ import annotations

import hashlib
import re
from time import perf_counter

from AgentHarness.graph.context import TurnContext
from AgentHarness.graph.state import HarnessState


async def identify_customer(state: HarnessState, ctx: TurnContext):
    ctx.identified_at = perf_counter()
    req = ctx.request
    key = {"chat_fanpage": "fb_id", "zalo_oa": "zalo_id"}.get(req.channel, "phone")
    customer = await ctx.deps.tools.call(
        "crm.get_customer", {key: req.channel_identity}
    )
    ctx.phone = customer.get("phone", req.channel_identity if key == "phone" else "")
    if customer.get("error"):
        raise RuntimeError("identity_lookup_failed")
    if customer.get("ambiguous"):
        confirmed = ctx.session.confirmed_customer
        if confirmed:
            customer = confirmed
        else:
            # Accept an explicit self-identification only, never arbitrary mention of a name.
            candidates = customer.get("candidates", [])
            matches = [
                c
                for c in candidates
                if re.search(
                    r"(?:tôi|mình|chị|anh|cô|em)\s+(?:tên\s+)?là\s+"
                    + re.escape(c["name"])
                    + r"\b",
                    state["text"],
                    re.I,
                )
            ]
            if len(matches) == 1:
                customer = {**matches[0], "phone": ctx.phone, "ambiguous": False}
                ctx.session.confirmed_customer = customer
        if customer.get("ambiguous"):
            # Candidate names are sufficient for the clarification question;
            # private histories enter graph state only after selecting a customer.
            customer = {
                **customer,
                "candidates": [
                    {
                        key: candidate[key]
                        for key in ("customer_id", "name", "honorific")
                    }
                    for candidate in customer.get("candidates", [])
                ],
            }
    ctx.customer_id = (
        customer.get("customer_id")
        or "contact-" + hashlib.sha256(req.channel_identity.encode()).hexdigest()[:20]
    )
    ctx.session.customer_id = ctx.customer_id
    return {"customer": ctx.safe(customer)}
