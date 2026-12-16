"""`/shop/*`: what a customer of the shop's website may see and do. On only when `HARNESS_STOREFRONT_DIR` is set (the
folder of the static site, served at `/cua-hang/` by the same process, so no CORS).

No AI logic here: products, prices, stock and orders come from the same MCP tools the agent calls, so the website and the
agent always quote the same numbers; chat runs through the `/calls` handlers, so staff see it in the inbox. Responses carry
only reply text and the customer's own orders: never the brief, the trace, the phone or the address.
Long-term memory is written when a call ends, so a chat left idle for `SHOP_CHAT_IDLE_S` seconds is closed here.
Demo only: a phone number is accepted without OTP.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints

from config.env import optional_env
from core.mcp.client import ToolError
from core.mcp.proxies import server_for
from gateway import call_routes as calls

log = logging.getLogger(__name__)
router = APIRouter(prefix="/shop", tags=["shop"])
Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^0\d{9}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
HIDDEN = {"keywords", "successor_sku", "discontinued"}  # search words and stock-keeping notes, not for the page
_idle: dict[str, asyncio.Task] = {}  # session_id → task that closes the chat
_order_lock = asyncio.Lock()


class Line(BaseModel):
    sku: str = Field(max_length=60)
    qty: int = Field(1, ge=1, le=20)


class QuoteBody(BaseModel):
    lines: list[Line] = Field(min_length=1, max_length=20)
    phone: Phone | None = None
    address: str | None = Field(None, max_length=300)


class OrderBody(BaseModel):
    lines: list[Line] = Field(min_length=1, max_length=20)
    phone: Phone
    address: Text
    payment: Literal["COD", "bank", "momo", "zalopay"] = "COD"
    total_vnd: int = Field(description="the total the customer saw; the order is refused when it changed")


class ChatBody(BaseModel):
    phone: Phone


class MessageBody(BaseModel):
    text: Text


def _idle_s() -> float:
    return float(optional_env("SHOP_CHAT_IDLE_S", "600"))


async def _tool(request: Request, name: str, **args) -> dict:
    try:
        out = await calls.get_agent(request).mcp.call(server_for(name), name, args)
    except ToolError as exc:
        raise HTTPException(503, {"code": "shop_unavailable", "message": "Cửa hàng đang bận, vui lòng thử lại."}) from exc
    if out.get("error") in ("state_unavailable", "tool_failed", "tool_timeout"):
        raise HTTPException(503, {"code": "shop_unavailable", "message": "Cửa hàng đang bận, vui lòng thử lại."})
    return out


def _stock(check: dict) -> dict:
    return {"in_stock": bool(check.get("in_stock")), "qty": check.get("qty", 0), "restock_expected": check.get("restock_expected")}


async def _by_sku(request: Request, skus: list[str]) -> list[dict]:
    """Catalog entries of these product or variant SKUs, unknown ones left out."""
    found = await asyncio.gather(*(_tool(request, "catalog__search", sku=s, include_discontinued=True) for s in dict.fromkeys(skus)))
    return [f["items"][0] for f in found if f["items"]]


@router.get("/products")
async def products(request: Request, sku: Annotated[list[str] | None, Query(max_length=60)] = None) -> dict:
    """Products on sale with today's price and stock: the given `sku`s in that order, or the first page of the catalog
    (the search tool returns at most 20). A one-per-customer discount is in the price here and checked
    again by `/quote` once the phone is known."""
    on = calls.DEFAULT_ON

    async def view(p: dict) -> dict:
        async def check(sku: str) -> tuple[dict, dict]:
            return await asyncio.gather(_tool(request, "pricing__get_quote", sku=sku, on=on), _tool(request, "inventory__check", sku=sku, on=on))

        # A variant has its own price: size 43 of a shoe costs more and is left out of the discount.
        (quote, stock), *variants = await asyncio.gather(check(p["sku"]), *(check(v["variant_sku"]) for v in p["variants"]))
        return {"sku": p["sku"], "name": p["name"], "category": p["category"], "list_price_vnd": quote["list_price_vnd"],
                "price_vnd": quote["final_price_vnd"],
                "gifts": [a["gift_sku"] for a in quote["applied_promos"] if a.get("gift_sku")],
                "attributes": {k: v for k, v in p["attributes"].items() if k not in HIDDEN}, **_stock(stock),
                "variants": [{"sku": v["variant_sku"], "size": v["size"], "color": v["color"],
                              "list_price_vnd": q["list_price_vnd"], "price_vnd": q["final_price_vnd"], **_stock(s)} for v, (q, s) in zip(p["variants"], variants)]}

    items = await _by_sku(request, sku) if sku else (await _tool(request, "catalog__search"))["items"]
    return {"on": on, "products": await asyncio.gather(*(view(p) for p in items if not p["attributes"].get("discontinued")))}


async def _quote(request: Request, lines: list[Line], phone: str | None, address: str | None) -> dict:
    args = {"lines": [ln.model_dump() for ln in lines], "on": calls.DEFAULT_ON}
    quote = await _tool(request, "pricing__quote_order", **args, **({"customer_phone": phone} if phone else {}),
                        **({"address": address} if address else {}))
    if quote.get("error"):
        raise HTTPException(400, {"code": quote["error"], "message": "Sản phẩm không còn bán."})
    return quote


@router.post("/quote")
async def quote(body: QuoteBody, request: Request) -> dict:
    q = await _quote(request, body.lines, body.phone, body.address)
    return {"lines": q["lines"], "total_vnd": q["total_vnd"], "freeship": q["freeship"]}


@router.post("/orders")
async def create_order(body: OrderBody, request: Request) -> dict:
    """Same path as the agent's `order__create`: prices come from the quote made here, never from the browser."""
    async with _order_lock:
        q = await _quote(request, body.lines, body.phone, body.address)
        if q["total_vnd"] != body.total_vnd:
            raise HTTPException(409, {"code": "price_changed", "message": "Giá vừa thay đổi, vui lòng xem lại tổng tiền.",
                                      "total_vnd": q["total_vnd"]})
        out = await _tool(request, "order__create", customer_phone=body.phone, on=calls.DEFAULT_ON, payment=body.payment,
                          address=body.address, lines=[{"sku": u["sku"], "qty": 1, "price_vnd": u["final_price_vnd"]} for u in q["units"]])
    if out.get("error"):
        message = {"out_of_stock": "Có sản phẩm không đủ hàng, vui lòng giảm số lượng.",
                   "cod_limit_exceeded": "Đơn trên 10.000.000đ cần chuyển khoản trước."}.get(out["error"], "Chưa đặt được đơn, vui lòng thử lại.")
        raise HTTPException(409, {"code": out["error"], "message": message, "sku": out.get("sku")})
    return {**{k: out.get(k) for k in ("order_id", "total_vnd", "estimated_delivery", "needs_confirmation_call")}, "freeship": q["freeship"]}


