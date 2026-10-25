"""Compare local tool outputs with independent, unmodified BTC instances."""

from copy import deepcopy

import pytest

from AgentHarness.tools.btc import LocalCommerceTools, load_btc


async def compare(local, reference, name, args):
    expected = deepcopy(reference.TOOLS[name](**deepcopy(args)))
    # The sole intentional output redaction for these BTC results.
    expected.pop("_internal_price_floor_vnd", None)
    actual = await local.call(name, deepcopy(args))
    assert actual == expected, (name, args, actual, expected)
    return actual


@pytest.mark.asyncio
async def test_read_tools_match_btc_across_catalog_dates_regions_and_customers():
    local, reference = LocalCommerceTools(), load_btc()
    assert set(local.tools) == set(reference.TOOLS)
    count = 0
    identities = [{}, {"phone": "0900000000"}]
    for customer in reference.CRM:
        identities.append({"phone": customer["phone"]})
        for key in ("fb_id", "zalo_id"):
            if customer.get(key):
                identities.append({key: customer[key]})
    cases = [("crm.get_customer", args) for args in identities]
    cases += [
        ("catalog.search", args)
        for args in (
            {},
            {"query": "AirPure"},
            {"max_price_vnd": 5000000},
            {"min_room_area_m2": 25},
            {"include_discontinued": True},
            {"category": "gia-dung"},
            {"sku": "UNKNOWN"},
        )
    ]
    skus = [p["sku"] for p in reference.PRODUCTS]
    skus += [v["variant_sku"] for p in reference.PRODUCTS for v in p["variants"]]
    for sku in skus + ["UNKNOWN"]:
        cases.append(("catalog.search", {"sku": sku}))
        for on in ("2026-10-15", "2026-10-17", "2026-10-20", "2026-11-01"):
            cases.append(("inventory.check", {"sku": sku, "on": on}))
            for address in ("Hà Nội", "Đà Nẵng", "Hồ Chí Minh"):
                cases.append(
                    ("pricing.get_quote", {"sku": sku, "on": on, "address": address})
                )
    for customer in reference.CRM:
        cases.append(
            (
                "pricing.get_quote",
                {
                    "sku": "SKU-AP-PRO",
                    "customer_phone": customer["phone"],
                    "on": "2026-10-15",
                    "qty": 2,
                },
            )
        )
        cases.append(("order.status", {"customer_phone": customer["phone"]}))
    cases.append(
        ("pricing.get_quote", {"sku": "SKU-AP-X", "basket_skus": ["SKU-SS-AX40"]})
    )
    for name, args in cases:
        await compare(local, reference, name, args)
        count += 1
    print(f"Read parity: {count} comparisons passed")


@pytest.mark.asyncio
async def test_mutations_and_followup_state_match_btc():
    local, reference = LocalCommerceTools(), load_btc()
    phone = "0900000000"
    base = {
        "customer_phone": phone,
        "sku": "SKU-AP-X",
        "on": "2026-10-15",
        "address": "Hà Nội",
    }
    count = 0

    async def check(name, args):
        nonlocal count
        result = await compare(local, reference, name, args)
        count += 1
        return result

    # Price mismatch, stock failure and COD limit keep BTC business errors.
    await check("order.create", {**base, "price_vnd": 1})
    await check("order.create", {**base, "sku": "SKU-XM-4P"})
    await check("order.create", {**base, "sku": "SKU-AP-PRO", "qty": 2})
    created = await check("order.create", base)
    oid = created["order_id"]
    await check("order.status", {"order_id": oid})
    await check("order.status", {"customer_phone": phone})
    await check("pricing.get_quote", {"sku": "SKU-AP-X", "customer_phone": phone})
    # The second exchange must preserve BTC's accumulated exchange fee.
    for _ in range(2):
        await check(
            "order.update",
            {
                "order_id": oid,
                "action": "exchange_product",
                "new_variant_sku": "SKU-AP-PRO",
            },
        )
    for action in ("return", "update_address", "unsupported_action"):
        await check("order.update", {"order_id": oid, "action": action})
    await check("order.update", {"order_id": "UNKNOWN", "action": "return"})
    for when in ("2026-10-26T09:00", "2026-10-25T07:00", "2026-10-27T22:00"):
        await check("schedule.callback", {"customer_phone": phone, "callback_at": when})
    brief = {
        "customer_phone": phone,
        "customer_name": None,
        "escalation_reason": "khach_yeu_cau_gap_nguoi",
        "conversation_summary": "Khách yêu cầu gặp nhân viên để được tư vấn thêm.",
        "product_advised": None,
        "price_quoted_vnd": None,
        "open_questions": [],
        "next_action": "Nhân viên tiếp nhận",
        "generated_at": "2026-10-15T09:00:00+07:00",
    }
    await check("handoff.transfer", {"brief": brief})
    print(f"Mutation parity: {count} comparisons passed")


@pytest.mark.asyncio
async def test_wrapper_has_explicit_stricter_validation_than_raw_btc():
    local, reference = LocalCommerceTools(), load_btc()
    assert (await local.call("handoff.transfer", {"brief": {}})) == {
        "error": "bad_args"
    }
    assert reference.handoff_transfer({})["error"] == "brief_invalid"
    assert (await local.call("pricing.get_quote", {"sku": "SKU-AP-X", "qty": 0}))[
        "error"
    ] == "bad_args"
    assert "final_price_vnd" in reference.pricing_get_quote("SKU-AP-X", qty=0)
