"""`/customers` and `/callbacks`: the Customers and Callbacks pages (docs/specs/customers-page.md, callbacks-page.md).

No AI logic: the lists and the profile view come from `core.backoffice.customers` / `callbacks`; the open items of a
customer come from long-term memory through the agent (the memory server). The timeline of a customer is
`GET /customers/{id}/timeline` in `call_routes.py`. Deleting one fact or everything (QT-06) is a supervisor action
here (`DELETE`, confirmed in the UI) and goes through the same `LongTermMemory.forget` the call flow uses.
"""

from __future__ import annotations

from datetime import date, datetime

import psycopg.errors
from fastapi import APIRouter, Depends, HTTPException, Query, Request

from core.backoffice.callbacks import STATUSES, CallbackStore
from core.backoffice.customers import CustomerStore
from gateway.deps import optional_user, supervisor_or_open

router = APIRouter(tags=["customers"], dependencies=[Depends(optional_user)])
listings = APIRouter(tags=["customers"], dependencies=[Depends(optional_user)])


def _pool(request: Request):
    ops = getattr(request.app.state, "ops", None)
    if ops is None:
        raise HTTPException(503, {"code": "store_unavailable", "message": "kho dữ liệu chưa sẵn sàng"})
    return ops.pool


def _store(request: Request) -> CustomerStore:
    store = getattr(request.app.state, "customer_store", None)
    if store is None:
        store = request.app.state.customer_store = CustomerStore(_pool(request))
    return store


def _callbacks(request: Request) -> CallbackStore:
    store = getattr(request.app.state, "callback_store", None)
    if store is None:
        store = request.app.state.callback_store = CallbackStore(_pool(request))
    return store


@listings.get("/customers")
async def list_customers(request: Request, q: str | None = None, on: date | None = None,
                         limit: int = Query(200, ge=1, le=1000)) -> dict:
    """Customers with call count, last call and how many profile facts passed their TTL on `on` (default today)."""
    try:
        items = await _store(request).list(q=q, on=on, limit=limit)
    except psycopg.errors.UndefinedTable:  # memory is off: its tables were never created
        items = []
    return {"items": items, "total": len(items)}


@router.get("/customers/{customer_id}")
async def customer_detail(customer_id: str, request: Request, on: date | None = None) -> dict:
    """Profile with each fact's age and TTL flag, replaced values, calls and the open items from memory."""
    try:
        detail = await _store(request).detail(customer_id, on=on)
    except psycopg.errors.UndefinedTable:
        detail = None
    if detail is None:
        raise HTTPException(404, {"code": "not_found", "message": "không có khách này"})
    agent = getattr(request.app.state, "agent", None)
    memory = agent.context.long_term_memory if agent is not None else None
    detail["open_items"] = [] if memory is None or detail["forgotten_on"] else await memory.episodes.open_items(customer_id)
    return detail


def _memory(request: Request):
    agent = getattr(request.app.state, "agent", None)
    if agent is None or agent.context.long_term_memory is None:
        raise HTTPException(503, {"code": "memory_off", "message": "bộ nhớ dài hạn chưa bật"})
    return agent.context.long_term_memory


@router.delete("/customers/{customer_id}/facts/{key}", dependencies=[Depends(supervisor_or_open)])
async def forget_fact(customer_id: str, key: str, request: Request, on: date | None = None) -> dict:
    """Delete one profile fact (QT-06). The UI asks for confirmation before calling this."""
    deleted = await _memory(request).forget(customer_id, (on or date.today()).isoformat(), key)
    if not deleted and await _store(request).detail(customer_id, on=on) is None:
        raise HTTPException(404, {"code": "not_found", "message": "không có khách này"})
    return {"ok": True, "deleted": deleted}


@router.delete("/customers/{customer_id}", dependencies=[Depends(supervisor_or_open)])
async def forget_customer(customer_id: str, request: Request, on: date | None = None) -> dict:
    """Delete the customer's profile and call history (QT-06); the request date keeps seed history from loading again."""
    deleted = await _memory(request).forget(customer_id, (on or date.today()).isoformat())
    return {"ok": True, "deleted": deleted}


@listings.get("/callbacks")
async def list_callbacks(request: Request, status: str | None = None, day: date | None = None,
                         now: datetime | None = None) -> dict:
    """Callback queue by time. `status`: upcoming | overdue (against `now`, default the server clock)."""
    if status is not None and status not in STATUSES:
        raise HTTPException(400, {"code": "invalid_value", "message": f"status phải là một trong {', '.join(STATUSES)}"})
    try:
        items = await _callbacks(request).list(now=now, status=status, day=day)
    except psycopg.errors.UndefinedTable:  # no callback was ever booked in this database
        items = []
    return {"items": items, "total": len(items),
            "counts": {s: sum(c["status"] == s for c in items) for s in STATUSES}}
