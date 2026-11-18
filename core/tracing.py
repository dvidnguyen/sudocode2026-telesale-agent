"""LangSmith runs for the harness steps outside the LangGraph graph, grouped in the call's thread.

The graph's own runs carry `thread_id` = session id (LangGraph config). The steps around it get the same
`thread_id`, so one LangSmith thread is one call:
- `call.start`: identification + Call Brief (what long-term memory gave the call);
- `turn`: one customer turn, input = what the customer said, output = what they heard (harness filler / closing
  opener + streamed reply); the LangGraph run and `turn.observe` (turn notes, Jev verify) nest under it;
- `memory.consolidate`: end of call, the summary model call and the facts written / superseded / deleted.

No-op unless `LANGSMITH_TRACING=true` (then `traceable` sends nothing). Phones and raw addresses are masked in
what is sent: inputs and outputs pass through `scrub`.
"""

from __future__ import annotations

import functools
import inspect
import re
from dataclasses import asdict
from typing import Any

from langsmith import traceable

PHONE_RX = re.compile(r"(?<!\d)0\d{9}(?!\d)")
PII_KEYS = {"phone", "customer_phone", "address", "delivery_address", "vault", "address_map", "pii"}


def scrub(value: Any) -> Any:
    """`value` with phone numbers replaced and PII keys dropped, recursively (for what goes to LangSmith)."""
    if isinstance(value, dict):
        return {k: ("[masked]" if k in PII_KEYS and v else scrub(v)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [scrub(v) for v in value]
    if isinstance(value, str):
        return PHONE_RX.sub("[PHONE]", value)
    return value


def in_thread(session_id: str) -> dict:
    """`langsmith_extra` that puts a run in the call's thread."""
    return {"metadata": {"thread_id": session_id}}


def step(name: str, *, drop: tuple[str, ...] = (), thread_arg: str = "session_id"):
    """Decorator for an async harness step: a chain run `name` in the thread of the call whose id is the keyword
    argument `thread_arg`; inputs without `drop` (objects, models, long message lists), everything scrubbed.
    The wrapped call takes `ls_parent` (a run tree) to nest the run under it, e.g. a task started inside a turn."""
    def inputs(raw: dict) -> dict:
        return scrub({k: v for k, v in raw.items() if k not in drop and k != "self"})

    def outputs(raw: Any) -> Any:
        if hasattr(raw, "__dataclass_fields__"):
            raw = asdict(raw)
        return scrub(raw if isinstance(raw, dict) else {"output": raw})

    def deco(fn):
        traced = traceable(name=name, run_type="chain", process_inputs=inputs, process_outputs=outputs)(fn)
        sig = inspect.signature(fn)

        @functools.wraps(fn)
        async def run(*args, ls_parent: Any = None, **kwargs):
            try:
                sid = sig.bind_partial(*args, **kwargs).arguments.get(thread_arg)
            except TypeError:
                sid = None
            extra = {**(in_thread(sid) if sid else {}), **({"parent": ls_parent} if ls_parent else {})}
            return await (traced(*args, **kwargs, langsmith_extra=extra) if extra else traced(*args, **kwargs))

        return run

    return deco


def stream_step(name: str, *, thread_arg: str = "session_id", text_arg: str = "text"):
    """Decorator for an async generator method yielding text: a chain run `name` in the call's thread, input
    `text_arg`, output the yielded text joined (`heard`); runs started inside (the graph, observe) nest under it."""
    def inputs(raw: dict) -> dict:
        return scrub({"customer_text": raw.get(text_arg)})

    def reduce(chunks: list) -> dict:
        return scrub({"heard": "".join(c for c in chunks if isinstance(c, str))})

    def deco(fn):
        traced = traceable(name=name, run_type="chain", process_inputs=inputs, reduce_fn=reduce)(fn)
        sig = inspect.signature(fn)

        @functools.wraps(fn)
        async def run(*args, **kwargs):
            try:
                sid = sig.bind_partial(*args, **kwargs).arguments.get(thread_arg)
            except TypeError:
                sid = None
            gen = traced(*args, **kwargs, langsmith_extra=in_thread(sid)) if sid else traced(*args, **kwargs)
            async for piece in gen:
                yield piece

        return run

    return deco
