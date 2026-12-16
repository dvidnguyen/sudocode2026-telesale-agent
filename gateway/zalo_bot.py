"""Zalo Bot ↔ agent: long polling, so it works from a laptop without public HTTPS. On with `ZALO_BOT_TOKEN`, and only in the
gateway of a shop that has a website (`HARNESS_STOREFRONT_DIR`).

API: https://bot.zaloplatforms.com/docs/ (`getUpdates`, `sendChatAction`, `sendMessage`; error 408 = no new message).
Each Zalo user has one open call on channel `zalo_oa`, seen by staff like any other; it ends after the same idle time as a
web chat, or when the customer writes "kết thúc". Zalo gives no phone number: the bot asks once and keeps the link in
`shop_zalo_links`, which is how a web customer is recognised here. The phone is not verified: demo only.
The token is part of the URL, so request logging of httpx is switched off and errors are logged by code only.
"""

from __future__ import annotations

import asyncio
import logging
import re
from types import SimpleNamespace

import httpx
from fastapi import FastAPI

from config.env import optional_env
from core.agent.prompts import FILLERS
from gateway import call_routes as calls
from gateway import shop_routes as shop

log = logging.getLogger(__name__)
API = "https://bot-api.zaloplatforms.com"
POLL_S = 30
MAX_TEXT = 2000
DDL = """CREATE TABLE IF NOT EXISTS shop_zalo_links (
  zalo_id text PRIMARY KEY, phone text NOT NULL, created_at timestamptz NOT NULL DEFAULT now())"""
PHONE_RX = re.compile(r"(?<!\d)0\d(?:[\s.-]?\d){8}(?!\d)")
END_RX = re.compile(r"^\W*kết thúc\W*$", re.I)
ASK_PHONE = ("Hiên Nhài chào anh/chị. Em là trợ lý ảo của cửa hàng mẫu này. Cho em xin số điện thoại để em nhận ra mình nếu đã "
             "nhắn trên web nhé, dùng số giả cũng được. Không muốn cho số thì mình nhắn \"bỏ qua\".")
ONLY_TEXT = "Em chỉ đọc được tin nhắn chữ thôi ạ, mình nhắn chữ giúp em nhé."
ENDED = "Em đã kết thúc cuộc trò chuyện. Lần sau mình nhắn lại là em tư vấn tiếp ạ."
FAILED = "Em đang bị trục trặc, mình nhắn lại giúp em sau ít phút nhé."


class ZaloError(RuntimeError):
    def __init__(self, code: int | None):
        super().__init__(f"zalo error {code}")
        self.code = code


def spoken(reply: str) -> str:
    """The reply as one chat message: the "let me check" line only makes sense while a customer waits on a stream."""
    for line in FILLERS:
        if reply.startswith(line) and reply[len(line):].strip():
            return reply[len(line):].strip()
    return reply.strip()


