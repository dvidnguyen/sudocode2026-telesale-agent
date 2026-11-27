"""`mcp-memory`: the customer's long-term memory as one MCP server (the exam's mandatory server).

Wraps `core/memory` (profile facts, episodes, events, data deletion, end-of-call consolidation) over one
Postgres pool opened in the server lifespan. Logic stays in `core/memory`; this file only exposes it.

Read tools (`readOnlyHint`): profile, profile_history, episodes, episode, events, open_items, timeline,
forgotten_on, search. Write tools: consolidate, forget. Every write is logged (`memory.write` logger →
stderr, plus `MCP_MEMORY_WRITE_LOG` file when set). The harness binds only `memory__search` to the LLM.

Messages for `consolidate` travel as LangChain message dicts (`messages_to_dict` on the harness side).
`address_map` = `{"[ADDRESS_1]": "12 ngõ 38 ..."}` so the real address is stored while every text keeps
the token. `extracted` = the end-of-call extraction the harness already ran with its `extractor` model
(`core.memory.consolidate.extract_call`): this server calls no LLM and needs no model key.

Run: `python -m mcp_servers.memory.server` (stdio; needs HARNESS_POSTGRES_URI).
"""

from __future__ import annotations

import json
import logging
import sys
import os
import time
import unicodedata
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import datetime, timezone

from langchain_core.messages import messages_from_dict
from mcp.server.fastmcp import Context, FastMCP
from mcp.types import ToolAnnotations

from core.memory import LongTermMemory
from core.memory.brief import precomputed_brief, read_memory
from core.memory.consolidate import consolidate, extracted_from_dict
from core.memory.db import init_schema, open_pool

logging.basicConfig(level=logging.WARNING)
write_log = logging.getLogger("memory.write")
write_log.setLevel(logging.INFO)
READ = ToolAnnotations(readOnlyHint=True, idempotentHint=True)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True)
DELETE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True)


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text if unicodedata.category(c) != "Mn").lower()


