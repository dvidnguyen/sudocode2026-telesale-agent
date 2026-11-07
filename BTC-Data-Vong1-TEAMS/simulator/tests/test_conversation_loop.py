from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Callable

from simulator.generation.batch_run import plan_chunks, run_batch
from simulator.llm.types import GenerateTextRequest, GenerateTextResult
from simulator.context_loader import resolve_source_root
from simulator.customer_state import MAX_CUSTOMER_TURNS, CustomerState

SOURCE_ROOT = resolve_source_root(Path(__file__).resolve().parents[3])


class FakeLLM:
    """LLM giả: trả lời theo hàm responder(payload, prompt) để test loop mà không cần API key."""

    def __init__(self, provider: str, responder: Callable[[dict, str], dict]):
        self.provider = provider
        self.model = "fake"
        self._responder = responder
        self.prompts: list[str] = []

    def generate_text(self, request: GenerateTextRequest) -> GenerateTextResult:
        prompt = "\n".join(m.content for m in request.messages)
        self.prompts.append(prompt)
        user = request.messages[-1].content
        payload = json.loads(user.split("Context JSON:\n", 1)[1])
        return GenerateTextResult(json.dumps(self._responder(payload, prompt), ensure_ascii=False), self.provider, self.model)  # type: ignore[arg-type]


def _customer(payload: dict, _prompt: str) -> dict:
    said = sum(1 for turn in payload["conversation"] if turn["speaker"] == "C")
    if said == 0:
        return {"say": "Alo em, máy lọc không khí AirPure X giá bao nhiêu?", "events": {}}
    decision = "mua" if payload["session"]["channel"] == "hotline" else "hen_lai"
    return {"say": "Ok em, vậy nhé.", "events": {}, "end_call": True, "decision": decision}


def _agent(payload: dict, _prompt: str) -> dict:
    results = payload["tool_results_this_turn"]
    contact = payload["incoming_contact"]
    if not results:
        return {"tool_calls": [{"name": "pricing.get_quote", "args": {"sku": "SKU-AP-X"}}]}
    quote = results[0]["result"]
    if contact["channel"] == "hotline" and len(results) == 1:
        return {
            "tool_calls": [
                {
                    "name": "order.create",
                    "args": {
                        "customer_phone": contact["channel_identity"],
                        "sku": "SKU-AP-X",
                        "qty": 1,
                        "price_vnd": quote["final_price_vnd"],
                        "payment": "COD",
                    },
                }
            ]
        }
    return {"say": f"Dạ máy giá {quote['final_price_vnd']:,}đ ạ.".replace(",", "."), "end_call": False}


