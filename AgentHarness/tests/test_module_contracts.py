"""Public module contracts, framework state updates and integration regressions."""

import asyncio
import json
from datetime import date
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage, AIMessageChunk
from pydantic import ValidationError

from AgentHarness import ChatRequest, create_service
from AgentHarness.graph.nodes.generate_answer import FirstTokenTiming
from AgentHarness.llm.fake import FakeLLM
from AgentHarness.memory.mock import MockMemory
from AgentHarness.memory.models import MemoryResult, MemoryWrite
from AgentHarness.rag.mock import MockRag
from AgentHarness.rag.models import RetrievedChunk, RetrieveResult


@pytest.mark.asyncio
async def test_memory_uses_event_order_across_interleaved_sessions():
    memory = MockMemory()
    for session, value in (("a", 5), ("b", 6), ("a", 7)):
        await memory.write(
            "c", session, [{"key": "budget", "value": value, "op": "set"}], []
        )
    result = MemoryResult.model_validate(await memory.read("c", "next"))
    assert result.facts["budget"].value == 7
    assert result.facts["budget"].source_session_id == "a"
    assert result.facts["budget"].event_id
    assert len(result.sessions) == 2


@pytest.mark.asyncio
async def test_memory_retry_is_idempotent_and_event_ids_cannot_change_payload():
    memory = MockMemory()
    event = {"event_id": "event-1", "key": "budget", "value": 5, "op": "set"}
    assert (await memory.write("c", "s", [event], []))["count"] == 1
    assert (await memory.write("c", "s", [event], []))["count"] == 0
    assert (await memory.write("c", "s", [{**event, "value": 9}], []))[
        "error"
    ] == "event_id_conflict"
    assert (await memory.read("c", "s"))["facts"]["budget"]["value"] == 5
    await memory.write("c", "s", [{"key": "budget", "op": "delete"}], [])
    assert not (await memory.read("c", "s"))["facts"]


@pytest.mark.asyncio
async def test_memory_validates_before_mutating_records():
    memory = MockMemory()
    with pytest.raises(ValueError, match="identity mismatch"):
        await memory.write(
            "c", "s", [{"key": "x", "op": "set", "customer_id": "another"}], []
        )
    with pytest.raises(ValidationError):
        await memory.write("c", "s", [{"key": "x", "op": "invalid"}], [])
    with pytest.raises(ValidationError):
        await memory.write(
            "c", "s", [{"key": "x", "op": "set"}], [], {"on": "bad-date"}
        )
    assert not (await memory.read("c", "s"))["sessions"]


def test_memory_contract_preserves_provenance_roundtrip():
    event = {
        "key": "address",
        "value": "[PII_1]",
        "op": "set",
        "source": "call_1#turn1",
        "customer_id": "c",
        "source_session_id": "s",
        "on": "2026-10-15",
    }
    assert (
        MemoryWrite.model_validate(event).model_dump(mode="json")["source_session_id"]
        == "s"
    )


@pytest.mark.asyncio
async def test_rag_respects_effective_dates_and_marks_fixture_sources():
    rag = MockRag()
    before = RetrieveResult.model_validate(await rag.retrieve("đổi size", "2026-09-01"))
    assert before.abstained and not before.chunks
    current = RetrieveResult.model_validate(
        await rag.retrieve("đổi size", "2026-10-15")
    )
    assert not current.abstained
    assert all(chunk.usable_on(date(2026, 10, 15)) for chunk in current.chunks)
    assert all(chunk.source.startswith("fixture://") for chunk in current.chunks)
    for query in ("giá nhập", "chính sách cũ", "unmatched-query"):
        result = RetrieveResult.model_validate(await rag.retrieve(query, "2026-10-15"))
        assert result.abstained and not result.usable(date(2026, 10, 15)).chunks


def test_rag_contract_rejects_missing_source_and_honors_abstention():
    with pytest.raises(ValidationError):
        RetrieveResult.model_validate(
            {"chunks": [{"text": "unsupported"}], "abstained": False}
        )
    result = RetrieveResult.model_validate(
        {
            "chunks": [
                {
                    "chunk_id": "x",
                    "text": "not confident",
                    "source": "fixture",
                    "version": "1",
                    "valid_from": "2026-01-01",
                }
            ],
            "abstained": True,
        }
    )
    assert not result.usable(date(2026, 10, 15)).chunks


def test_rag_contract_rejects_invalid_effective_range():
    with pytest.raises(ValidationError):
        RetrievedChunk(
            chunk_id="x",
            text="text",
            source="fixture",
            version="1",
            valid_from="2026-10-01",
            valid_to="2026-09-01",
        )


def test_provider_first_token_includes_tool_call_chunks():
    ctx = SimpleNamespace(provider_first_token_ms=None)
    callback = FirstTokenTiming(ctx)
    callback.on_llm_new_token(
        "",
        chunk=AIMessageChunk(
            content="",
            tool_call_chunks=[
                {"name": "pricing__get_quote", "args": '{"sku":', "id": "c", "index": 0}
            ],
        ),
    )
    assert ctx.provider_first_token_ms is not None