def _log_write(tool: str, **fields) -> None:
    record = {"tool": tool, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **fields}
    write_log.info(json.dumps(record, ensure_ascii=False))
    path = os.environ.get("MCP_MEMORY_WRITE_LOG")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def build_server(memory: LongTermMemory | None = None, uri: str | None = None) -> FastMCP:
    """FastMCP app. `memory` given → used as is (tests); else the lifespan opens a pool on `uri` /
    `HARNESS_POSTGRES_URI`."""
    state: dict = {"memory": memory}

    @asynccontextmanager
    async def lifespan(_server: FastMCP) -> AsyncIterator[dict]:
        if state["memory"] is not None:
            yield state
            return
        async with open_pool(uri=uri) as pool:
            await init_schema(pool)
            state["memory"] = LongTermMemory(pool)
            try:
                yield state
            finally:
                state["memory"] = None

    mcp = FastMCP("mcp-memory", instructions="Customer long-term memory: profile facts, past calls, events.",
                  lifespan=lifespan)

    def mem(ctx: Context) -> LongTermMemory:
        return ctx.request_context.lifespan_context["memory"]

    # --- read -----------------------------------------------------------------------------------
    @mcp.tool(name="memory__profile", annotations=READ)
    async def profile(customer_id: str, on: str, ctx: Context) -> dict:
        """Fact bền vững của khách còn hiệu lực tại ngày `on` (kèm `stale` khi quá TTL)."""
        return {"facts": await mem(ctx).profile.current(customer_id, on)}

    @mcp.tool(name="memory__profile_history", annotations=READ)
    async def profile_history(customer_id: str, key: str, ctx: Context) -> dict:
        """Mọi giá trị từng ghi của một fact, cũ → mới (giá trị bị thay có `superseded_by`)."""
        return {"history": await mem(ctx).profile.history(customer_id, key)}

    @mcp.tool(name="memory__episodes", annotations=READ)
    async def episodes(customer_id: str, ctx: Context, limit: int = 3) -> dict:
        """Các cuộc gọi gần nhất của khách (summary, outcome, kênh, ngày)."""
        return {"episodes": await mem(ctx).episodes.recent(customer_id, limit)}

    @mcp.tool(name="memory__episode", annotations=READ)
    async def episode(session_id: str, ctx: Context) -> dict:
        """Một cuộc gọi theo session_id, `episode: null` nếu chưa ghi."""
        return {"episode": await mem(ctx).episodes.get(session_id)}

    @mcp.tool(name="memory__events", annotations=READ)
    async def events(customer_id: str, ctx: Context, types: list[str] | None = None) -> dict:
        """Sự kiện của khách (sản phẩm đã tư vấn, giá đã báo, đơn, lịch gọi...), cũ → mới."""
        return {"events": await mem(ctx).episodes.events(customer_id, tuple(types or ()))}

    @mcp.tool(name="memory__open_items", annotations=READ)
    async def open_items(customer_id: str, ctx: Context) -> dict:
        """Rào cản và câu hỏi còn mở (chưa được cuộc sau giải quyết)."""
        return {"items": await mem(ctx).episodes.open_items(customer_id)}

    @mcp.tool(name="memory__timeline", annotations=READ)
    async def timeline(session_id: str, ctx: Context) -> dict:
        """Dòng thời gian một cuộc gọi: sự kiện theo lượt."""
        return {"events": await mem(ctx).episodes.session_events(session_id)}

    @mcp.tool(name="memory__forgotten_on", annotations=READ)
    async def forgotten_on(customer_id: str, ctx: Context) -> dict:
        """Ngày khách yêu cầu xóa dữ liệu (QT-06), `date: null` nếu chưa."""
        return {"date": await mem(ctx).forgotten_on(customer_id)}

    @mcp.tool(name="memory__new_customer", annotations=READ)
    async def new_customer(phone: str, ctx: Context) -> dict:
        """Mã tạm của khách chưa có trong CRM đã từng gọi từ số này, `customer_id: null` nếu chưa."""
        return {"customer_id": await mem(ctx).new_customer_id(phone)}

    @mcp.tool(name="memory__brief", annotations=READ)
    async def brief(customer_id: str, on: str, ctx: Context, name: str | None = None,
                    honorific: str | None = None) -> dict:
        """Call Brief tính sẵn từ bộ nhớ (phần `precomputed_parts`): cuộc trước, fact, sản phẩm đã báo giá,
        rào cản, must_not_ask. Không có giá / tồn kho hôm nay (`freshness_checked: false`): harness kiểm tra
        thêm bằng catalog; UI / client khác dùng thẳng."""
        started = time.perf_counter()
        data = await read_memory(mem(ctx), customer_id, on)
        return precomputed_brief(data, customer_id, on, name=name, honorific=honorific, started=started)

    @mcp.tool(name="memory__search", annotations=READ)
    async def search(customer_id: str, query: str, ctx: Context, limit: int = 5) -> dict:
        """Tìm trong lịch sử của khách (tóm tắt cuộc gọi, sự kiện) theo từ khóa; cho agent tra khi cần."""
        words = [w for w in _fold(query).split() if len(w) >= 2]
        hits = []
        for e in await mem(ctx).episodes.recent(customer_id, 50):
            text = f"{e.get('summary') or ''} {e.get('outcome') or ''}"
            score = sum(w in _fold(text) for w in words)
            if score:
                hits.append({"score": score, "kind": "episode", "session_id": e["session_id"], "date": e["call_date"],
                             "text": text.strip()})
        for ev in await mem(ctx).episodes.events(customer_id):
            text = json.dumps(ev["payload"], ensure_ascii=False)
            score = sum(w in _fold(text) for w in words)
            if score:
                hits.append({"score": score, "kind": ev["type"], "session_id": ev["session_id"], "date": ev["call_date"],
                             "text": text})
        hits.sort(key=lambda h: (-h["score"], h["date"]))
        return {"hits": hits[:limit]}

    # --- write ----------------------------------------------------------------------------------
    @mcp.tool(name="memory__consolidate", annotations=WRITE)
    async def consolidate_tool(
        session_id: str, customer: dict, channel: str, on: str, messages: list[dict], ctx: Context,
        turn_notes: dict | None = None, address_map: dict | None = None, extracted: dict | None = None,
    ) -> dict:
        """Ghi một cuộc gọi vào bộ nhớ (events, facts, summary) → ConsolidateResult; falsy khi bỏ qua.
        `extracted`: kết quả trích cuối cuộc harness đã chạy; thiếu thì episode để mở cho sweep."""
        result = await consolidate(
            mem(ctx), session_id=session_id, customer=customer, channel=channel, on=on,
            messages=messages_from_dict(messages), turn_notes=turn_notes, vault=address_map,
            extracted=extracted_from_dict(extracted),
        )
        _log_write("memory__consolidate", session_id=session_id, customer_id=customer.get("customer_id"),
                   written=result.written, deleted=result.deleted, writes=len(result.writes))
        return asdict(result)

    @mcp.tool(name="memory__forget", annotations=DELETE)
    async def forget(customer_id: str, on: str, ctx: Context, key: str | None = None) -> dict:
        """Xóa một thông tin (`key`) hoặc toàn bộ profile và lịch sử cuộc gọi của khách (QT-06), ghi ngày yêu cầu
        khi xóa toàn bộ."""
        deleted = await mem(ctx).forget(customer_id, on, key)
        _log_write("memory__forget", customer_id=customer_id, on=on, key=key, deleted=deleted)
        return {"ok": True, "deleted": deleted}

    @mcp.tool(name="memory__reset", annotations=DELETE)
    async def reset(customer_ids: list[str], ctx: Context, phone: str | None = None) -> dict:
        """Reset khi test: xóa profile, lịch sử cuộc gọi và cả yêu cầu xóa (QT-06) của các khách, để khách CRM nạp
        lại seed BTC; có `phone` thì bỏ luôn mapping số mới → khách gọi lần đầu."""
        deleted = await mem(ctx).reset(customer_ids, phone=phone)
        _log_write("memory__reset", customer_ids=customer_ids, phone=phone, **deleted)
        return {"ok": True, **deleted}

    return mcp


mcp = build_server()

if __name__ == "__main__":
    if sys.platform == "win32":
        import asyncio
        import selectors

        # FastMCP's subprocess needs a psycopg-compatible loop without changing the client's loop policy.
        with asyncio.Runner(loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector())) as runner:
            runner.run(mcp.run_stdio_async())
    else:
        mcp.run("stdio")

