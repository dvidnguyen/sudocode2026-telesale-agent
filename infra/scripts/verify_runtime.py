"""Offline compose only. Exercise the Next.js proxy and both socket paths with synthetic data."""

import asyncio
import json
import os

import httpx
import websockets


async def main():
    root = os.getenv("SMOKE_ROOT", "http://web:3000/api/gw")
    async with httpx.AsyncClient(base_url=root, timeout=45) as client:
        for path in ("health", "ping", "customers", "calls", "callbacks", "console/asr"):
            response = await client.get(path)
            response.raise_for_status()
            print(path, response.status_code, list(response.json()))
        response = await client.post("calls", json={"identity": {"phone": "0999999999"}})
        response.raise_for_status()
        sid = response.json()["session_id"]
        for path in ("/ws?session_id=" + sid, f"/calls/{sid}/voice/stream"):
            async with websockets.connect(
                root.replace("http:", "ws:") + path, open_timeout=45, ping_timeout=60
            ) as ws:
                await ws.send(json.dumps({"type": "reset"}))
                await ws.send(bytes(640))
                await asyncio.sleep(1)
                await asyncio.wait_for(await ws.ping(), 45)
                print(path.split("?")[0], "OK")


if __name__ == "__main__":
    asyncio.run(main())
