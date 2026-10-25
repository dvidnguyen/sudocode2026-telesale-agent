"""The router determines which business actions the agent may request."""

READ_TOOLS = {
    "crm.get_customer",
    "catalog.search",
    "inventory.check",
    "pricing.get_quote",
    "order.status",
    "rag.retrieve",
}
ROUTE_ACTIONS = {
    "order": {"order.create"},
    "after_sales": {"order.update"},
    "callback": {"schedule.callback"},
    "handoff": {"handoff.transfer"},
}


def allowed_tools(route: str) -> set[str]:
    return READ_TOOLS | ROUTE_ACTIONS.get(route, set())
