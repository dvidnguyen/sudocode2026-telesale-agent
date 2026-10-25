"""Behavioral regressions for the LangGraph + create_agent architecture."""

import asyncio
import json

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from AgentHarness.apps.bootstrap import create_service
from AgentHarness.contracts.models import ChatRequest
from AgentHarness.guardrails import check_output
from AgentHarness.llm.fake import FakeLLM


def req(text="Giá SKU-AP-X?", session="s1", **kwargs):
    return ChatRequest(
        session_id=session, channel_identity="0984726714", text=text, **kwargs
    )


class CapturingLLM(FakeLLM):
    def __init__(self, responses=None):
        super().__init__(responses)
        self.inputs = []

    async def reply(self, messages, tools):
        self.inputs.append(list(messages))
        return await super().reply(messages, tools)


@pytest.mark.asyncio
async def test_third_tool_round_can_still_produce_final_answer(tmp_path):
    llm = FakeLLM(
        [
            FakeLLM.tool("inventory__check", {"sku": "SKU-AP-X"}),
            FakeLLM.tool("inventory__check", {"sku": "SKU-AP-X"}),
            FakeLLM.tool("pricing__get_quote", {"sku": "SKU-AP-X"}),
            AIMessage(content="Giá SKU-AP-X là 4.890.000 đồng."),
        ]
    )
    async with create_service(llm=llm, output_dir=tmp_path) as service:
        result = await service.chat(req())
        assert result.status == "ok" and "4.890.000" in result.answer
        diag = json.loads((tmp_path / "diagnostics.jsonl").read_text(encoding="utf-8"))
        assert diag["tool_rounds"] == 3 and diag["model_calls"] == 4
        assert not diag["errors"]


@pytest.mark.asyncio
async def test_checkpoint_is_only_conversation_owner_and_contains_approved_answers(
    tmp_path,
):
    llm = CapturingLLM(
        [
            AIMessage(content="Giá 1.000.000 đồng."),
            AIMessage(content="Em cần kiểm tra giá trước khi báo chị."),
            AIMessage(content="Em vẫn nhớ yêu cầu trong phiên này."),
        ]
    )
    async with create_service(llm=llm, output_dir=tmp_path) as service:
        first = await service.chat(
            req("Phòng 25m2, ngân sách 5tr.", config="baseline_no_memory")
        )
        await service.chat(req("Tiếp tục nhé", config="baseline_no_memory"))
        state = await service.graph.aget_state({"configurable": {"thread_id": "s1"}})
        messages = state.values["messages"]
        assert len(messages) == 4
        assert [m.type for m in messages] == ["human", "ai", "human", "ai"]
        assert not hasattr(service.sessions["s1"], "messages")
        assert first.answer in str(llm.inputs[-1])
        assert "5000000" in str(llm.inputs[-1])
        assert "1.000.000" not in str(messages)
        assert "1.000.000" not in str(llm.inputs[-1])


@pytest.mark.asyncio
async def test_returning_customer_answer_continues_known_product(tmp_path):
    async with create_service(llm=FakeLLM(), output_dir=tmp_path) as service:
        await service.chat(
            ChatRequest(
                session_id="fb",
                channel="chat_fanpage",
                channel_identity="fb.hoa.479",
                text="Phòng 25m2, ngân sách 5tr. Giá SKU-AP-X?",
            )
        )
        await service.end_session("fb")
        result = await service.chat(
            req(
                "Chị gọi lại về máy hôm trước.",
                session="phone",
                call_date="2026-10-17",
                call="call_2",
            )
        )
        assert result.call_brief["is_returning"]
        assert "SKU-AP-X" in result.answer
        assert "sản phẩm nào" not in result.answer
        assert result.status == "ok"


@pytest.mark.asyncio
async def test_hidden_tool_runtime_and_trusted_identity_date(tmp_path):
    llm = FakeLLM(
        [
            FakeLLM.tool(
                "pricing__get_quote",
                {
                    "sku": "SKU-AP-X",
                    "on": "2000-01-01",
                    "customer_phone": "0900000000",
                },
            ),
            AIMessage(content="Giá 4.890.000 đồng."),
        ]
    )
    async with create_service(llm=llm, output_dir=tmp_path) as service:
        for tool in service.llm_tools:
            assert not (
                {"runtime", "on", "customer_phone", "phone", "fb_id", "zalo_id"}
                & tool.args_schema.get("properties", {}).keys()
            )
        result = await service.chat(req())
        assert result.status == "ok"
        trace = json.loads((tmp_path / "trace.jsonl").read_text(encoding="utf-8"))
        call = trace["tool_calls"][0]
        assert call["args"]["on"] == "2026-10-15"
        assert "0900000000" not in str(trace)


