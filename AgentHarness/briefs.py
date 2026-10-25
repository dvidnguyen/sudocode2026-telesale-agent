"""Build the BTC Call Brief from CRM and memory. No tool calls or writes."""

from datetime import date, datetime, timezone

ADDRESS_MAX_AGE_DAYS = 180


def _session_date(session: dict) -> date:
    value = session.get("date") or session.get("call_date")
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return date.min


def _previous_sessions(customer: dict, memory: dict, current_id: str) -> list[dict]:
    """Merge by ID, prefer memory's updated record, then sort chronologically."""
    unique = {}
    for session in [*customer.get("sessions", []), *memory.get("sessions", [])]:
        session_id = session.get("session_id")
        if session_id == current_id:
            continue
        key = session_id or (
            _session_date(session),
            session.get("channel"),
            session.get("summary"),
        )
        unique[key] = session
    return sorted(unique.values(), key=_session_date)


def _profile_facts(memory: dict, today: date) -> tuple[dict, list[str]]:
    facts = {key: record["value"] for key, record in memory.get("facts", {}).items()}
    address = memory.get("facts", {}).get("address")
    if not address:
        return facts, []
    try:
        age = (today - date.fromisoformat(address.get("on", ""))).days
    except (TypeError, ValueError):
        warning = "Địa chỉ thiếu ngày nguồn; cần xác nhận lại."
    else:
        if age <= ADDRESS_MAX_AGE_DAYS:
            return facts, []
        warning = "Địa chỉ quá 180 ngày; cần xác nhận lại."
    facts.pop("address", None)
    return facts, [warning]


def _last_session(previous: list[dict], on: str) -> dict | None:
    if not previous:
        return None
    last = previous[-1]
    last_date = _session_date(last)
    return {
        "session_id": last.get("session_id", "crm-history"),
        "date": on if last_date == date.min else last_date.isoformat(),
        "channel": last.get("channel", "hotline"),
        "summary": last.get("summary", "Lịch sử từ bộ nhớ mock"),
        "outcome": "khac",
    }


def _products_advised(facts: dict, memory: dict, on: str) -> list[dict]:
    if not facts.get("product_advised"):
        return []
    price_record = memory.get("facts", {}).get("price_quoted_vnd", {})
    return [
        {
            "sku": facts["product_advised"],
            "price_quoted_vnd": facts.get("price_quoted_vnd", 0),
            "promo_code": facts.get("promo_code"),
            "promo_still_active": None,
            "quoted_on": price_record.get("on", on),
        }
    ]


def build_brief(
    customer: dict, memory: dict, session_id: str, phone_token: str, on: str
) -> dict:
    facts, warnings = _profile_facts(memory, date.fromisoformat(on))
    previous = _previous_sessions(customer, memory, session_id)
    opening = "Em chào anh/chị, em có thể hỗ trợ gì ạ?"
    if previous:
        name = " ".join(
            filter(None, [customer.get("honorific") or "anh/chị", customer.get("name")])
        )
        opening = f"Em chào {name}, mình muốn tiếp tục nội dung lần trước đúng không ạ?"
    return {
        "customer_phone": phone_token,
        "customer_name": customer.get("name"),
        "honorific": customer.get("honorific"),
        "is_returning": bool(previous),
        "n_previous_sessions": len(previous),
        "last_session": _last_session(previous, on),
        "profile_facts": facts,
        "products_advised": _products_advised(facts, memory, on),
        "orders": customer.get("orders", []),
        "open_blockers": [facts["blocker"]] if facts.get("blocker") else [],
        "must_not_ask": list(facts),
        "stale_warnings": warnings,
        "suggested_opening": opening,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "latency_ms": 0,
        "ambiguous": customer.get("ambiguous", False),
    }
