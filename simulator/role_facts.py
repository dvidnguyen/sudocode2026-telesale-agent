from __future__ import annotations

from types import ModuleType

from simulator.types import RoleFacts, SessionPlan

# Mọi field trong generation_facts_json phải thuộc một trong hai nhóm này.
# Field lạ sẽ bị validator báo lỗi để không lọt sang prompt sai vai.
_METADATA_KEYS = {"customer_id", "region", "persona_id", "session_count"}
_PRODUCT_KEYS = {"target_sku", "product_name", "category", "list_price_vnd", "stock"}
_PRODUCT_ATTRIBUTE_KEYS = {"warranty_months", "room_area_m2", "return_days"}
_VARIANT_KEYS = {"variant_sku", "size", "color", "variant_price_delta_vnd"}
_HISTORY_KEYS = {"seed_history_session_ids", "seed_order_ids"}
_KNOWN_KEYS = _METADATA_KEYS | _PRODUCT_KEYS | _PRODUCT_ATTRIBUTE_KEYS | _VARIANT_KEYS | _HISTORY_KEYS


class FactValidationError(RuntimeError):
    def __init__(self, session_id: str, issues: list[str]):
        self.session_id = session_id
        self.issues = issues
        super().__init__(f"{session_id}: " + "; ".join(issues))


def validate_generation_facts(
    session: SessionPlan,
    facts: dict[str, object],
    crm_customer: dict[str, object],
    tools: ModuleType,
) -> list[str]:
    """Đối chiếu facts của journey final với catalog, inventory timeline và CRM. Trả về list lỗi."""
    issues: list[str] = []
    call_date = session["call_date"]

    unknown = sorted(set(facts) - _KNOWN_KEYS)
    if unknown:
        issues.append(f"unknown fact keys {unknown}")

    expected_meta = {
        "customer_id": session["customer_id"],
        "region": session["region"],
        "persona_id": session["persona_id"],
        "target_sku": session["target_sku"],
        "product_name": session["target_product_name"],
        "session_count": int(session["session_count"]),
    }
    for key, expected in expected_meta.items():
        if facts.get(key) != expected:
            issues.append(f"{key}={facts.get(key)!r} != session row {expected!r}")

    for key in ("name", "honorific", "region"):
        row_key = "customer_name" if key == "name" else key
        if crm_customer.get(key) != session[row_key]:
            issues.append(f"{row_key}={session[row_key]!r} != CRM {crm_customer.get(key)!r}")

    product = tools._BY_SKU.get(facts.get("target_sku"))
    if product is None:
        issues.append(f"target_sku {facts.get('target_sku')!r} not in catalog")
        return issues

    for key in ("name", "category", "list_price_vnd"):
        fact_key = "product_name" if key == "name" else key
        if facts.get(fact_key) != product[key]:
            issues.append(f"{fact_key}={facts.get(fact_key)!r} != catalog {product[key]!r}")

    for key in _PRODUCT_ATTRIBUTE_KEYS & set(facts):
        if facts[key] != product["attributes"].get(key):
            issues.append(f"{key}={facts[key]!r} != catalog {product['attributes'].get(key)!r}")

    stock = tools.inventory_check(product["sku"], on=call_date)
    if facts.get("stock") != stock.get("qty"):
        issues.append(f"stock={facts.get('stock')!r} != inventory_check on {call_date} {stock.get('qty')!r}")

    if "variant_sku" in facts:
        variant = next((v for v in product["variants"] if v["variant_sku"] == facts["variant_sku"]), None)
        if variant is None:
            issues.append(f"variant_sku {facts['variant_sku']!r} not a variant of {product['sku']}")
        else:
            for key, fact_key in (("size", "size"), ("color", "color"), ("price_delta_vnd", "variant_price_delta_vnd")):
                if facts.get(fact_key) != variant[key]:
                    issues.append(f"{fact_key}={facts.get(fact_key)!r} != catalog {variant[key]!r}")
    elif _VARIANT_KEYS & set(facts):
        issues.append("variant fields present without variant_sku")

    crm_session_ids = {s["session_id"] for s in crm_customer.get("sessions", [])}
    crm_order_ids = {o["order_id"] for o in crm_customer.get("orders", [])}
    for sid in facts.get("seed_history_session_ids", []):
        if sid not in crm_session_ids:
            issues.append(f"seed session {sid} not in CRM")
    for oid in facts.get("seed_order_ids", []):
        if oid not in crm_order_ids:
            issues.append(f"seed order {oid} not in CRM")

    return issues


