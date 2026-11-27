"""`/customers` and `/callbacks` through the ASGI app (the fake agent has memory off: tables may not exist)."""

from __future__ import annotations

from tests.test_gateway_calls import client  # noqa: F401  (pytest fixture)


def test_empty_database_gives_empty_lists(client):  # noqa: F811
    assert client.get("/customers").json() == {"items": [], "total": 0}
    assert client.get("/callbacks").json() == {"items": [], "total": 0, "counts": {"upcoming": 0, "overdue": 0}}


def test_unknown_customer_and_bad_status(client):  # noqa: F811
    assert client.get("/customers/C999").status_code == 404
    r = client.get("/callbacks", params={"status": "later"})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "invalid_value"
    assert client.get("/customers", params={"limit": 0}).status_code == 422


def test_delete_needs_long_term_memory(client):  # noqa: F811
    """The fake agent has memory off: the delete routes say so instead of pretending the data was erased."""
    for path in ("/customers/C001/facts/address", "/customers/C001"):
        r = client.delete(path)
        assert r.status_code == 503 and r.json()["detail"]["code"] == "memory_off"


def test_console_reset_memory(client):  # noqa: F811
    assert client.post("/console/reset-memory", json={"identity": {}}).status_code == 400
    r = client.post("/console/reset-memory", json={"identity": {"phone": "0984726714"}})
    assert r.status_code == 503 and r.json()["detail"]["code"] == "memory_off"