@pytest.mark.asyncio
async def test_invalid_memory_write_receipt_fails_safely(tmp_path):
    memory = MockMemory()

    async def invalid_write(*args, **kwargs):
        return {"count": 1}

    memory.write = invalid_write
    async with create_service(
        llm=FakeLLM(), memory=memory, output_dir=tmp_path
    ) as service:
        response = await service.chat(
            ChatRequest(session_id="s", channel_identity="0984726714", text="Chào")
        )
        assert response.status == "fallback"


@pytest.mark.asyncio
async def test_failed_memory_end_does_not_close_session(tmp_path):
    memory = MockMemory()
    async with create_service(
        llm=FakeLLM(), memory=memory, output_dir=tmp_path
    ) as service:
        await service.chat(
            ChatRequest(session_id="s", channel_identity="0984726714", text="Chào")
        )

        async def failed_end(session_id):
            return {"error": "unavailable"}

        memory.end_session = failed_end
        assert (await service.end_session("s"))["error"] == "unavailable"
        assert "s" not in service.closed_sessions


@pytest.mark.asyncio
async def test_custom_modules_inject_without_editing_graph(tmp_path):
    memory, rag = MockMemory(), MockRag()
    async with create_service(
        llm=FakeLLM(), memory=memory, rag=rag, output_dir=tmp_path
    ) as service:
        assert service.memory is memory and service.rag is rag
        assert not hasattr(service.deps, "evidence")
        response = await service.chat(
            ChatRequest(
                session_id="s", channel_identity="0984726714", text="Giá SKU-AP-X?"
            )
        )
        assert response.status == "ok"
        state = (
            await service.graph.aget_state({"configurable": {"thread_id": "s"}})
        ).values
        assert state["model_calls"] == 2 and state["tool_rounds"] == 1
        assert len(state["tool_calls"]) == 1


@pytest.mark.asyncio
async def test_callback_opt_out_is_enforced_by_policy(tmp_path):
    llm = FakeLLM(
        [
            FakeLLM.tool("schedule__callback", {"callback_at": "2026-10-27T09:00"}),
            AIMessage(content="Em sẽ không liên hệ thêm."),
        ]
    )
    async with create_service(llm=llm, output_dir=tmp_path) as service:
        await service.chat(
            ChatRequest(
                session_id="s",
                channel_identity="0984726714",
                text="Đừng gọi lại ngày 2026-10-27 lúc 9 giờ nhé.",
            )
        )
        assert not service.tools.module._CALLBACKS


@pytest.mark.asyncio
async def test_shared_phone_does_not_grant_access_to_other_customers_order(tmp_path):
    llm = FakeLLM(
        [
            FakeLLM.tool("order__status", {}),
            FakeLLM.tool("order__update", {"order_id": "FOREIGN", "action": "return"}),
            AIMessage(content="Em chưa có đơn phù hợp để xử lý."),
        ]
    )
    async with create_service(llm=llm, output_dir=tmp_path) as service:
        selected = next(
            c for c in service.tools.module.CRM if c.get("shared_phone_with")
        )
        peer = next(
            c
            for c in service.tools.module.CRM
            if c["phone"] == selected["phone"]
            and c["customer_id"] != selected["customer_id"]
        )
        peer.setdefault("orders", []).append(
            {
                "order_id": "FOREIGN",
                "sku": "SKU-AP-X",
                "price_vnd": 4890000,
                "status": "delivered",
            }
        )
        await service.chat(
            ChatRequest(
                session_id="shared",
                channel_identity=selected["phone"],
                text="Tôi là " + selected["name"] + ". Tôi muốn trả hàng.",
            )
        )
        trace = json.loads((tmp_path / "trace.jsonl").read_text(encoding="utf-8"))
        calls = trace["tool_calls"]
        assert calls[0]["result"]["orders"] == []
        assert calls[1]["result"]["error"] == "order_not_owned"


@pytest.mark.asyncio
async def test_completed_tool_is_audited_when_batch_is_cancelled(
    tmp_path,
):
    calls = [
        {"name": "pricing__get_quote", "args": {"sku": "SKU-AP-X"}, "id": "a"},
        {"name": "inventory__check", "args": {"sku": "SKU-AP-X"}, "id": "b"},
    ]
    async with create_service(
        llm=FakeLLM([AIMessage(content="", tool_calls=calls)]),
        deadline=3,
        output_dir=tmp_path,
    ) as service:
        original = service.tools.call
        blocked = asyncio.Event()
        completed = []

        async def slow_inventory(name, args):
            is_batch_tool = name in {"inventory.check", "pricing.get_quote"}
            if is_batch_tool and completed:
                blocked.set()
                await asyncio.Event().wait()
            result = await original(name, args)
            if is_batch_tool:
                completed.append(name)
            return result

        service.tools.call = slow_inventory
        invoke = service.graph.ainvoke

        async def cancel_blocked_batch(*args, **kwargs):
            task = asyncio.create_task(invoke(*args, **kwargs))
            try:
                await blocked.wait()
            finally:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
            raise TimeoutError("Simulated deadline after first tool completed")

        service.graph.ainvoke = cancel_blocked_batch
        response = await service.chat(
            ChatRequest(
                session_id="s", channel_identity="0984726714", text="Giá SKU-AP-X?"
            )
        )
        assert response.status == "fallback"
        trace = json.loads((tmp_path / "trace.jsonl").read_text(encoding="utf-8"))
        assert len(completed) == 1
        assert any(call["name"] == completed[0] for call in trace["tool_calls"])
