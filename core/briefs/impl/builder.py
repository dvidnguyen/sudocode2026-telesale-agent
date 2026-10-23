from datetime import date, datetime, timezone


def build_brief(customer: dict, memory: dict, session_id: str, phone_token: str, on: str) -> dict:
    facts = {k: v["value"] for k, v in memory.get("facts", {}).items()}
    stale = []
    address = memory.get("facts", {}).get("address")
    if address:
        try:
            if (date.fromisoformat(on) - date.fromisoformat(address.get("on", ""))).days > 180:
                facts.pop("address", None)
                stale.append("Địa chỉ quá 180 ngày; cần xác nhận lại.")
        except ValueError:
            facts.pop("address", None)
            stale.append("Địa chỉ thiếu ngày nguồn; cần xác nhận lại.")
    previous = [s for s in memory.get("sessions", []) if s["session_id"] != session_id]
    previous += customer.get("sessions", [])
    last = previous[-1] if previous else None
    brief = {
        "customer_phone": phone_token,
        "customer_name": customer.get("name"), "honorific": customer.get("honorific"),
        "is_returning": bool(previous), "n_previous_sessions": len(previous),
        "last_session": None if not last else {"session_id": last.get("session_id", "crm-history"), "date": last.get("date", last.get("call_date", on)), "channel": last.get("channel", "hotline"), "summary": last.get("summary", "Lịch sử từ bộ nhớ mock"), "outcome": "khac"},
        "profile_facts": facts, "products_advised": [], "orders": customer.get("orders", []),
        "open_blockers": [facts["blocker"]] if facts.get("blocker") else [],
        "must_not_ask": list(facts), "stale_warnings": stale,
        "suggested_opening": "Em chào anh/chị, em có thể hỗ trợ gì ạ?", "generated_at": datetime.now(timezone.utc).isoformat(), "latency_ms": 0,
        "ambiguous": customer.get("ambiguous", False),
    }
    if facts.get("product_advised"):
        brief["products_advised"].append({"sku": facts["product_advised"], "price_quoted_vnd": facts.get("price_quoted_vnd", 0), "promo_code": facts.get("promo_code"), "promo_still_active": None, "quoted_on": memory.get("facts", {}).get("price_quoted_vnd", {}).get("on", on)})
    if previous:
        brief["suggested_opening"] = f"Em chào {customer.get('honorific') or 'anh/chị'} {customer.get('name') or ''}, mình muốn tiếp tục nội dung lần trước đúng không ạ?"
    return brief
