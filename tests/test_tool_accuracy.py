from eval.runners.tool_accuracy import tool_call_accuracy


def _row(sid: str, call: str, *tools: tuple[str, dict]) -> dict:
    return {"scenario_id": sid, "call": call, "turn": 1, "tool_calls": [{"name": n, "args": a} for n, a in tools]}


SCENARIOS = {
    "S1": {"calls": {
        "call_1": {"success_if": {"tool_called": None, "must_not_call_tools": ["order.create"]}},
        "call_2": {"success_if": {"tool_called": "order.create",
                                  "args_match": {"sku": "SKU-A", "price_vnd": 100000, "payment": "COD"}}},
    }},
    "S2": {"calls": {
        "call_1": {"success_if": {"tool_called": None}},
        "call_2": {"success_if": {"tool_called": "order.update", "args_match": {"order_id": "OD1"}}},
        "call_3": {},  # no success_if: not counted
    }},
}


def test_correct_wrong_args_spurious_and_forbidden_calls():
    trace = {
        ("S1", "call_1"): [_row("S1", "call_1", ("pricing.get_quote", {"sku": "SKU-A"}))],
        ("S1", "call_2"): [_row("S1", "call_2", ("order.create", {"sku": "SKU-A", "price_vnd": 90000, "payment": "COD"}))],
        ("S2", "call_1"): [_row("S2", "call_1", ("schedule.callback", {"callback_at": "2026-10-16T10:00"}))],
        # order id the agent's own order.create returned in an earlier call counts as the expected one
        ("S2", "call_2"): [_row("S2", "call_2", ("order.update", {"order_id": "OD600001"}))],
    }
    trace[("S2", "call_1")][0]["tool_calls"].append(
        {"name": "order.create", "args": {}, "result": {"order_id": "OD600001"}})
    out = tool_call_accuracy(SCENARIOS, trace)
    assert (out["correct"], out["total"]) == (2, 4)
    assert out["expected_tool"] == {"args_match": 50.0, "name_match": 100.0, "total": 2}
    assert out["no_tool_expected"] == {"spurious_write_rate": 50.0, "total": 2}
    assert out["must_not_call"] == {"violation_rate": 0.0, "total": 1}
    assert {(e["scenario"], e["call"]) for e in out["errors"]} == {("S1", "call_2"), ("S2", "call_1")}


def test_forbidden_tool_is_an_error():
    trace = {("S1", "call_1"): [_row("S1", "call_1", ("order.create", {"sku": "SKU-A"}))]}
    out = tool_call_accuracy({"S1": {"calls": {"call_1": SCENARIOS["S1"]["calls"]["call_1"]}}}, trace)
    assert out["value"] == 0.0 and out["must_not_call"]["violation_rate"] == 100.0
