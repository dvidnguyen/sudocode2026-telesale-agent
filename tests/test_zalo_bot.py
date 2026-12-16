"""The Zalo bot against a fake Zalo API: phone link, one call per customer, reply text, and the token never in the logs."""

from __future__ import annotations

import json
import logging
import time

import httpx
import pytest

from gateway import zalo_bot
from tests.test_gateway_calls import client as _calls_client  # noqa: F401

TOKEN = "123:secret-token"
PHONE = "0987000111"


class FakeZalo:
    def __init__(self):
        self.inbox, self.sent, self.valid = [], [], True

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.url.path.startswith(f"/bot{TOKEN}/")
        method, body = request.url.path.rsplit("/", 1)[1], json.loads(request.content)
        if not self.valid:
            return httpx.Response(200, json={"ok": False, "error_code": 401, "description": "Unauthorized"})
        if method == "getUpdates":
            if not self.inbox:
                time.sleep(.01)
                return httpx.Response(200, json={"ok": False, "error_code": 408, "description": "Request timeout"})
            return httpx.Response(200, json={"ok": True, "result": self.inbox.pop(0)})
        if method == "sendMessage":
            self.sent.append(body["text"])
        return httpx.Response(200, json={"ok": True, "result": {"account_name": "bot.test"}})

    def say(self, text: str | None, user: str = "z1", chat_type: str = "PRIVATE") -> None:
        self.inbox.append({"event_name": "message.text.received" if text else "message.sticker.received", "message": {
            "from": {"id": user, "display_name": "Ted", "is_bot": False}, "chat": {"id": user, "chat_type": chat_type}, **({"text": text} if text else {})}})

    def wait(self, n: int) -> list[str]:
        for _ in range(500):
            if len(self.sent) >= n:
                return self.sent
            time.sleep(.01)
        raise AssertionError(self.sent)


@pytest.fixture
def zalo(monkeypatch, tmp_path):
    fake = FakeZalo()
    real = httpx.AsyncClient
    monkeypatch.setattr(zalo_bot.httpx, "AsyncClient", lambda: real(transport=httpx.MockTransport(fake)))
    monkeypatch.setenv("ZALO_BOT_TOKEN", TOKEN)
    monkeypatch.setenv("HARNESS_STOREFRONT_DIR", str(tmp_path))
    return fake


def test_phone_is_asked_once_then_the_first_question_is_answered(zalo, request, caplog):
    caplog.set_level(logging.INFO)
    client = request.getfixturevalue("_calls_client")
    zalo.say("mẫu này còn hàng không")
    assert zalo.wait(1) == [zalo_bot.ASK_PHONE]
    zalo.say("số chị 0987 000 111")
    assert "đang có sẵn" in zalo.wait(2)[1]
    zalo.say("cảm ơn em")
    zalo.wait(3)
    (call,) = client.get("/calls").json()["calls"]
    assert (call["channel"], call["identity"], call["n_turns"]) == ("zalo_oa", {"phone": PHONE, "zalo_id": "z1"}, 2)
    zalo.say("Kết thúc.")
    assert zalo.wait(4)[3] == zalo_bot.ENDED
    assert client.get("/calls").json()["calls"][0]["ended"]
    assert TOKEN not in caplog.text and PHONE not in caplog.text


def test_customer_may_skip_the_phone(zalo, request):
    client = request.getfixturevalue("_calls_client")
    zalo.say("mẫu này còn hàng không")
    zalo.wait(1)
    zalo.say("bỏ qua")
    assert "đang có sẵn" in zalo.wait(2)[1]
    (call,) = client.get("/calls").json()["calls"]
    assert call["identity"] == {"zalo_id": "z1"}


def test_stickers_get_a_hint_and_groups_are_ignored(zalo, request):
    request.getfixturevalue("_calls_client")
    zalo.say("alo", user="g1", chat_type="GROUP")
    zalo.say(None)
    assert zalo.wait(1) == [zalo_bot.ONLY_TEXT]
    time.sleep(.1)
    assert len(zalo.sent) == 1


def test_bad_token_stops_the_bot_and_not_the_gateway(zalo, request, caplog):
    zalo.valid = False
    client = request.getfixturevalue("_calls_client")
    time.sleep(.1)
    assert client.get("/health").json() == {"ok": True}
    assert "not valid" in caplog.text and TOKEN not in caplog.text


def test_filler_line_is_dropped_only_in_front_of_an_answer():
    line = zalo_bot.FILLERS[0]
    assert zalo_bot.spoken(f"{line} Còn hàng ạ.") == "Còn hàng ạ."
    assert zalo_bot.spoken(line) == line
