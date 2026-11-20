"""`/dashboard/*` through the ASGI app: a fake-model call is stored by the call routes and counted; eval runs are
read from a temporary runs folder."""

from __future__ import annotations

import json

from gateway import dashboard_routes
from tests.test_gateway_calls import client, sse  # noqa: F401  (pytest fixture)


def test_call_is_stored_and_counted(client):  # noqa: F811
    sid = client.post("/calls", json={"identity": {"phone": "0984726714"}, "channel": "hotline"}).json()["session_id"]
    assert sse(client, sid, "AirPure Y còn hàng không em")[-1]["done"] is True
    assert client.post(f"/calls/{sid}/end").status_code == 200
    assert client.post(f"/calls/{sid}/end").status_code == 200  # a second end does not wipe the stored usage

    r = client.get("/dashboard/ops", params={"days": 7})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["totals"]["calls"] == 1 and d["totals"]["ended"] == 1 and d["by_channel"] == {"hotline": 1}
    assert d["totals"]["identified"] == 1 and d["outcomes"] == {"khong_ro": 1}  # memory off, no tool settled it
    assert d["latency"]["turns"] == 1 and d["latency"]["ttft"]["n"] == 1
    assert d["tickets"]["c5"]["total"] >= 0 and "knowledge_gaps" in d["tickets"]
    assert "0984726714" not in r.text  # no phone in the stored measurements
    assert client.get("/dashboard/ops", params={"days": 0}).status_code == 422


def _report(n: int, baseline: bool = True) -> dict:
    block = {"repeat_question_rate": {"value": 3.7}, "task_success_rate": {"value": 92.3, "passed": 84, "total": 91},
             "hallucination_rate": {"value": 3.3, "price_promo_only": {"value": 0.8}},
             "calls_to_close": {"value": 2.0, "n_closed": 81, "n_scenarios": n},
             "latency": {"ttft": {"p50_ms": 900, "p95_ms": 2500}, "warning": None}}
    return {"n_scenarios": n, "system": block, "baseline": block if baseline else None,
            "comparison": {"meets_tsr_70pct": True}}


def test_eval_runs_and_one_run(client, tmp_path, monkeypatch):  # noqa: F811
    for name, n, base in [("2026-11-17-dev91", 91, True), ("2026-11-18-pilot", 1, True), ("2026-11-18-nobase", 91, False)]:
        (tmp_path / name).mkdir()
        (tmp_path / name / "report.json").write_text(json.dumps(_report(n, base)), encoding="utf-8")
    (tmp_path / "2026-11-17-dev91" / "README.txt").write_text("Cả bộ dev 91\nchi tiết", encoding="utf-8")
    row = {"scenario_id": "J1", "call": "call_1", "_model": "openai/gpt-4.1-mini",
           "_tokens": {"input": 0, "output": 0, "by_role": {"agent": {"input": 1_000_000, "output": 0, "cached": 0, "calls": 1}}}}
    (tmp_path / "2026-11-17-dev91" / "full.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    (tmp_path / "junk").mkdir()
    monkeypatch.setattr(dashboard_routes, "RUNS", tmp_path)

    runs = client.get("/dashboard/eval/runs").json()
    assert [r["name"] for r in runs["runs"]] == ["2026-11-18-pilot", "2026-11-18-nobase", "2026-11-17-dev91"]
    assert runs["default"] == "2026-11-17-dev91"  # the full run with a baseline, not the newer pilot

    one = client.get("/dashboard/eval/runs/2026-11-17-dev91").json()
    assert one["note"] == "Cả bộ dev 91" and one["calls_to_close"]["system"] == {"value": 2.0, "n_closed": 81, "n_scenarios": 91}
    tsr = next(r for r in one["rows"] if r["key"] == "task_success_rate.value")
    assert tsr["system"] == 92.3 and tsr["pass"] is True and tsr["threshold"] == "≥ 70 %"
    cost = one["cost"]["system"]
    assert cost["model"] == "openai/gpt-4.1-mini" and cost["priced"] and cost["per_call_mean_usd"] == 0.4  # seeded price
    assert cost["all_roles"] is True and one["cost"]["baseline"] is None and one["tool_call_accuracy"] is None
    assert client.get("/dashboard/eval/runs/..%2Fsecrets").status_code == 404
    assert client.get("/dashboard/eval/runs/junk").status_code == 404