@router.post("/orders/search")
async def my_orders(body: ChatBody, request: Request) -> dict:
    """Orders of one phone, newest first, from the website, the agent and the CRM. POST keeps the phone out of access logs."""
    found = await _tool(request, "order__status", customer_phone=body.phone)
    catalog = await _by_sku(request, [ln["sku"] for o in found["orders"] for ln in o.get("lines") or [{"sku": o["sku"]}]])
    names = {p["sku"]: p["name"] for p in catalog} | {v["variant_sku"]: p["name"] for p in catalog for v in p["variants"]}

    def view(o: dict) -> dict:
        counts: dict[str, int] = {}
        for ln in o.get("lines") or [{"sku": o["sku"]}] * int(o.get("qty", 1)):
            counts[ln["sku"]] = counts.get(ln["sku"], 0) + 1
        return {"order_id": o["order_id"], "status": o.get("status"), "date": o.get("created_on") or o.get("date"),
                "total_vnd": o.get("total_vnd") or o.get("price_vnd"), "payment": o.get("payment"),
                "lines": [{"sku": sku, "name": names.get(sku, sku), "qty": n} for sku, n in counts.items()]}

    return {"orders": sorted(map(view, found["orders"]), key=lambda o: (o["date"] or "", o["order_id"]), reverse=True)}


