"""Call Brief at call start (BTC `schemas/call_brief.schema.json`): what the agent must know about a returning customer.

Read from long-term memory (written by `consolidate` at the end of earlier calls) and CRM seed sessions,
then a freshness check with the BTC tools on the call date `on` (promo still active, price, stock, order status).
Built only for a known CRM customer. After a data deletion request (QT-06) CRM seed history is not loaded.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import date, datetime

from core.memory import LongTermMemory
from core.memory.config import FACT_TTL_DAYS

Tools = dict[str, Callable[..., dict]]  # BTC `mock_tools.TOOLS`, e.g. tools["pricing.get_quote"]
MAX_PRODUCTS = 3  # latest quoted SKUs checked for freshness
OLD_SESSION_DAYS = FACT_TTL_DAYS["address"]  # older last call: details in its summary (address...) may be outdated
# Computed at the end of the previous call; the freshness check runs at call start.
PRECOMPUTED = ["last_session.summary", "profile_facts", "open_blockers", "open_questions"]


def vnd(n: int | None) -> str:
    return f"{n:,}".replace(",", ".") + "đ" if isinstance(n, int) else "?"


def _who(customer: dict) -> str:
    return f"{customer.get('honorific') or ''} {customer.get('name') or ''}".strip() or "mình"


def _name(tools: Tools, sku: str) -> str:
    """Product name, with size / colour for a variant SKU."""
    items = tools["catalog.search"](sku=sku).get("items") or []
    if not items:
        return sku
    variant = next((v for v in items[0]["variants"] if v["variant_sku"] == sku), None)
    extra = f" size {variant['size']} màu {variant['color']}" if variant and variant.get("size") else ""
    return items[0]["name"] + extra


def _crm_record(tools: Tools, customer: dict) -> dict:
    """This customer's CRM record (sessions, orders); a shared phone returns every candidate, keep ours."""
    if not customer.get("phone"):
        return {}
    found = tools["crm.get_customer"](phone=customer["phone"])
    records = found.get("candidates", []) if found.get("ambiguous") else [found]
    return next((r for r in records if r.get("customer_id") == customer["customer_id"]), {})


def _sessions(episodes: list[dict], crm: dict, customer_id: str) -> list[dict]:
    """Earlier calls, latest first: our episodes, then CRM seed sessions."""
    ours = [{"session_id": e["session_id"], "date": e["call_date"], "channel": e["channel"],
             "summary": e.get("summary") or "", "outcome": e.get("outcome") or "khac"} for e in episodes]
    seed = crm.get("sessions", []) if crm.get("customer_id") == customer_id else []
    return sorted(ours + seed, key=lambda s: s["date"], reverse=True)


def _history_warnings(last: dict | None, orders: list[dict], tools: Tools, on: str) -> list[str]:
    """Warnings from old history: a last call older than `OLD_SESSION_DAYS`, a bought product no longer sold."""
    warnings = []
    if last:
        age = (date.fromisoformat(on) - date.fromisoformat(last["date"])).days
        if age > OLD_SESSION_DAYS:
            warnings.append(f"Cuộc gần nhất cách đây {age} ngày ({last['date']}): địa chỉ, diện tích, nhu cầu trong "
                            "tóm tắt có thể đã cũ, hỏi xác nhận lại trước khi dùng.")
    for o in orders:
        stock = tools["inventory.check"](sku=o["variant_sku"], on=on) if o.get("variant_sku") else {}
        if stock.get("discontinued"):
            successor = f", mẫu thay thế {stock['successor_sku']}" if stock.get("successor_sku") else ""
            warnings.append(f"Khách đã mua {o['variant_sku']} (đơn {o['order_id']}), mẫu này đã ngừng bán{successor}. "
                            "Báo giá mẫu mới bằng pricing__get_quote kèm SĐT khách để xét KM theo sản phẩm khách đang có.")
    return warnings


def _focus(quotes: list[dict], advised: list[dict]) -> list[tuple[dict, str]]:
    """(latest quote, reason) to put in the brief, most relevant first.

    The products the customer was still considering in the latest call with quotes (LLM `product_advised`,
    by rank); if none were recorded, every quoted SKU, latest first.
    """
    latest: dict[str, dict] = {}
    for e in quotes:  # oldest first: later quotes overwrite
        latest[e["payload"]["sku"]] = e["payload"]
    last = quotes[-1]["session_id"] if quotes else None
    picked = sorted((e for e in advised if e["source"] == "llm" and e["session_id"] == last),
                    key=lambda e: e["payload"].get("rank", 0))
    if picked:
        return [(latest[e["payload"]["sku"]], e["payload"].get("reason", "")) for e in picked
                if e["payload"]["sku"] in latest][:MAX_PRODUCTS]
    ordered = sorted(latest.values(), key=lambda q: q.get("quoted_on") or "", reverse=True)
    return [(q, "") for q in ordered[:MAX_PRODUCTS]]


