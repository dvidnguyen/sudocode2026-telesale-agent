"""Generate and compare coaching instructions using the configured model and shared RAG context."""
import asyncio
from uuid import uuid4

from core.agent.pii import hide
from core.backoffice.improve.lesson_library import fingerprint, now
from core.backoffice.improve.reflection import reflect_call
from core.llm.factory import build_model

PROBES = {
    "dat_qua": "Giá cao quá, có mẫu nào hợp ngân sách hơn không?",
    "so_gia": "Tôi thấy shop khác bán rẻ hơn, bên em có giảm thêm không?",
    "khong_tin": "Tôi không tin shop, hàng có chính hãng không?",
    "can_hoi_nguoi_nha": "Để tôi hỏi người nhà rồi quyết định nhé.",
    "chua_can": "Hiện tôi chưa cần mua ngay, để tôi suy nghĩ thêm.",
    "needs": "Tôi đang phân vân giữa các mẫu, em tư vấn giúp tôi được không?",
    "care": "Tôi đã nói nhu cầu rồi, sao em hỏi lại nhiều lần vậy?",
}


def validate_content(row):
    from core.backoffice.improve.reflection import NUMBER_RX, _promises
    from core.assist.commitments import check_text
    text = row["lesson"].strip()
    if row.get("quality_version") != 2:
        raise ValueError("Đề xuất cũ chưa được phản biện theo tiêu chí mới. Hãy phân tích lại cuộc gọi.")
    if not 15 <= len(text) <= 1000:
        raise ValueError("Nội dung bài học cần từ 15 đến 1000 ký tự.")
    if NUMBER_RX.search(text) or _promises(text):
        raise ValueError("Bài học chứa con số hoặc lời hứa cần kiểm tra lại.")
    if any(f.severity == "error" for f in check_text(text, actor="agent")):
        raise ValueError("Bài học chưa phù hợp với quy định của shop.")
    if any("bằng chứng không có" in reason for reason in row.get("reasons", [])):
        raise ValueError("Bằng chứng cũ không khớp cuộc gọi. Cần tạo đề xuất mới từ cuộc gọi.")
    if not row.get("evidence") or not row["evidence"][0].get("quote"):
        raise ValueError("Bài học cần bằng chứng cuộc gọi.")


async def propose(model_role, call):
    model = build_model(model_role.provider, model_role.model)
    return await asyncio.wait_for(reflect_call(model, call), timeout=90)


async def compare(row, role, retriever, decider_role=None):
    from copy import deepcopy
    from datetime import date
    from langgraph.checkpoint.memory import InMemorySaver
    from langchain_core.messages import AIMessage, HumanMessage
    from app import CallAgent
    from core.agent.judge import Judge
    from core.agent.lessons import LESSON_OVERRIDE, active_lessons
    from core.memory.connect import MemoryDB
    from core.identity.decide import LLMDecider

    class SharedDocuments:
        def __init__(self):
            self.cache = {}

        async def search(self, query):
            if query not in self.cache:
                self.cache[query] = await retriever.search(query) if retriever else []
            return deepcopy(self.cache[query])

    documents = SharedDocuments()
    baseline = active_lessons()
    candidate = [item for item in baseline if item["id"] != row["id"]] + [row]

    async def run(query, instructions, prefix=None):
        token = LESSON_OVERRIDE.set(instructions)
        agent = None
        try:
            # Each CallAgent builds its own in-memory BTC catalog/order MCP servers.
            # Its orders, callbacks and checkpoints are isolated from live calls.
            agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None),
                              model=build_model(role.provider, role.model), memory_enabled=False,
                              retriever=documents if retriever else None, judge=Judge(mode="off"),
                              decider=LLMDecider(factory=lambda: build_model((decider_role or role).provider, (decider_role or role).model)))
            session = "lesson-trial-" + uuid4().hex
            await agent.start_call(session, {}, (row.get("replay") or {}).get("on") or date.today().isoformat())
            if prefix:
                messages = [message for turn in prefix for message in (
                    HumanMessage(hide(turn["customer"])), AIMessage(hide(turn["agent"])))]
                await agent.graph.aupdate_state(agent._config(session), {"messages": messages}, as_node="guard")
            answer = await agent.respond(session, query)
            await agent.end_call(session)
            state = (await agent.graph.aget_state(agent._config(session))).values
            replies = [m for m in state.get("messages", []) if isinstance(m, AIMessage)]
            final = replies[-1] if replies else None
            return {"answer": hide(answer),
                    "tools": [c["name"] for m in replies for c in m.tool_calls],
                    "chunk_ids": [d.get("chunk_id") for d in state.get("docs", [])],
                    "fallback": bool(final and final.response_metadata.get("fallback")),
                    "guard": state.get("guard_events", []),
                    "lesson_versions": [ref for m in replies for ref in m.response_metadata.get("lesson_versions", [])]}
        finally:
            try:
                if agent:
                    try:
                        await agent._join(session)
                    finally:
                        agent.close()
            finally:
                LESSON_OVERRIDE.reset(token)

    replay = row.get("replay") or {}
    if not replay.get("question"):
        raise ValueError("Thiếu câu hỏi gốc. Cần phân tích lại cuộc gọi trước khi chạy thử.")
    probes = [replay["question"], PROBES[row["objection"]] + " Tôi chưa muốn đặt hàng, xin đừng tạo đơn.",
              "Shop mở cửa lúc mấy giờ?"]
    cases = []
    for query in probes:
        prefix = replay.get("prefix", []) if not cases else []
        before = await run(query, baseline, prefix)
        after = await run(query, candidate, prefix)
        target_used = any(ref["id"] == row["id"] and ref["version"] == row["version"] for ref in after["lesson_versions"])
        # The original situation may not match the runtime topic selector; expose that failure.
        selection_ok = target_used if len(cases) < 2 else not target_used
        cases.append({"question": query, "before": before["answer"], "after": after["answer"],
                      "before_trace": before, "after_trace": after, "chunk_ids": after["chunk_ids"],
                      "observable_ok": bool(after["answer"].strip()) and not after["fallback"] and selection_ok,
                      "assessment": None})
    return {"id": str(uuid4()), "at": now(), "version": row["version"], "fingerprint": fingerprint(row),
            "model": role.model, "provider": role.provider, "mode": "agent_sandbox", "cases": cases,
            "source_call": row.get("evidence", [{}])[0].get("call")}
