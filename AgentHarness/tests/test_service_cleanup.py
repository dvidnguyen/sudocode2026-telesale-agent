"""Behavior checks for brief assembly, answer checks and request finalization."""

import asyncio
import json

import pytest
from langchain_core.messages import AIMessage

from AgentHarness.apps.bootstrap import create_service
from AgentHarness.briefs import build_brief
from AgentHarness.contracts.models import ChatRequest
from AgentHarness.guardrails import check_output, clean, redact
from AgentHarness.llm.fake import FakeLLM
from AgentHarness.tools.policy import confirms_order


def test_order_confirmation_rejects_negation_and_conditions():
    assert confirms_order("Đồng ý")
    assert not confirms_order("Không đồng ý, đừng tạo đơn.")
    assert not confirms_order("Chưa xác nhận")
    assert not confirms_order("Vâng, nhưng chị muốn hỏi thêm.")


def test_brief_merges_sessions_by_id_and_chooses_latest_date():
    customer = {
        "sessions": [
            {"session_id": "old", "date": "2026-09-01"},
            {"session_id": "recent", "date": "2026-10-01"},
        ]
    }
    memory = {
        "sessions": [
            {"session_id": "recent", "date": "2026-10-20", "summary": "Updated memory"},
            {"session_id": "current", "date": "2026-10-21"},
        ]
    }
    brief = build_brief(customer, memory, "current", "[CONTACT_PHONE]", "2026-10-21")
    assert brief["n_previous_sessions"] == 2
    assert brief["last_session"]["session_id"] == "recent"
    assert brief["last_session"]["summary"] == "Updated memory"
    assert brief["last_session"]["date"] == "2026-10-20"


def test_brief_drops_stale_address_without_mutating_memory():
    memory = {"facts": {"address": {"value": "[PII_1]", "on": "2025-01-01"}}}
    brief = build_brief({}, memory, "s", "[CONTACT_PHONE]", "2026-10-21")
    assert "address" not in brief["profile_facts"]
    assert "address" not in brief["must_not_ask"]
    assert brief["stale_warnings"]
    assert "address" in memory["facts"]


@pytest.mark.parametrize(
    "text",
    [
        "SKU-AP-X giá 1.000.000 đồng, chị mua nhé?",
        "SKU-AP-X còn hàng, chị mua nhé?",
    ],
)
def test_factual_claim_in_question_requires_evidence(text):
    assert check_output(text, [], {}).action == "rewrite"


def test_budget_is_not_confused_with_quoted_price():
    evidence = [
        {
            "name": "pricing.get_quote",
            "args": {"sku": "SKU-AP-X"},
            "result": {"sku": "SKU-AP-X", "final_price_vnd": 4890000},
        }
    ]
    text = "Ngân sách chị là 5 triệu, giá SKU-AP-X là 4.890.000 đồng, chị mua nhé?"
    assert check_output(text, evidence, {}).action == "pass"


def test_redaction_reuses_tokens_and_does_not_mutate_payload():
    vault = {}
    payload = {"phone": "0984726714", "nested": ["SĐT 0984726714"], "_secret": "hidden"}
    result = clean(payload, vault)
    assert result == {"phone": "[PII_1]", "nested": ["SĐT [PII_1]"]}
    assert redact("0984726714", vault) == "[PII_1]"
    assert payload["phone"] == "0984726714"


@pytest.mark.asyncio
async def test_slow_failure_memory_cannot_hold_request_forever(tmp_path):
    class SlowLLM(FakeLLM):
        async def reply(self, messages, tools):
            await asyncio.sleep(1)
            return AIMessage(content="OK")

    async with create_service(
        llm=SlowLLM(), deadline=0.02, output_dir=tmp_path
    ) as service:

        async def slow_memory(*args, **kwargs):
            await asyncio.sleep(1)
            return {"ok": True}

        service.memory.write = slow_memory
        request = ChatRequest(
            session_id="deadline", channel_identity="0984726714", text="Chào"
        )
        response = await asyncio.wait_for(service.chat(request), timeout=0.4)
        assert response.status == "fallback"
        diagnostic = json.loads(
            (tmp_path / "diagnostics.jsonl").read_text(encoding="utf-8")
        )
        assert "memory_write_failed:TimeoutError" in diagnostic["errors"]
        state = await service.graph.aget_state(
            {"configurable": {"thread_id": "deadline"}}
        )
        assert state.values["messages"][-1].content == response.answer


@pytest.mark.asyncio
async def test_logging_error_does_not_reexecute_callback(tmp_path):
    llm = FakeLLM(
        [
            FakeLLM.tool(
                "schedule__callback",
                {"callback_at": "2026-10-27T09:00", "note": "first"},
            ),
            AIMessage(content="Em đã đặt lịch."),
            FakeLLM.tool(
                "schedule__callback",
                {"callback_at": "2026-10-27T09:00", "note": "would_duplicate"},
            ),
        ]
    )
    async with create_service(llm=llm, output_dir=tmp_path) as service:
        original = service.persist

        def fail_diagnostics(filename, record):
            if filename == "diagnostics.jsonl":
                raise OSError("Simulated disk failure")
            original(filename, record)

        service.persist = fail_diagnostics
        request = ChatRequest(
            request_id="same-request",
            session_id="s",
            channel_identity="0984726714",
            text="Gọi lại ngày 2026-10-27 lúc 9 giờ nhé",
        )
        with pytest.warns(RuntimeWarning, match="log_write_failed"):
            first = await service.chat(request)
        service.persist = original
        repeated = await service.chat(request)
        assert repeated == first
        assert len(service.tools.module._CALLBACKS) == 1
        assert len(llm.responses) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "text",
    ["Không đồng ý mua, đừng tạo đơn.", "Vâng, nhưng cho chị hỏi dược sĩ trước."],
)
async def test_refusal_or_handoff_never_creates_pending_order(tmp_path, text):
    args = {
        "sku": "SKU-AP-X",
        "qty": 1,
        "price_vnd": 4890000,
        "address": "[PII_1]",
        "payment": "COD",
    }
    llm = FakeLLM(
        [
            FakeLLM.tool("pricing__get_quote", {"sku": "SKU-AP-X"}),
            FakeLLM.tool("order__create", args),
            AIMessage(content="Xin xác nhận đơn."),
            FakeLLM.tool("order__create", args),
            AIMessage(content="Em chưa tạo đơn, chị cần hỗ trợ thêm gì ạ?"),
        ]
    )
    async with create_service(llm=llm, output_dir=tmp_path) as service:
        first = ChatRequest(
            session_id="consent",
            channel_identity="0984726714",
            text="Mua máy; địa chỉ 12 Nguyen Trai Ha Noi",
        )
        await service.chat(first)
        await service.chat(
            first.model_copy(update={"request_id": "declined", "text": text})
        )
        orders = await service.tools.call(
            "order.status", {"customer_phone": "0984726714"}
        )
        assert not orders["orders"]
        if "dược sĩ" in text:
            state = await service.graph.aget_state(
                {"configurable": {"thread_id": "consent"}}
            )
            assert state.values["route"] == "handoff"