class ConversationLoopTest(unittest.TestCase):
    def test_journey_output_files_memory_and_outcomes(self) -> None:
        customer, agent = FakeLLM("openai", _customer), FakeLLM("gemini", _agent)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            manifest = run_batch(SOURCE_ROOT, out, {"customer": [customer], "agent": [agent]}, seed=7, journey_ids=["J001"])
            self.assertEqual(manifest["sessions_written"], 2)

            summary = [json.loads(line) for line in (out / "S001-S020.jsonl").read_text().splitlines()]
            self.assertEqual([s["file"] for s in summary], ["S001-S020/S001.json", "S001-S020/S002.json"])
            self.assertNotIn("turns", summary[0])
            records = [json.loads((out / s["file"]).read_text()) for s in summary]
            logs = [record["simulator_log"] for record in records]
            run_log = [json.loads(line) for line in (out / "logs/run_log.jsonl").read_text().splitlines()]
            self.assertNotIn("providers", records[0])
            self.assertEqual([r["session_id"] for r in run_log], ["S001", "S002"])
            self.assertEqual(run_log[0]["providers"], {"customer": "openai/fake", "agent": "gemini/fake"})
            self.assertEqual(run_log[0]["chunk"], "S001-S020")
            index = json.loads((out / "index.json").read_text())
            self.assertEqual(index["chunks"][0]["sessions_written"], 2)
            self.assertEqual(index["chunks"][0]["status"], "partial")

            first, second = records
            self.assertEqual([r["session_id"] for r in records], ["S001", "S002"])
            self.assertEqual(first["turns"][0]["speaker"], "C")
            self.assertEqual(first["turns"][1]["tool_calls"][0]["args"]["on"], "2026-10-15")
            self.assertEqual(second["outcome"], "chot_don")
            self.assertEqual(second["outcome_source"], "tool")
            self.assertTrue(second["turns"][1]["tool_calls"][1]["result"]["order_id"].startswith("OD"))
            self.assertEqual(set(logs[0]), {"scenario_id", "call", "persona_id", "seed", "patience_trace", "outcome", "n_turns", "ended_by"})
            self.assertEqual(logs[1]["call"], "call_2")

            # Session 2: C nhớ lời đã nói ở S001 nhưng không thấy tool result; A thấy cả hai.
            s2_customer_prompt = customer.prompts[-1]
            self.assertIn("Alo em, máy lọc không khí AirPure X giá bao nhiêu?", s2_customer_prompt)
            self.assertNotIn("tool_facts", s2_customer_prompt)
            self.assertIn("tool_facts", agent.prompts[-1])
            for prompt in agent.prompts:
                self.assertNotIn("_internal_price_floor_vnd", prompt)

            # Chạy lại cùng run: journey đã xong được bỏ qua.
            again = run_batch(SOURCE_ROOT, out, {"customer": [customer], "agent": [agent]}, seed=7, journey_ids=["J001"])
            self.assertEqual(again["journeys_skipped"], 1)

    def test_fabricated_price_is_flagged(self) -> None:
        def lying_agent(_payload: dict, _prompt: str) -> dict:
            return {"say": "Dạ máy đang giảm còn 3.990.000đ ạ."}

        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", _customer)], "agent": [FakeLLM("gemini", lying_agent)]},
                      seed=0, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S001.json").read_text())
            self.assertTrue(any("3.990.000" in warning for warning in record["warnings"]))


    def test_session_closes_after_order_even_if_customer_keeps_talking(self) -> None:
        def chatty_customer(_payload: dict, _prompt: str) -> dict:
            return {"say": "Ok em.", "events": {}}

        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", chatty_customer)], "agent": [FakeLLM("gemini", _agent)]},
                      seed=0, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S002.json").read_text())
            self.assertEqual((record["outcome"], record["ended_by"]), ("chot_don", "customer"))
            # C mở đầu, A tạo đơn, sau đó C được nói thêm đúng CLOSING_CUSTOMER_TURNS lượt.
            self.assertEqual(sum(1 for turn in record["turns"] if turn["speaker"] == "C"), 2)

    def test_customer_says_buy_without_order_is_not_chot_don(self) -> None:
        def buying_customer(payload: dict, _prompt: str) -> dict:
            if not payload["conversation"]:
                return {"say": "Alo em, máy này giá bao nhiêu?", "events": {}}
            return {"say": "Ok lấy cái đó.", "events": {}, "end_call": True, "decision": "mua"}

        def quote_only_agent(_payload: dict, _prompt: str) -> dict:
            return {"say": "Dạ máy giá 4.890.000đ ạ.", "end_call": False}

        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", buying_customer)], "agent": [FakeLLM("gemini", quote_only_agent)]},
                      seed=0, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S002.json").read_text())
            self.assertEqual(record["outcome"], "chua_mua")
            self.assertIn("customer decided mua but no successful order.create", record["warnings"])


    def test_follow_up_without_callback_is_flagged(self) -> None:
        def deferring_customer(payload: dict, _prompt: str) -> dict:
            if not payload["conversation"]:
                return {"say": "Máy này giá bn em?", "events": {}}
            return {"say": "Ok để chị xem rồi gọi lại.", "events": {}, "end_call": True, "decision": "hen_lai"}

        def quote_only_agent(_payload: dict, _prompt: str) -> dict:
            return {"say": "Dạ máy giá 4.890.000đ ạ.", "end_call": False}

        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", deferring_customer)], "agent": [FakeLLM("gemini", quote_only_agent)]},
                      seed=0, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S001.json").read_text())
            self.assertEqual((record["outcome"], record["outcome_source"]), ("hen_goi_lai", "customer"))
            self.assertIn("PB-03: customer asked to follow up later but no successful schedule.callback", record["warnings"])


    def test_customer_decision_gives_agent_turns_then_closes(self) -> None:
        def lingering_customer(payload: dict, _prompt: str) -> dict:
            if not payload["conversation"]:
                return {"say": "Máy này giá bn em?", "events": {}}
            return {"say": "Ừ để chị xem thêm.", "events": {}, "decision": "hen_lai"}

        def quote_only_agent(_payload: dict, _prompt: str) -> dict:
            return {"say": "Dạ máy giá 4.890.000đ ạ.", "end_call": False}

        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", lingering_customer)], "agent": [FakeLLM("gemini", quote_only_agent)]},
                      seed=0, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S001.json").read_text())
            # C hỏi, C báo decision (A còn được đáp), rồi thêm DECISION_CUSTOMER_TURNS lượt C là dừng.
            self.assertEqual(sum(1 for turn in record["turns"] if turn["speaker"] == "C"), 5)
            self.assertEqual(record["ended_by"], "customer")


    def test_callback_after_customer_decision_closes_after_one_turn(self) -> None:
        def deferring_customer(payload: dict, _prompt: str) -> dict:
            if not payload["conversation"]:
                return {"say": "Máy này giá bn em?", "events": {}}
            return {"say": "Ừ để chị xem thêm, mai gọi chị nhé.", "events": {}, "decision": "hen_lai"}

        def callback_agent(payload: dict, _prompt: str) -> dict:
            said = sum(1 for turn in payload["conversation"] if turn["speaker"] == "A")
            if said == 1 and not payload["tool_results_this_turn"]:
                contact = payload["incoming_contact"]
                return {"tool_calls": [{"name": "schedule.callback",
                                        "args": {"customer_phone": contact["channel_identity"], "callback_at": "2026-10-16T15:00"}}]}
            return {"say": "Dạ em ghi lịch rồi ạ.", "end_call": False}

        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", deferring_customer)], "agent": [FakeLLM("gemini", callback_agent)]},
                      seed=0, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S001.json").read_text())
            # C hỏi, C xin để sau, A hẹn lịch, C chào một lần là dừng (không đợi hết DECISION_CUSTOMER_TURNS).
            self.assertEqual(record["outcome"], "hen_goi_lai")
            self.assertEqual(sum(1 for turn in record["turns"] if turn["speaker"] == "C"), 3)