@pytest.mark.asyncio
async def test_restricted_rag_text_never_reaches_model(tmp_path):
    llm = CapturingLLM(
        [
            FakeLLM.tool("rag__retrieve", {"query": "policy"}),
            AIMessage(content="Em chưa có nguồn để xác nhận."),
        ]
    )
    async with create_service(llm=llm, output_dir=tmp_path) as service:

        async def retrieve(query, on):
            return {
                "chunks": [
                    {
                        "chunk_id": "r",
                        "text": "RESTRICTED_SENTINEL",
                        "restricted": True,
                        "source": "fixture",
                        "version": "1",
                        "valid_from": "2026-01-01",
                    },
                    {
                        "chunk_id": "e",
                        "text": "EXPIRED_SENTINEL",
                        "outdated": True,
                        "source": "fixture",
                        "version": "1",
                        "valid_from": "2026-01-01",
                    },
                ],
                "abstained": False,
            }

        service.rag.retrieve = retrieve
        result = await service.chat(req("Chính sách?"))
        assert result.status == "ok"
        assert "RESTRICTED_SENTINEL" not in str(llm.inputs[-1])
        assert "EXPIRED_SENTINEL" not in str(llm.inputs[-1])


@pytest.mark.asyncio
async def test_memory_failure_is_visible_and_fallback_still_has_history_and_trace(
    tmp_path,
):
    async with create_service(llm=FakeLLM(), output_dir=tmp_path) as service:

        async def broken(*args, **kwargs):
            return {"error": "unavailable"}

        service.memory.write = broken
        result = await service.chat(req())
        assert result.status == "fallback"
        diag = json.loads((tmp_path / "diagnostics.jsonl").read_text(encoding="utf-8"))
        assert any("memory_write_failed" in error for error in diag["errors"])
        state = await service.graph.aget_state({"configurable": {"thread_id": "s1"}})
        assert state.values["messages"][-1].content == result.answer
        assert (tmp_path / "trace.jsonl").exists()


def test_guardrail_refusal_and_product_binding():
    quote = [
        {
            "name": "pricing.get_quote",
            "args": {"sku": "SKU-AP-X"},
            "result": {"sku": "SKU-AP-X", "final_price_vnd": 4890000},
        }
    ]
    assert check_output("Em không thể cung cấp giá nhập.", quote, {}).action == "pass"
    assert check_output("SKU-AP-Y giá 4.890.000 đồng.", quote, {}).action == "rewrite"
    assert check_output("SKU-AP-X giá 4.890.000 đồng.", quote, {}).action == "pass"
    assert (
        check_output(
            "Em không thể cung cấp giá nhập. Giá nhập 2.000.000 đồng.", quote, {}
        ).action
        == "rewrite"
    )


