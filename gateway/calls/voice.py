from starlette.requests import HTTPConnection
from gateway.calls.common import _customer_public, _prices, _turn_row


def make_on_turn(conn: HTTPConnection, info: dict, agent, session_id: str):
    """Callback that stores each answered voice turn in the call registry (inbox / Trace see it)."""

    async def on_turn(text: str, reply: str, total_ms: int) -> dict:
        row = await _turn_row(
            agent, session_id, len(info["turns"]) + 1, text, reply, total_ms, _prices(conn)
        )
        row["channel_mode"] = "voice"
        info["turns"].append(row)
        values = (await agent.graph.aget_state(agent._config(session_id))).values
        customer = _customer_public(values.get("customer"))
        if customer != info.get(
            "customer"
        ):  # identified mid-call: the UI refreshes the brief panel
            info["customer"], info["brief"] = (
                customer,
                values.get("brief") or info.get("brief") or {},
            )
            row["customer"], row["brief"] = customer, info["brief"]
        return row

    return on_turn
