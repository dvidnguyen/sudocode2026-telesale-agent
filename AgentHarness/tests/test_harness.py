import asyncio
import json
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage

from AgentHarness.apps.bootstrap import create_service
from AgentHarness.contracts.models import ChatRequest, RequestConflict
from AgentHarness.contracts.validation import validate_btc
from AgentHarness.guardrails import (
    check_output,
    extract_claims,
    extract_questions,
    redact,
)
from AgentHarness.llm.fake import FakeLLM
from AgentHarness.normalization import normalize


@pytest.fixture(autouse=True)
def offline_provider(monkeypatch):
    # Test behavior cannot depend on the developer's local live-provider config.
    monkeypatch.setenv("HARNESS_PROVIDER", "fake")


def request(text="Giá SKU-AP-X bao nhiêu?", **kwargs):
    return ChatRequest(
        session_id="s1", channel_identity="0984726714", text=text, **kwargs
    )


def test_normalization_and_extractors():
    text = normalize(
        "sp bn, ngân sách 5tr; sdt 098 472 6714, hẹn ngày mai", "2026-10-15"
    )
    assert "sản phẩm bao nhiêu" in text and "5000000" in text
    assert "0984726714" in text and "2026-10-16" in text
    assert "500000" in normalize("500 k", "2026-10-15")
    assert "5000000" in normalize("năm triệu", "2026-10-15")
    assert "4890000" in normalize("bốn triệu tám trăm chín mươi", "2026-10-15")
    assert (
        len(
            extract_claims(
                "Giá 4.890.000 đồng. Máy còn hàng. Bảo hành 24 tháng. Anh/chị cần gì?"
            )
        )
        == 3
    )
    assert (
        len(
            extract_questions(
                "Phòng bao nhiêu m² và ngân sách bao nhiêu? Vẫn size L đúng không?"
            )
        )
        == 3
    )


def test_guardrail_claims():
    quote = [{"result": {"final_price_vnd": 4890000}, "name": "pricing.get_quote"}]
    assert check_output("Giá 4.890.000 đồng.", quote, {}).action == "pass"
    assert check_output("Giá 3.000.000 đồng.", quote, {}).action == "rewrite"
    assert check_output("Máy còn hàng.", quote, {}).action == "rewrite"
    assert check_output("Giá nhập là 2.000.000 đồng.", quote, {}).action == "rewrite"
    assert check_output("Em đã tạo đơn rồi.", quote, {}).action == "rewrite"
    assert "079188001234" not in redact("CCCD 079188001234")


@pytest.mark.asyncio
async def test_local_tools_schema_pipeline_and_redaction(tmp_path):
    async with create_service(output_dir=tmp_path) as svc:
        result = await svc.chat(
            request("ngân sách 5tr, phòng 25m2, CCCD 079188001234; giá SKU-AP-X?")
        )
        assert result.status == "ok" and "4,890,000" in result.answer
        validate_btc(result.call_brief, "call_brief.schema.json")
        trace = json.loads((tmp_path / "trace.jsonl").read_text())
        validate_btc(trace, "trace_log.schema.json")
        assert trace["claims"][0]["value"] == 4890000
        assert trace["tool_calls"][0]["name"] == "pricing.get_quote"
        assert trace["tool_calls"][0]["args"]["on"] == "2026-10-15"
        assert "_internal_price_floor_vnd" not in json.dumps(trace)
        checkpoint = await svc.graph.aget_state({"configurable": {"thread_id": "s1"}})
        assert "079188001234" not in str(checkpoint.values)
        assert "0984726714" not in str(checkpoint.values)
        assert "079188001234" not in (tmp_path / "trace.jsonl").read_text()
        diagnostic = json.loads((tmp_path / "diagnostics.jsonl").read_text())
        assert diagnostic["stages"] == [
            "normalize",
            "input_guardrail",
            "identify_customer",
            "build_call_brief",
            "router",
            "orchestrator",
            "generate_answer",
            "execute_tools",
            "generate_answer",
            "output_guardrail",
            "write_memory",
            "write_trace",
        ]
        assert not diagnostic["errors"]


@pytest.mark.asyncio
async def test_invalid_args_and_inventory_dates(tmp_path):
    async with create_service(output_dir=tmp_path) as svc:
        assert (
            await svc.tools.call(
                "inventory.check", {"sku": "SKU-XM-4P", "on": "2026-10-15"}
            )
        )["in_stock"] is False
        assert (
            await svc.tools.call(
                "inventory.check", {"sku": "SKU-XM-4P", "on": "2026-10-20"}
            )
        )["in_stock"] is True
        bad = await svc.tools.call(
            "order.create",
            {"customer_phone": "0984726714", "sku": "SKU-AP-X", "qty": -1},
        )
        assert bad.get("error")
        malformed = await svc.tools.call("inventory.check", {"sku": 123})
        assert malformed.get("error")