class ChunkPlanTest(unittest.TestCase):
    def test_chunks_follow_journey_boundaries(self) -> None:
        sessions = [
            {"session_id": f"S{i:03d}", "journey_id": f"J{j:03d}", "session_no": str(n)}
            for i, (j, n) in enumerate(((j, n) for j in range(1, 13) for n in range(1, 4 if j > 5 else 3)), start=1)
        ]
        # J001-J005: 2 session (S001-S010); J006-J012: 3 session (S011-S031).
        chunks = plan_chunks(sessions, size=10)  # type: ignore[arg-type]
        self.assertEqual([c["name"] for c in chunks], ["S001-S010", "S011-S022", "S023-S031"])
        self.assertEqual(chunks[1]["journey_ids"], ["J006", "J007", "J008", "J009"])  # 9 < 10 nên lấy thêm J009: +2
        self.assertEqual(sum(len(c["session_ids"]) for c in chunks), len(sessions))

    def test_real_journey_file_chunks(self) -> None:
        from simulator.context_loader import read_customer_journey

        chunks = plan_chunks(read_customer_journey(SOURCE_ROOT))
        self.assertEqual(
            [c["name"] for c in chunks],
            ["S001-S020", "S021-S040", "S041-S060", "S061-S081", "S082-S102", "S103-S120"],
        )