def build_role_facts(
    session: SessionPlan,
    facts: dict[str, object],
    crm_customer: dict[str, object],
    tools: ModuleType,
) -> RoleFacts:
    """Tách facts theo vai. Raise FactValidationError nếu facts lệch catalog/CRM."""
    issues = validate_generation_facts(session, facts, crm_customer, tools)
    if issues:
        raise FactValidationError(session["session_id"], issues)

    seed_sessions = _pick(crm_customer.get("sessions", []), "session_id", facts.get("seed_history_session_ids", []))
    seed_orders = _pick(crm_customer.get("orders", []), "order_id", facts.get("seed_order_ids", []))

    # C chỉ biết những gì khách tự biết: bản thân, nhu cầu, sản phẩm đang quan tâm (tên),
    # size/màu muốn mua và lịch sử của chính mình. Không có giá, tồn kho, spec catalog.
    customer_facts: dict[str, object] = {
        "name": session["customer_name"],
        "honorific": session["honorific"],
        "region": session["region"],
        "channel": session["channel"],
        "channel_identity": session["channel_identity"],
        "call_date": session["call_date"],
        "primary_need": session["primary_need"],
        # Hoàn cảnh, thông tin riêng và ý định hôm nay của khách (cột customer_goal, giống customer_goal của BTC).
        "customer_goal": session.get("customer_goal", ""),
        "product_interest": facts["product_name"],
        "own_past_sessions": seed_sessions,
        "own_past_orders": seed_orders,
        # Journey final chưa có fact riêng theo session (budget, blocker, giá đã được báo...).
        "session_specific": {},
    }
    if "variant_sku" in facts:
        customer_facts["desired_variant"] = {"size": facts["size"], "color": facts["color"]}

    product = tools._BY_SKU[facts["target_sku"]]
    # target_product / variant: sự thật theo kế hoạch, chỉ code dùng để soát (A không thấy, phải tự tra tool).
    # call_brief: thứ hệ thống thật có khi nhận cuộc gọi = tra CRM theo định danh của kênh (BTC call_brief.schema).
    agent_facts: dict[str, object] = {
        "call_date": session["call_date"],
        "call_brief": call_brief(session, tools),
        "target_product": {
            "sku": product["sku"],
            "name": product["name"],
            "category": product["category"],
            "list_price_vnd": product["list_price_vnd"],
            # Đủ thuộc tính catalog (features, child_safe_lock, stages...), không chỉ các key có trong generation_facts:
            # thiếu thì A tự đoán thông số (vd nói Mini dùng HEPA H13 trong khi catalog ghi H11).
            "attributes": dict(product["attributes"]),
            "stock_on_call_date": tools.inventory_check(product["sku"], on=session["call_date"]),
        },
    }
    if "variant_sku" in facts:
        agent_facts["variant"] = {
            "variant_sku": facts["variant_sku"],
            "size": facts["size"],
            "color": facts["color"],
            "price_delta_vnd": facts["variant_price_delta_vnd"],
            "stock_on_call_date": tools.inventory_check(facts["variant_sku"], on=session["call_date"]),
        }

    return RoleFacts(customer=customer_facts, agent=agent_facts)


_IDENTITY_ARG = {"hotline": "phone", "chat_fanpage": "fb_id", "zalo_oa": "zalo_id"}


def call_brief(session: SessionPlan, tools: ModuleType) -> dict[str, object]:
    """Tra CRM bằng định danh kênh như hệ thống thật. Số dùng chung trả `ambiguous` để A tự xác nhận danh tính."""
    arg = _IDENTITY_ARG.get(session["channel"], "phone")
    return tools.crm_get_customer(**{arg: session["channel_identity"]})


def planning_warnings(session: SessionPlan, role_facts: RoleFacts) -> list[str]:
    """Mâu thuẫn ở tầng kịch bản: facts đúng nhưng session plan không khả thi."""
    warnings: list[str] = []
    stock = role_facts.agent.get("variant", role_facts.agent["target_product"])["stock_on_call_date"]
    if session["session_outcome"] == "chot_don" and not stock.get("in_stock"):
        warnings.append(f"session_outcome=chot_don but {stock['sku']} out of stock on {session['call_date']}")
    return warnings


def _pick(rows: object, key: str, ids: object) -> list[dict[str, object]]:
    if not isinstance(rows, list) or not isinstance(ids, list):
        return []
    return [row for row in rows if isinstance(row, dict) and row.get(key) in ids]