# ---------- chat ----------
def _chat(request: Request, session_id: str) -> dict:
    """The open web chat behind this id; calls of other channels do not exist for the website."""
    info = calls.registry(request).get(session_id)
    if not info or not info.get("shop"):
        raise HTTPException(404, {"code": "not_found", "message": "Không có cuộc trò chuyện này."})
    if info["ended"]:
        raise HTTPException(409, {"code": "call_ended", "message": "Cuộc trò chuyện đã kết thúc."})
    return info


def _watch(request: Request, session_id: str) -> None:
    """(Re)start the idle clock of a chat."""
    _unwatch(session_id)

    async def close() -> None:
        await asyncio.sleep(_idle_s())
        _idle.pop(session_id, None)
        try:
            await calls.end_call(session_id, request)
        except Exception as exc:
            log.warning("idle chat not closed: %s", type(exc).__name__)

    _idle[session_id] = asyncio.create_task(close())


def _unwatch(session_id: str) -> None:
    task = _idle.pop(session_id, None)
    if task:
        task.cancel()


async def begin(request: Request, identity: calls.Identity, channel: str) -> str:
    """Open a chat that closes itself when idle; its session id. Shared with the Zalo bot."""
    out = await calls.start_call(calls.StartBody(identity=identity, channel=channel), request)
    _watch(request, out["session_id"])
    return out["session_id"]


async def reply(request: Request, session_id: str, text: str) -> AsyncIterator[dict]:
    """One turn as `{"chunk"}` … `{"done": True}` or `{"error": True}`; the trace row stays inside."""
    _unwatch(session_id)  # a slow turn must not be closed under the customer
    try:
        stream = await calls.turn(session_id, calls.TurnBody(text=text), request)
        async for raw in stream.body_iterator:
            event = json.loads(raw.removeprefix("data: "))
            yield {"chunk": event["chunk"]} if "chunk" in event else {"done": True} if event.get("done") else {"error": True}
    finally:
        _watch(request, session_id)


async def finish(request: Request, session_id: str) -> None:
    _unwatch(session_id)
    await calls.end_call(session_id, request)


async def finish_all(app: FastAPI, timeout_s: float = 30) -> None:
    """Server stopping: close the open chats so what customers said is remembered."""
    request = SimpleNamespace(app=app)
    try:
        done = await asyncio.wait_for(asyncio.gather(*(finish(request, s) for s in list(_idle)), return_exceptions=True), timeout_s)
    except TimeoutError:
        return log.warning("open chats not closed in %ss", timeout_s)
    for failed in (r for r in done if isinstance(r, Exception)):
        log.warning("chat not closed at stop: %s", type(failed).__name__)


@router.post("/chat")
async def start_chat(body: ChatBody, request: Request) -> dict:
    session_id = await begin(request, calls.Identity(phone=body.phone), "web_chat")
    calls.registry(request)[session_id]["shop"] = True
    return {"session_id": session_id}


@router.post("/chat/{session_id}/messages")
async def message(session_id: str, body: MessageBody, request: Request) -> StreamingResponse:
    """SSE: the events of `reply`."""
    _chat(request, session_id)

    async def events() -> AsyncIterator[str]:
        async for event in reply(request, session_id, body.text):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/chat/{session_id}/end")
async def end_chat(session_id: str, request: Request) -> dict:
    _chat(request, session_id)
    await finish(request, session_id)
    return {"ended": True}


def enabled() -> bool:
    return bool(optional_env("HARNESS_STOREFRONT_DIR", ""))


def mount_shop(app: FastAPI) -> None:
    """Add the website and its API when this process runs a shop that has one."""
    folder = optional_env("HARNESS_STOREFRONT_DIR", "")
    if not folder:
        return
    app.include_router(router)
    if Path(folder).is_dir():
        app.mount("/cua-hang", StaticFiles(directory=folder, html=True), name="storefront")
    else:
        log.warning("HARNESS_STOREFRONT_DIR is not a folder: %s", folder)