def _products(focus: list[tuple[dict, str]], tools: Tools, on: str, phone: str | None) -> tuple[list[dict], list[str]]:
    """Each focus product + today's price, promo and stock; and the stale warnings."""
    products, warnings = [], []
    for q, reason in focus:
        sku = q["sku"]
        name = _name(tools, sku)
        today = tools["pricing.get_quote"](sku=sku, on=on, customer_phone=phone)
        stock = tools["inventory.check"](sku=sku, on=on)
        codes = q.get("promo_codes") or []
        today_codes = {p["promo_code"] for p in today.get("applied_promos") or []}
        promo = codes[0] if codes else None
        active = all(c in today_codes for c in codes) if codes else None
        products.append({
            "sku": sku, "name": name, "reason": reason, "price_quoted_vnd": q.get("price_quoted_vnd"), "promo_code": promo,
            "promo_still_active": active, "quoted_on": q.get("quoted_on"),
            "price_today_vnd": today.get("final_price_vnd"), "promos_today": sorted(today_codes),
            "in_stock_today": stock.get("in_stock"),
        })
        if active is False:
            gone = [c for c in codes if c not in today_codes]
            warnings.append(f"KM {', '.join(gone)} báo ngày {q.get('quoted_on')} cho {name} không còn áp dụng hôm nay; "
                            "không giữ giá cũ, báo khách giá hiện tại.")
        if today.get("final_price_vnd") not in (None, q.get("price_quoted_vnd")):
            warnings.append(f"Giá {name} hôm nay là {vnd(today.get('final_price_vnd'))}, "
                            f"khác giá đã báo {vnd(q.get('price_quoted_vnd'))} ngày {q.get('quoted_on')}.")
        if stock.get("in_stock") is False:
            when = f", dự kiến về {stock['restock_expected']}" if stock.get("restock_expected") else ""
            warnings.append(f"{name} hôm nay hết hàng{when}.")
    return products, warnings


def _orders(events: list[dict], crm: dict, tools: Tools) -> list[dict]:
    """Orders from earlier calls and the CRM, with today's status."""
    orders: dict[str, dict] = {}
    for o in crm.get("orders") or []:
        orders[o["order_id"]] = {"order_id": o["order_id"], "variant_sku": o.get("sku"), "status": o.get("status")}
    for e in events:
        p = e["payload"]
        if e["type"] == "order_created":
            orders[p["order_id"]] = {"order_id": p["order_id"], "variant_sku": p.get("sku"), "status": "created",
                                     "price_vnd": p.get("price_vnd"), "payment": p.get("payment"),
                                     "created_on": p.get("created_on")}
    for order in orders.values():
        found = tools["order.status"](order_id=order["order_id"]).get("orders") or []
        if found:
            order["status"] = found[0].get("status", order["status"])
    return list(orders.values())


async def build_brief(memory: LongTermMemory, customer: dict, on: str, tools: Tools, *, started: float) -> dict:
    """Call Brief for a known customer. `started` = `time.perf_counter()` when the phone was identified."""
    customer_id, phone = customer["customer_id"], customer.get("phone")
    forgotten = await memory.forgotten_on(customer_id)
    crm = {} if forgotten else _crm_record(tools, customer)  # QT-06: treated as a new customer
    sessions = _sessions(await memory.episodes.recent(customer_id, limit=50), crm, customer_id)
    facts = await memory.profile.current(customer_id, on)
    events = await memory.episodes.events(
        customer_id, ("price_quoted", "product_advised", "order_created", "callback_scheduled"))
    focus = _focus([e for e in events if e["type"] == "price_quoted"], [e for e in events if e["type"] == "product_advised"])
    products, warnings = _products(focus, tools, on, phone)
    orders = _orders(events, crm, tools)
    open_items = await memory.episodes.open_items(customer_id)
    blockers = [e["payload"].get("text") for e in open_items if e["type"] == "blocker_raised"]
    questions = [e["payload"].get("text") for e in open_items if e["type"] == "question_open"]
    callbacks = [e["payload"] for e in events if e["type"] == "callback_scheduled"]

    warnings += _history_warnings(sessions[0] if sessions else None, orders, tools, on)
    for f in facts:
        if f["stale"]:
            warnings.append(f"Thông tin {f['key']} ghi ngày {f['observed_at']} đã quá hạn, cần hỏi lại khách.")
    must_not_ask = [f["key"] for f in facts if not f["stale"]]
    if products:
        must_not_ask += ["product_advised", "price_quoted_vnd"]
    if orders:
        must_not_ask += ["order_id", "payment"]

    who = _who(customer)
    last = sessions[0] if sessions else None
    opening = f"Dạ em chào {who} ạ."
    if last:
        about = f" về {products[0]['name']}" if products else ""
        opening += f" Hôm {datetime.fromisoformat(last['date']):%d/%m} {who} có trao đổi với bên em{about}, " \
                   f"em hỗ trợ tiếp cho {who} nhé ạ."
    if warnings:
        next_action = "Báo khách thay đổi trước khi tư vấn tiếp: " + warnings[0]
    elif blockers:
        next_action = f"Hỏi lại khách về việc còn vướng: {blockers[0]}."
    elif orders:
        next_action = f"Hỏi khách cần hỗ trợ gì với đơn {orders[-1]['order_id']}."
    else:
        next_action = "Tư vấn tiếp theo nhu cầu khách."

    return {
        "customer_id": customer_id,
        "forgotten": bool(forgotten),  # data deletion requested: tools give no CRM history either
        "customer_phone": phone or "",
        "customer_name": customer.get("name"),
        "honorific": customer.get("honorific"),
        "is_returning": bool(sessions),
        "n_previous_sessions": len(sessions),
        "last_session": last,
        "profile_facts": {f["key"]: {"value": f["value"], "observed_at": f["observed_at"], "stale": f["stale"]}
                          for f in facts},
        "products_advised": products,
        "orders": orders,
        "callbacks": callbacks,
        "open_blockers": blockers,
        "open_questions": questions,
        "must_not_ask": must_not_ask,
        "stale_warnings": warnings,
        "suggested_opening": opening,
        "suggested_next_action": next_action,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "latency_ms": round((time.perf_counter() - started) * 1000),
        "precomputed_parts": PRECOMPUTED,
    }
