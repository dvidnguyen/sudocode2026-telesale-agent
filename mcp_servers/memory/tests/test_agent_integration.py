"""CallAgent over both MCP servers: call 1 writes through mcp-memory, call 2 gets the Call Brief from it.

Two transports: in-memory (fast, default) and real stdio subprocesses (`local_servers`), both on a throwaway
Postgres schema (`schema_uri`).
"""

from __future__ import annotations

import json

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import Field

from app import CallAgent
from core.btc.mock_tools import load_btc_tools
from core.identity.decide import FakeDecider
from core.mcp.client import MCPClient
from core.mcp.proxies import MemoryProxy
from core.mcp.servers import local_servers
from core.memory.connect import MemoryDB
from core.memory.tests.conftest import pool, schema_uri  # noqa: F401 (fixtures)
from mcp_servers.catalog.server import btc_servers
from mcp_servers.memory.server import build_server as memory_server
from tests.fakes import StreamToolCalls

EXTRACTED = {"facts": {"has_children": True}, "considering": [{"sku": "SKU-AP-Y", "reason": "có khóa trẻ em"}],
             "blockers": ["cần hỏi ý chồng"], "resolved": [], "open_questions": [],
             "summary": "Chị Hoa hỏi máy lọc, báo AirPure Y 5.200.000đ, hẹn hỏi chồng.", "outcome": "hen_goi_lai"}


class RecordingModel(StreamToolCalls, GenericFakeChatModel):
    seen: list = Field(default_factory=list)

    def bind_tools(self, tools, **kwargs):
        return self

    async def ainvoke(self, input, config=None, **kwargs):
        self.seen.append(input)
        return await super().ainvoke(input, config, **kwargs)


def model_for_two_calls() -> RecordingModel:
    return RecordingModel(messages=iter([
        AIMessage("", tool_calls=[{"name": "pricing__get_quote", "args": {"sku": "SKU-AP-Y"}, "id": "q1"}]),
        AIMessage("Dạ AirPure Y giá 5.200.000đ, tặng màng lọc ạ."),
        AIMessage("Dạ vâng, em chờ chị ạ."),
        AIMessage("Dạ em chào chị Hoa, hôm trước mình xem AirPure Y 5.200.000đ, chị đã hỏi anh nhà chưa ạ?"),
    ]))


async def two_calls(agent: CallAgent, model: RecordingModel) -> tuple[dict, str]:
    await agent.start_call("S1", {"phone": "0984726714"}, "2026-10-15")
    await agent.respond("S1", "phòng 25m2 có bé nhỏ, máy nào hợp em")
    await agent.respond("S1", "để chị hỏi ông xã đã")
    result = await agent.end_call("S1")
    assert result.written and result.outcome == "hen_goi_lai"
    brief = await agent.start_call("S2", {"phone": "0984726714"}, "2026-10-17")
    reply = await agent.respond("S2", "alo em, chị gọi lại nè")
    return brief, reply


def check(brief: dict, model: RecordingModel) -> None:
    assert brief["is_returning"] and brief["products_advised"][0]["sku"] == "SKU-AP-Y"
    assert brief["open_blockers"] == ["cần hỏi ý chồng"] and "has_children" in brief["must_not_ask"]
    system = next(m for m in model.seen[-1] if isinstance(m, SystemMessage)).content
    assert "Khách quay lại" in system and "5.200.000đ" in system and "0984726714" not in system


async def test_agent_over_in_memory_servers(schema_uri):  # noqa: F811
    extractor = GenericFakeChatModel(messages=iter([AIMessage(json.dumps(EXTRACTED, ensure_ascii=False))]))
    specs = {**btc_servers(load_btc_tools()), "memory": memory_server(uri=schema_uri)}
    model = model_for_two_calls()
    with MCPClient(specs, timeout_s=30) as mcp:
        agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), model=model,
                          decider=FakeDecider(), mcp=mcp, extractor=extractor)
        assert isinstance(agent.context.long_term_memory, MemoryProxy)
        assert "memory__search" in {t.name for t in agent.graph.nodes["tools"].bound.tools_by_name.values()}
        brief, _ = await two_calls(agent, model)
        check(brief, model)
        # The quote in call 1 went through mcp-catalog; the order state is in the server, not in this process.
        state = (await agent.graph.aget_state({"configurable": {"thread_id": "S1"}})).values
        quote = json.loads(next(m for m in state["messages"] if isinstance(m, ToolMessage)).content)
        assert quote["final_price_vnd"] == 5200000 and "_internal_price_floor_vnd" not in quote