@pytest.mark.asyncio
async def test_native_langchain_provider_and_create_agent_tool_loop(
    monkeypatch, tmp_path
):
    """Exercise the real ChatOpenAI stack using HTTP fixtures, not FakeLLM."""
    import httpx
    from langchain_openai import ChatOpenAI

    from AgentHarness.llm import openai_compatible

    monkeypatch.setenv("HARNESS_OPENAI_API_KEY", "offline-key")
    monkeypatch.setenv("HARNESS_OPENAI_BASE_URL", "https://fixture.test/v1")
    captured = []

    def handle(request):
        body = json.loads(request.content)
        captured.append(body)
        assert body["stream"] is True
        assert "runtime" not in json.dumps(body.get("tools", []))
        if any(msg["role"] == "tool" for msg in body["messages"]):
            delta = {"role": "assistant", "content": "Giá SKU-AP-X là 4.890.000 đồng."}
            finish = "stop"
        else:
            delta = {
                "role": "assistant",
                "tool_calls": [
                    {
                        "index": 0,
                        "id": "quote-call",
                        "type": "function",
                        "function": {
                            "name": "pricing__get_quote",
                            "arguments": '{"sku":"SKU-AP-X"}',
                        },
                    }
                ],
            }
            finish = "tool_calls"
        data = [
            {
                "id": "fixture-response",
                "object": "chat.completion.chunk",
                "created": 1,
                "model": "fixture-model",
                "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
            },
            {
                "id": "fixture-response",
                "object": "chat.completion.chunk",
                "created": 1,
                "model": "fixture-model",
                "choices": [{"index": 0, "delta": {}, "finish_reason": finish}],
            },
        ]
        stream = (
            "".join("data: " + json.dumps(chunk) + "\n\n" for chunk in data)
            + "data: [DONE]\n\n"
        )
        return httpx.Response(
            200, headers={"content-type": "text/event-stream"}, content=stream
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        monkeypatch.setattr(
            openai_compatible,
            "ChatOpenAI",
            lambda **kwargs: ChatOpenAI(http_async_client=client, **kwargs),
        )
        async with create_service(
            llm=openai_compatible.OpenAICompatibleLLM(), output_dir=tmp_path
        ) as service:
            result = await service.chat(req())
            assert result.status == "ok" and "4.890.000" in result.answer
            assert len(captured) == 2
            assert {"model", "tools"} <= set(service.deps.agent.get_graph().nodes)
            diag = json.loads(
                (tmp_path / "diagnostics.jsonl").read_text(encoding="utf-8")
            )
            assert diag["provider_first_token_ms"] is not None


@pytest.mark.asyncio
async def test_parallel_duplicate_order_calls_execute_once(tmp_path):
    args = {
        "sku": "SKU-AP-X",
        "qty": 1,
        "price_vnd": 4890000,
        "address": "[PII_1]",
        "payment": "COD",
    }
    duplicate = AIMessage(
        content="",
        tool_calls=[
            {"id": "order-a", "name": "order__create", "args": args},
            {"id": "order-b", "name": "order__create", "args": args},
        ],
    )
    llm = FakeLLM(
        [
            FakeLLM.tool("pricing__get_quote", {"sku": "SKU-AP-X"}),
            FakeLLM.tool("order__create", args),
            AIMessage(content="Xin xác nhận đơn."),
            duplicate,
            AIMessage(content="Đơn đã tạo thành công."),
        ]
    )
    async with create_service(llm=llm, output_dir=tmp_path) as service:
        first = await service.chat(req("Mua máy; địa chỉ 12 Nguyen Trai Ha Noi"))
        assert "xác nhận đơn" in first.answer
        second = await service.chat(req("Đồng ý"))
        orders = await service.tools.call(
            "order.status", {"customer_phone": "0984726714"}
        )
        assert len(orders["orders"]) == 1
        assert "Đơn đã tạo" in second.answer


@pytest.mark.asyncio
async def test_timeout_after_order_preserves_result_and_does_not_replay(tmp_path):
    class SlowAfterOrder(FakeLLM):
        async def reply(self, messages, tools):
            if isinstance(messages[-1], ToolMessage) and json.loads(
                messages[-1].content
            ).get("order_id"):
                await asyncio.sleep(1)
            return await super().reply(messages, tools)

    args = {
        "sku": "SKU-AP-X",
        "qty": 1,
        "price_vnd": 4890000,
        "address": "[PII_1]",
        "payment": "COD",
    }
    llm = SlowAfterOrder(
        [
            FakeLLM.tool("pricing__get_quote", {"sku": "SKU-AP-X"}),
            FakeLLM.tool("order__create", args),
            AIMessage(content="Xin xác nhận đơn."),
            FakeLLM.tool("order__create", args),
        ]
    )
    async with create_service(llm=llm, deadline=0.15, output_dir=tmp_path) as service:
        await service.chat(req("Mua máy; địa chỉ 12 Nguyen Trai Ha Noi"))
        confirmed = req("Đồng ý", request_id="confirmed-timeout")
        answer = await service.chat(confirmed)
        assert answer.status == "fallback"
        assert await service.chat(confirmed) == answer
        orders = await service.tools.call(
            "order.status", {"customer_phone": "0984726714"}
        )
        assert len(orders["orders"]) == 1
        trace = [
            json.loads(line)
            for line in (tmp_path / "trace.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
        ]
        assert len(trace) == 2
        assert any(
            call["name"] == "order.create" and call["result"].get("order_id")
            for call in trace[-1]["tool_calls"]
        )


@pytest.mark.asyncio
async def test_route_policy_blocks_unoffered_mutation_even_if_model_requests_it(
    tmp_path,
):
    llm = FakeLLM(
        [
            FakeLLM.tool("order__create", {"sku": "SKU-AP-X"}),
            AIMessage(content="Em cần chị xác nhận yêu cầu trước."),
        ]
    )
    async with create_service(llm=llm, output_dir=tmp_path) as service:
        await service.chat(req("Giá SKU-AP-X?"))
        trace = json.loads((tmp_path / "trace.jsonl").read_text(encoding="utf-8"))
        assert trace["tool_calls"][0]["result"]["error"] == "tool_not_allowed_for_route"
        assert not (
            await service.tools.call("order.status", {"customer_phone": "0984726714"})
        )["orders"]


@pytest.mark.asyncio
async def test_pii_repair_failure_uses_verdict_instead_of_magic_text(tmp_path):
    llm = FakeLLM(
        [
            AIMessage(content="Số điện thoại 0984726714."),
            AIMessage(content="Số điện thoại 0984726714."),
        ]
    )
    async with create_service(llm=llm, output_dir=tmp_path) as service:
        result = await service.chat(req("Chào"))
        assert result.status == "fallback"
        diagnostic = json.loads(
            (tmp_path / "diagnostics.jsonl").read_text(encoding="utf-8")
        )
        assert len(diagnostic["guardrails"]) == 2
        assert all(
            "pii_in_raw_draft" in verdict["reasons"]
            for verdict in diagnostic["guardrails"]
        )
        assert "restricted_or_impersonation" not in str(diagnostic["guardrails"])