@pytest.mark.asyncio
async def test_memory_cross_channel_and_baseline(tmp_path):
    async with create_service(output_dir=tmp_path) as svc:
        await svc.chat(request("Phòng 25m2, ngân sách 5tr."))
        await svc.end_session("s1")
        result = await svc.chat(
            ChatRequest(
                session_id="s2",
                channel="chat_fanpage",
                channel_identity="fb.hoa.479",
                text="Hôm trước chị có hỏi.",
            )
        )
        assert result.call_brief["is_returning"]
        assert result.call_brief["profile_facts"]["room_area_m2"] == 25
        baseline = await svc.chat(
            ChatRequest(
                session_id="s3",
                channel_identity="0984726714",
                config="baseline_no_memory",
                text="Chào em",
            )
        )
        assert "room_area_m2" not in baseline.call_brief["profile_facts"]
        with pytest.raises(RequestConflict):
            await svc.chat(request("Phiên đã đóng"))


@pytest.mark.asyncio
async def test_duplicate_request_and_session_binding(tmp_path):
    async with create_service(output_dir=tmp_path) as svc:
        req = request(request_id="same")
        a, b = await asyncio.gather(svc.chat(req), svc.chat(req))
        assert a == b
        assert len((tmp_path / "trace.jsonl").read_text().splitlines()) == 1
        with pytest.raises(RequestConflict):
            await svc.chat(request("Different", request_id="same"))
        with pytest.raises(RequestConflict):
            await svc.chat(
                ChatRequest(session_id="s1", channel_identity="0900000000", text="Chào")
            )


@pytest.mark.asyncio
async def test_guardrail_one_repair_and_fallback(tmp_path):
    llm = FakeLLM(
        [
            AIMessage(content="Giá 1.000.000 đồng."),
            AIMessage(content="Giá nhập 2.000.000 đồng."),
        ]
    )
    async with create_service(output_dir=tmp_path, llm=llm) as svc:
        result = await svc.chat(request("Báo giá"))
        assert result.status == "fallback"
        assert "1.000.000" not in result.answer
        diagnostic = json.loads((tmp_path / "diagnostics.jsonl").read_text())
        assert diagnostic["stages"].count("repair_answer") == 1
        assert len(diagnostic["guardrails"]) == 2


@pytest.mark.asyncio
async def test_tool_round_limit_and_provider_error(tmp_path):
    llm = FakeLLM(
        [FakeLLM.tool("inventory__check", {"sku": "SKU-AP-X"}) for _ in range(5)]
    )
    async with create_service(output_dir=tmp_path / "limit", llm=llm) as svc:
        result = await svc.chat(request())
        assert result.status == "fallback"
        trace = json.loads((tmp_path / "limit/trace.jsonl").read_text())
        assert len(trace["tool_calls"]) == 3
    async with create_service(
        output_dir=tmp_path / "error", llm=FakeLLM([RuntimeError("sensitive details")])
    ) as svc:
        result = await svc.chat(request())
        assert result.status == "fallback"
        assert (
            "sensitive details"
            not in (tmp_path / "error/diagnostics.jsonl").read_text()
        )


@pytest.mark.asyncio
async def test_shared_phone_no_private_history(tmp_path):
    data = json.loads(
        Path("BTC-Data-Vong1-TEAMS/catalog/crm_seed.json").read_text(encoding="utf-8")
    )["customers"]
    shared = next(c for c in data if c.get("shared_phone_with"))
    async with create_service(output_dir=tmp_path) as svc:
        result = await svc.chat(
            ChatRequest(
                session_id="shared",
                channel_identity=shared["phone"],
                text="Tôi gọi lại",
            )
        )
        assert "xác nhận tên" in result.answer
        assert result.call_brief["ambiguous"]
        assert not result.call_brief["profile_facts"]
        state = await svc.graph.aget_state({"configurable": {"thread_id": "shared"}})
        assert all(
            "orders" not in candidate and "sessions" not in candidate
            for candidate in state.values["customer"]["candidates"]
        )


@pytest.mark.asyncio
async def test_order_confirmation_and_idempotency(tmp_path):
    order = {
        "sku": "SKU-AP-X",
        "qty": 1,
        "price_vnd": 4890000,
        "address": "12 Nguyen Trai Ha Noi",
        "payment": "COD",
    }
    llm = FakeLLM(
        [
            FakeLLM.tool("pricing__get_quote", {"sku": "SKU-AP-X"}),
            FakeLLM.tool("order__create", {**order, "address": "[PII_1]"}),
            AIMessage(content="Xin xác nhận đơn."),
            FakeLLM.tool("order__create", {**order, "address": "[PII_1]"}),
            AIMessage(content="Đơn đã tạo thành công."),
        ]
    )
    async with create_service(output_dir=tmp_path, llm=llm) as svc:
        first = await svc.chat(request("Mua máy; địa chỉ 12 Nguyen Trai Ha Noi"))
        assert "xác nhận đơn" in first.answer
        status = await svc.tools.call("order.status", {"customer_phone": "0984726714"})
        assert not status["orders"]
        req = request("Đồng ý", request_id="confirmed")
        second = await svc.chat(req)
        assert second.status == "ok"
        await svc.chat(req)
        status = await svc.tools.call("order.status", {"customer_phone": "0984726714"})
        assert len(status["orders"]) == 1
        assert status["orders"][0]["address"] == order["address"]