class ZaloBot:
    def __init__(self, app: FastAPI, pool, token: str, client: httpx.AsyncClient | None = None):
        self.request = SimpleNamespace(app=app)  # what the `/calls` handlers read of a request
        self.pool = pool
        self._url = f"{optional_env('ZALO_BOT_API', API)}/bot{token}"
        self._http = client or httpx.AsyncClient()
        self._task: asyncio.Task | None = None
        self._turns: set[asyncio.Task] = set()
        self._locks: dict[str, asyncio.Lock] = {}  # one turn at a time per customer, in arrival order
        self._calls: dict[str, str] = {}  # zalo id → open session id
        self._asked: dict[str, str] = {}  # zalo id → first message, answered once the phone question is settled
        self._no_phone: set[str] = set()

    async def start(self) -> None:
        logging.getLogger("httpx").setLevel(logging.WARNING)
        async with self.pool.connection() as conn:
            await conn.execute(DDL)
        self._task = asyncio.create_task(self._poll())

    async def stop(self) -> None:
        tasks = [t for t in (self._task, *self._turns) if t]
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self._http.aclose()

    async def _api(self, method: str, body: dict | None = None, wait_s: float = 15):
        r = await self._http.post(f"{self._url}/{method}", json=body or {}, timeout=wait_s)
        try:
            data = r.json()
        except ValueError:
            raise ZaloError(r.status_code) from None
        if not data.get("ok"):
            raise ZaloError(data.get("error_code") or r.status_code)
        return data.get("result")

    async def _poll(self) -> None:
        wait, ready = 1, False
        while True:
            try:
                if not ready:
                    me = await self._api("getMe")
                    ready = True
                    log.warning("zalo bot ready: %s", (me or {}).get("account_name"))
                event = await self._api("getUpdates", {"timeout": str(POLL_S)}, wait_s=POLL_S + 10)
                wait = 1
                for e in event if isinstance(event, list) else [event] if event else []:
                    self._accept(e)
            except ZaloError as exc:
                if exc.code == 408:
                    await asyncio.sleep(.05)  # never a busy loop, even if the server answers at once
                    continue
                if exc.code == 401:
                    log.error("zalo bot off: ZALO_BOT_TOKEN is not valid")
                    return
                log.warning("zalo polling: error %s, again in %ss", exc.code, wait)
                await asyncio.sleep(wait)
                wait = min(wait * 2, 60)
            except httpx.ReadTimeout:
                continue
            except Exception as exc:  # never log the exception text: it can hold the URL
                log.warning("zalo polling: %s, again in %ss", type(exc).__name__, wait)
                await asyncio.sleep(wait)
                wait = min(wait * 2, 60)

    def _accept(self, event: dict) -> None:
        msg = event.get("message") or {}
        who, chat = msg.get("from") or {}, msg.get("chat") or {}
        if not who.get("id") or who.get("is_bot") or chat.get("chat_type") != "PRIVATE":
            return
        text = (msg.get("text") or "").strip() if event.get("event_name") == "message.text.received" else ""
        task = asyncio.create_task(self._handle(who["id"], chat["id"], text))
        self._turns.add(task)
        task.add_done_callback(self._turns.discard)

    async def _handle(self, zalo_id: str, chat_id: str, text: str) -> None:
        async with self._locks.setdefault(zalo_id, asyncio.Lock()):
            try:
                await self._api("sendChatAction", {"chat_id": chat_id, "action": "typing"})
            except Exception:
                pass  # only a hint to the customer
            try:
                reply = await self.answer(zalo_id, text[:MAX_TEXT]) if text else ONLY_TEXT
            except Exception as exc:
                log.warning("zalo turn failed: %s", type(exc).__name__)
                reply = FAILED
            try:
                for at in range(0, len(reply), MAX_TEXT):
                    await self._api("sendMessage", {"chat_id": chat_id, "text": reply[at:at + MAX_TEXT]})
            except Exception as exc:
                log.warning("zalo reply not sent: %s", exc if isinstance(exc, ZaloError) else type(exc).__name__)

    async def answer(self, zalo_id: str, text: str) -> str:
        """Reply to one message: settle the phone link first, then one agent turn."""
        if END_RX.match(text):
            session_id = self._calls.pop(zalo_id, None)
            if session_id and self._open(session_id):
                await shop.finish(self.request, session_id)
            return ENDED
        phone = await self._phone(zalo_id)
        if not phone and zalo_id not in self._no_phone:
            found = PHONE_RX.search(text)
            if not found and zalo_id not in self._asked:
                self._asked[zalo_id] = text
                return ASK_PHONE
            first = self._asked.pop(zalo_id, "")
            if found:
                phone = re.sub(r"\D", "", found.group())
                await self._link(zalo_id, phone)
                rest = PHONE_RX.sub("", text).strip(" .,:;-")
                text = first or (rest if len(rest.split()) > 3 else "Chào em")
            else:
                self._no_phone.add(zalo_id)
                text = first if text.lower().strip(" .!") == "bỏ qua" and first else text
        return await self._turn(zalo_id, phone, text)

    async def _turn(self, zalo_id: str, phone: str | None, text: str) -> str:
        session_id = self._calls.get(zalo_id)
        if not session_id or not self._open(session_id):
            session_id = self._calls[zalo_id] = await shop.begin(self.request, calls.Identity(phone=phone, zalo_id=zalo_id), "zalo_oa")
        parts, failed = [], False
        async for event in shop.reply(self.request, session_id, text):
            parts.append(event.get("chunk", ""))
            failed = failed or "error" in event
        out = spoken("".join(parts))
        if failed or not out:
            raise RuntimeError("no reply")
        return out

    def _open(self, session_id: str) -> bool:
        info = calls.registry(self.request).get(session_id)
        return bool(info) and not info["ended"]

    async def _phone(self, zalo_id: str) -> str | None:
        async with self.pool.connection() as conn:
            row = await (await conn.execute("SELECT phone FROM shop_zalo_links WHERE zalo_id = %s", (zalo_id,))).fetchone()
        return (row["phone"] if isinstance(row, dict) else row[0]) if row else None

    async def _link(self, zalo_id: str, phone: str) -> None:
        async with self.pool.connection() as conn:
            await conn.execute("INSERT INTO shop_zalo_links (zalo_id, phone) VALUES (%s, %s) "
                               "ON CONFLICT (zalo_id) DO UPDATE SET phone = EXCLUDED.phone", (zalo_id, phone))


async def open_zalo(app: FastAPI, pool) -> ZaloBot | None:
    token = optional_env("ZALO_BOT_TOKEN", "")
    if not token or not shop.enabled():
        return None
    bot = ZaloBot(app, pool, token)
    await bot.start()
    return bot
