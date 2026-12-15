"""Opt-in staging check. No request bodies, cookies or presigned URLs in output."""

import asyncio
import os
from urllib.parse import urlsplit

import httpx
import websockets


async def check():
    base = os.environ["API_URL"]
    if os.environ.get("STAGE") != "staging" or urlsplit(base).scheme != "https":
        raise RuntimeError("Only run against an HTTPS staging API")
    async with httpx.AsyncClient(base_url=base, timeout=35, follow_redirects=False) as api:
        login = await api.post(
            "/auth/login",
            json={"login": os.environ["SMOKE_LOGIN"], "password": os.environ["SMOKE_PASSWORD"]},
        )
        login.raise_for_status()
        api.headers["Authorization"] = "Bearer " + login.json()["access_token"]
        try:
            start = await api.post("/calls", json={"identity": {"phone": "0999999999"}})
            start.raise_for_status()
            path = "/calls/" + start.json()["session_id"]
            ended = False
            try:
                ticket = await api.post(path + "/voice/ws-url")
                ticket.raise_for_status()
                async with websockets.connect(ticket.json()["url"], open_timeout=25) as socket:
                    await socket.send(bytes(640))
                    await asyncio.wait_for(await socket.ping(), 15)
                    (await api.post(path + "/voice/barge", json={"heard": ""})).raise_for_status()
                    (await api.post(path + "/end")).raise_for_status()
                    ended = True
                    await asyncio.wait_for(socket.wait_closed(), 10)
                if (await api.post(path + "/voice/ws-url")).status_code != 410:
                    raise RuntimeError("closed call still eligible for URL")
            finally:
                if not ended:
                    await api.post(path + "/end")
        finally:
            await api.post("/auth/logout")
    print("Staging voice session OK")


if __name__ == "__main__":
    try:
        asyncio.run(check())
    except Exception as exc:
        raise SystemExit("Staging voice session failed: " + type(exc).__name__) from None