@pytest.mark.asyncio
async def test_rag_callback_handoff_and_timeout(tmp_path):
    llm = FakeLLM(
        [
            FakeLLM.tool("rag__retrieve", {"query": "đổi trả"}),
            AIMessage(
                content="Đổi size lần đầu miễn phí trong 7 ngày nếu đủ điều kiện."
            ),
        ]
    )
    async with create_service(output_dir=tmp_path / "rag", llm=llm) as svc:
        result = await svc.chat(request("Chính sách đổi trả?"))
        assert result.status == "ok"
        diagnostic = json.loads((tmp_path / "rag/diagnostics.jsonl").read_text())
        assert "retrieve" in diagnostic["stages"]
        callback = await svc.tools.call(
            "schedule.callback",
            {"customer_phone": "0984726714", "callback_at": "2026-10-26T09:00"},
        )
        assert callback["moved_from"] == "2026-10-26T09:00"
        bad = await svc.tools.call("handoff.transfer", {"brief": {}})
        assert bad["error"] == "bad_args"

    class SlowLLM(FakeLLM):
        async def reply(self, messages, tools):
            await asyncio.sleep(1)

    async with create_service(
        output_dir=tmp_path / "timeout", llm=SlowLLM(), deadline=0.15
    ) as svc:
        result = await svc.chat(request())
        assert result.status == "fallback"
        assert "TimeoutError" in (tmp_path / "timeout/diagnostics.jsonl").read_text()


@pytest.mark.asyncio
async def test_api_json_sse_and_validation(tmp_path):
    from httpx import ASGITransport, AsyncClient

    from AgentHarness.apps.api.main import create_app

    async with create_service(output_dir=tmp_path) as svc:
        app = create_app(service=svc)
        async with app.router.lifespan_context(app):
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                assert (await client.get("/health")).json()["model"] == "fake-offline"
                bad = await client.post("/v1/chat", json={"text": "CCCD 079188001234"})
                assert bad.status_code == 422
                assert "079188001234" not in bad.text
                req = request(request_id="api")
                response = await client.post(
                    "/v1/chat", json=req.model_dump(mode="json")
                )
                assert response.status_code == 200
                req.request_id = "sse"
                streamed = await client.post(
                    "/v1/chat/stream", json=req.model_dump(mode="json")
                )
                assert "event: stage" in streamed.text
                assert "event: answer" in streamed.text
                assert "event: done" in streamed.text
                assert streamed.text.index("output_guardrail") < streamed.text.index(
                    "event: answer"
                )
                assert (await client.post("/v1/sessions/s1/end")).json()["ok"]


@pytest.mark.asyncio
async def test_repair_provider_error_terminates(tmp_path):
    llm = FakeLLM(
        [
            AIMessage(content="Số điện thoại 0984726714."),
            RuntimeError("provider secret"),
        ]
    )
    async with create_service(output_dir=tmp_path, llm=llm) as svc:
        result = await svc.chat(request("Báo giá"))
        assert result.status == "fallback"
        diagnostic = json.loads(
            (tmp_path / "diagnostics.jsonl").read_text(encoding="utf-8")
        )
        assert diagnostic["stages"].count("repair_answer") == 1
        assert "GraphRecursionError" not in str(diagnostic)


@pytest.mark.asyncio
async def test_handoff_and_callback_through_graph(tmp_path):
    brief = {
        "customer_phone": "[CONTACT_PHONE]",
        "customer_name": "Hoa",
        "escalation_reason": "cau_hoi_y_te",
        "conversation_summary": "Khách muốn hỏi về tương tác thuốc và cần dược sĩ tư vấn.",
        "product_advised": None,
        "price_quoted_vnd": None,
        "open_questions": ["Tương tác thuốc?"],
        "next_action": "Dược sĩ trả lời câu hỏi y tế",
        "generated_at": "2026-10-15T00:00:00Z",
    }
    llm = FakeLLM(
        [
            FakeLLM.tool("handoff__transfer", {"brief": brief}),
            AIMessage(content="Em đã gửi yêu cầu chuyển người phụ trách."),
        ]
    )
    async with create_service(output_dir=tmp_path / "handoff", llm=llm) as svc:
        result = await svc.chat(request("Tôi cần hỏi dược sĩ về thuốc"))
        assert result.status == "ok"
        trace = json.loads(
            (tmp_path / "handoff/trace.jsonl").read_text(encoding="utf-8")
        )
        assert trace["tool_calls"][0]["result"]["brief_ok"]
    llm = FakeLLM(
        [
            FakeLLM.tool("schedule__callback", {"callback_at": "2026-10-26T09:00"}),
            AIMessage(content="Lịch đã chuyển sang ngày làm việc tiếp theo."),
        ]
    )
    async with create_service(output_dir=tmp_path / "callback", llm=llm) as svc:
        await svc.chat(request("Gọi lại ngày 2026-10-26 lúc 9 giờ nhé"))
        trace = json.loads(
            (tmp_path / "callback/trace.jsonl").read_text(encoding="utf-8")
        )
        assert trace["tool_calls"][0]["result"]["moved_from"]