class CustomerStateTest(unittest.TestCase):
    def test_confirmation_free_once_then_penalized(self) -> None:
        state = CustomerState.start(3)
        confirm = {"reasked_slots": [{"slot": "room_area_m2", "kind": "confirm"}]}
        state.apply(confirm)
        self.assertEqual(state.patience, 3)
        state.apply(confirm)
        self.assertEqual(state.patience, 2)
        state.apply({"reasked_slots": [{"slot": "budget", "kind": "open"}]})
        self.assertEqual((state.patience, state.irritation), (1, 2))

    def test_patience_zero_and_timeout_end_call(self) -> None:
        self.assertEqual(CustomerState.start(1).apply({"price_conflict": True}), "patience_exhausted")
        state = CustomerState.start(5)
        reasons = [state.apply({}) for _ in range(MAX_CUSTOMER_TURNS)]
        self.assertEqual(reasons[-1], "timeout")

    def test_unresponsive_three_times_hangs_up(self) -> None:
        state = CustomerState.start(5)
        reasons = [state.apply({"agent_unresponsive": True}) for _ in range(3)]
        self.assertEqual(reasons, [None, None, "agent_unresponsive"])


if __name__ == "__main__":
    unittest.main()


def _customer_defers(payload: dict, _prompt: str) -> dict:
    said = sum(1 for turn in payload["conversation"] if turn["speaker"] == "C")
    if said == 0:
        return {"say": "Alo em, máy lọc không khí AirPure X giá bao nhiêu?", "events": {}}
    if said == 1:
        return {"say": "Để anh xem thêm đã nhé.", "events": {}, "decision": "hen_lai"}
    return {"say": "Chiều mai 3 giờ em gọi anh nhé.", "events": {}, "decision": "hen_lai", "end_call": True}


def _agent_books_after_hangup(payload: dict, _prompt: str) -> dict:
    results = payload["tool_results_this_turn"]
    said = sum(1 for turn in payload["conversation"] if turn["speaker"] == "C")
    if said == 1:
        if not results:
            return {"tool_calls": [{"name": "pricing.get_quote", "args": {"sku": "SKU-AP-X"}}]}
        return {"say": "Dạ máy giá 4.890.000đ ạ.", "end_call": False}
    if said == 2:
        return {"say": "Dạ anh tiện nghe máy giờ nào ạ?", "end_call": False}
    # The customer hung up after giving a time: book the callback (tool-only turn).
    return {"tool_calls": [{"name": "schedule.callback", "args": {
        "customer_phone": payload["incoming_contact"]["channel_identity"], "callback_at": "2026-10-16T15:00"}}]}


class PostHangupCallbackTest(unittest.TestCase):
    def test_agent_books_the_callback_after_the_customer_hangs_up(self) -> None:
        customer, agent = FakeLLM("openai", _customer_defers), FakeLLM("gemini", _agent_books_after_hangup)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            run_batch(SOURCE_ROOT, out, {"customer": [customer], "agent": [agent]}, seed=1, journey_ids=["J001"])
            record = json.loads((out / "S001-S020/S002.json").read_text())  # hotline session: phone identity
        self.assertEqual((record["outcome"], record["outcome_source"]), ("hen_goi_lai", "tool"))
        last = record["turns"][-1]
        self.assertEqual(last["speaker"], "A")
        self.assertEqual(last["tool_calls"][0]["name"], "schedule.callback")
        self.assertIn("callback_id", last["tool_calls"][0]["result"])
        self.assertFalse([w for w in record["warnings"] if w.startswith("PB-03")])