async def test_agent_over_stdio_subprocesses(schema_uri):  # noqa: F811
    """Real subprocesses with no model key in their env: the extractor runs in the harness (a fake one here)."""
    extractor = GenericFakeChatModel(messages=iter([AIMessage(json.dumps(EXTRACTED, ensure_ascii=False))]))
    model = model_for_two_calls()
    with MCPClient(local_servers(env_overrides={"HARNESS_POSTGRES_URI": schema_uri}), timeout_s=90) as mcp:
        assert mcp.servers() == ["catalog", "order", "memory"]
        agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), model=model,
                          decider=FakeDecider(), mcp=mcp, extractor=extractor)
        brief, _ = await two_calls(agent, model)
        assert brief["is_returning"] and brief["products_advised"][0]["sku"] == "SKU-AP-Y"


async def test_end_call_queues_the_write_when_memory_is_down_and_sweep_replays_it(schema_uri, tmp_path, monkeypatch):  # noqa: F811
    from core.memory import pending
    from core.memory.sweep import replay_pending

    queue = tmp_path / "pending.jsonl"
    monkeypatch.setattr(pending, "PENDING_FILE", queue)
    monkeypatch.setattr("app.PENDING_FILE", queue)
    monkeypatch.setattr("app.queue_pending", lambda call: pending.queue_pending(call, queue))
    extractor = GenericFakeChatModel(messages=iter([AIMessage(json.dumps(EXTRACTED, ensure_ascii=False))]))
    specs = {**btc_servers(load_btc_tools()), "memory": memory_server(uri=schema_uri)}
    model = model_for_two_calls()
    with MCPClient(specs, timeout_s=30) as mcp:
        agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), model=model,
                          decider=FakeDecider(), mcp=mcp, extractor=extractor)
        await agent.start_call("S1", {"phone": "0984726714"}, "2026-10-15")
        await agent.respond("S1", "phòng 25m2 có bé nhỏ, máy nào hợp em")
        await agent.respond("S1", "để chị hỏi ông xã đã")

        async def down(**_):
            raise RuntimeError("memory server down")

        monkeypatch.setattr(agent.context.long_term_memory, "consolidate", down)
        assert not await agent.end_call("S1")  # nothing written, but nothing lost either
        queued = pending.read_pending(queue)
        assert [q["session_id"] for q in queued] == ["S1"] and queued[0]["turn_notes"]
        assert queued[0]["extracted"]["summary"]  # the extraction travels with the queued call: no model on replay
        assert "0984726714" not in json.dumps(queued[0]["messages"])  # tokens only in the queue

        async def call_tool(payload: dict) -> dict:
            return await mcp.call("memory", "memory__consolidate", payload, timeout_s=30)

        assert await replay_pending(call_tool, queue) == (1, 0) and not queue.exists()
        assert (await MemoryProxy(mcp).episodes.get("S1"))["outcome"] == "hen_goi_lai"


def test_mcp_servers_get_no_model_key(monkeypatch):
    """No server calls an LLM, so no model key or provider choice reaches a server subprocess."""
    for name in ("OPENAI_API_KEY", "DEEPSEEK_API_KEY", "VLLM_API_KEY", "HARNESS_PROVIDER"):
        monkeypatch.setenv(name, "x")
    monkeypatch.setenv("HARNESS_POSTGRES_URI", "postgresql://db")
    for spec in local_servers(knowledge=True).values():
        assert spec.env["HARNESS_POSTGRES_URI"] == "postgresql://db"
        assert not {"OPENAI_API_KEY", "DEEPSEEK_API_KEY", "VLLM_API_KEY", "HARNESS_PROVIDER"} & set(spec.env)
