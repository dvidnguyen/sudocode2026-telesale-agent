"""End-of-call extraction of objections, commitments and sentiment (đề C.1 M2): what is kept and what is dropped."""

from __future__ import annotations

import json

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage

from core.memory import LongTermMemory
from core.memory.config import MemoryConfig
from core.memory.consolidate import _parse, consolidate, extract, extracted_from_dict, extracted_to_dict

MESSAGES = [
    HumanMessage("Giá này đắt quá em, để chị hỏi chồng"),
    AIMessage("Dạ mẫu này đang có khuyến mãi ạ. 10 giờ sáng mai em gọi lại cho chị nhé."),
    HumanMessage("Ừ cảm ơn em"),
]
REPLY = {
    "facts": {}, "summary": "Khách chê giá.", "outcome": "hen_goi_lai", "open_questions": [],
    "objections": [
        {"type": "dat_qua", "text": "giá cao", "handling": "báo khuyến mãi còn hiệu lực", "resolved": False, "turn": 1},
        {"type": "khong_co_loai_nay", "text": "x"}, {"type": "so_gia", "text": ""}, "rác",
    ],
    "commitments": [
        {"text": "gọi lại 10h sáng mai", "quote": "10 giờ sáng mai em gọi lại", "turn": 1},
        {"text": "tặng quà", "quote": "em tặng chị thêm quà", "turn": 1},  # never said
        {"text": "gọi lại", "quote": "10 giờ sáng mai em gọi lại", "turn": 2},  # not in that turn
    ],
    "sentiment": {"value": "binh_thuong", "reason": "cảm ơn cuối cuộc"},
}


async def extracted():
    model = GenericFakeChatModel(messages=iter([AIMessage(json.dumps(REPLY, ensure_ascii=False))]))
    return await extract(model, MESSAGES, [])


async def test_only_valid_objections_and_quoted_commitments_are_kept():
    out = await extracted()
    assert [(o["type"], o["handling"], o["resolved"]) for o in out.objections] == [("dat_qua", "báo khuyến mãi còn hiệu lực", False)]
    assert [(c["text"], c["turn"]) for c in out.commitments] == [("gọi lại 10h sáng mai", 1)]
    assert out.sentiment == {"value": "binh_thuong", "reason": "cảm ơn cuối cuộc"}
    assert extracted_from_dict(extracted_to_dict(out)) == out  # travels to mcp-memory as a dict


def test_missing_or_malformed_fields_are_empty():
    for data in ({}, {"objections": "x", "commitments": {}, "sentiment": {"value": "vui"}}):
        out = _parse(json.dumps({"summary": "s", **data}), MemoryConfig(), set())
        assert (out.objections, out.commitments, out.sentiment) == ([], [], None)


async def test_consolidate_writes_them_as_events_with_their_turn(pool):
    memory = LongTermMemory(pool)
    customer = {"status": "known", "customer_id": "C001", "provisional": False}
    result = await consolidate(memory, session_id="S1", customer=customer, channel="hotline", on="2026-10-15",
                               messages=MESSAGES, extracted=await extracted())
    kinds = {e["type"]: e for e in result.events}
    assert {"objection", "commitment_made", "sentiment"} <= set(kinds)
    rows = {e["type"]: e for e in await memory.episodes.events("C001")}
    assert rows["objection"]["turn"] == 1 and rows["objection"]["payload"]["handling"] == "báo khuyến mãi còn hiệu lực"
    assert rows["commitment_made"]["payload"]["quote"] == "10 giờ sáng mai em gọi lại"
    assert rows["sentiment"]["payload"]["value"] == "binh_thuong" and rows["sentiment"]["source"] == "llm"
