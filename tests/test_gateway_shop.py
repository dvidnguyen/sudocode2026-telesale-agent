"""`/shop/*`: the website sees products, its own orders and reply text, and nothing of the brief, the trace or the PII."""

from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient

from gateway.api import create_app
from tests.test_gateway_calls import client as _calls_client  # noqa: F401  (shared fixture: throwaway schema, fake model)

PHONE, ADDRESS = "0987000111", "12 Nguyễn Đình Chiểu, quận 3, TP.HCM"
PRIVATE = ("brief", "trace", "tool_calls", "guard", "retrieval", "customer_text", "_internal", PHONE, ADDRESS)


@pytest.fixture
def client(monkeypatch, tmp_path, request):
    (tmp_path / "index.html").write_text("<h1>shop</h1>", encoding="utf-8")
    monkeypatch.setenv("HARNESS_STOREFRONT_DIR", str(tmp_path))
    monkeypatch.setenv("ZALO_BOT_TOKEN", "")  # a token in .env must not connect the real bot from a test
    return request.getfixturevalue("_calls_client")


def clean(text: str) -> None:
    assert not [word for word in PRIVATE if word in text]


def events(client: TestClient, sid: str, text: str) -> list[dict]:
    r = client.post(f"/shop/chat/{sid}/messages", json={"text": text})
    assert r.status_code == 200
    clean(r.text)
    return [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")]


def test_shop_is_off_without_a_storefront(monkeypatch):
    monkeypatch.delenv("HARNESS_STOREFRONT_DIR", raising=False)
    assert not [r for r in create_app(agent=object()).routes if getattr(r, "path", "").startswith(("/shop", "/cua-hang"))]


def test_products_order_and_my_orders(client):
    assert "shop" in client.get("/cua-hang/").text
    r = client.get("/shop/products")
    clean(r.text)
    item = next(p for p in r.json()["products"] if p["in_stock"] and not p["variants"])
    lines = [{"sku": item["sku"], "qty": 2}]
    quote = client.post("/shop/quote", json={"lines": lines, "phone": PHONE, "address": ADDRESS}).json()
    body = {"lines": lines, "phone": PHONE, "address": ADDRESS, "payment": "bank", "total_vnd": quote["total_vnd"]}

    stale = client.post("/shop/orders", json={**body, "total_vnd": 1})
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "price_changed"
    made = client.post("/shop/orders", json=body)
    assert made.status_code == 200 and made.json()["total_vnd"] == quote["total_vnd"]
    clean(made.text)

    mine = client.post("/shop/orders/search", json={"phone": PHONE})
    clean(mine.text)
    (order,) = mine.json()["orders"]
    assert order["order_id"] == made.json()["order_id"] and order["lines"] == [{"sku": item["sku"], "name": item["name"], "qty": 2}]
    assert client.post("/shop/orders/search", json={"phone": "0987000112"}).json() == {"orders": []}


def test_chosen_products_come_in_order_with_their_variants(client):
    r = client.get("/shop/products", params={"sku": ["SKU-SN-RUN2", "SKU-AP-X-2024", "SKU-NOPE", "SKU-AP-Y"]}).json()["products"]
    assert [p["sku"] for p in r] == ["SKU-SN-RUN2", "SKU-AP-Y"]  # discontinued and unknown ones are left out
    assert {(v["size"], v["color"]) for v in r[0]["variants"]} >= {(38, "den"), (42, "trang")}
    cost = {v["sku"]: (v["list_price_vnd"], v["price_vnd"]) for v in r[0]["variants"]}
    assert cost["SKU-SN-RUN2-42-DEN"] == (1690000, 1521000)
    assert cost["SKU-SN-RUN2-43-DEN"][0] == cost["SKU-SN-RUN2-43-DEN"][1] > 1690000  # surcharge, and no RUN-10


@pytest.mark.parametrize("change", [{"phone": "123"}, {"address": "  "}, {"lines": []}, {"lines": [{"sku": "SKU-AP-Y", "qty": 0}]}, {"payment": "card"}])
def test_bad_orders_are_refused(client, change):
    body = {"lines": [{"sku": "SKU-AP-Y"}], "phone": PHONE, "address": ADDRESS, "total_vnd": 1}
    assert client.post("/shop/orders", json={**body, **change}).status_code == 422


def test_chat_streams_text_only_and_staff_see_it_as_web_chat(client):
    r = client.post("/shop/chat", json={"phone": PHONE})
    assert list(r.json()) == ["session_id"]
    sid = r.json()["session_id"]
    out = events(client, sid, "mẫu này còn hàng không")
    assert out[-1] == {"done": True} and "đang có sẵn" in "".join(e.get("chunk", "") for e in out)
    assert all(set(e) <= {"chunk", "done"} for e in out)
    (call,) = [c for c in client.get("/calls").json()["calls"] if c["session_id"] == sid]
    assert call["channel"] == "web_chat" and call["n_turns"] == 1
    assert client.post(f"/shop/chat/{sid}/end").json() == {"ended": True}
    assert client.post(f"/shop/chat/{sid}/messages", json={"text": "alo"}).status_code == 409


def test_staff_calls_are_not_reachable_from_the_shop(client):
    sid = client.post("/calls", json={"identity": {"phone": PHONE}}).json()["session_id"]
    assert client.post(f"/shop/chat/{sid}/messages", json={"text": "alo"}).status_code == 404


def test_idle_chat_is_closed(client, monkeypatch):
    monkeypatch.setenv("SHOP_CHAT_IDLE_S", "0.2")
    sid = client.post("/shop/chat", json={"phone": PHONE}).json()["session_id"]
    for _ in range(40):
        if client.get(f"/calls/{sid}").json()["ended"]:
            return
        time.sleep(.1)
    pytest.fail("the idle chat stayed open")
