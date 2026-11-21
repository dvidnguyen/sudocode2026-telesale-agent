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

SOURCE_ROOT = resolve_source_root(Path(__file__).resolve().parents[2])


class FakeLLM:
    """LLM giả: trả lời theo hàm responder(payload, prompt) để test loop mà không cần API key."""

    def __init__(self, provider: str, responder: Callable[[dict, str], dict], raw: bool = False):
        self.provider = provider
        self.model = "fake"
        self._responder = responder
        self._raw = raw  # responder returns the reply text as is
        self.prompts: list[str] = []

    def generate_text(self, request: GenerateTextRequest) -> GenerateTextResult:
        prompt = "\n".join(m.content for m in request.messages)
        self.prompts.append(prompt)
        if self._raw:
            return GenerateTextResult(self._responder({}, prompt), self.provider, self.model)  # type: ignore[arg-type]
        user = request.messages[-1].content
        payload = json.loads(user.split("Context JSON:\n", 1)[1])
        return GenerateTextResult(json.dumps(self._responder(payload, prompt), ensure_ascii=False), self.provider, self.model)  # type: ignore[arg-type]


ADDRESS = "12 Lê Lợi, Quận 1, TP.HCM"


def _customer(payload: dict, _prompt: str) -> dict:
    said = sum(1 for turn in payload["conversation"] if turn["speaker"] == "C")
    if said == 0:
        return {"say": "Alo em, máy lọc không khí AirPure X giá bao nhiêu?", "events": {}}
    if said == 1 and payload["session"]["channel"] == "hotline":
        return {"say": f"Ừ đúng rồi, giao về {ADDRESS}, em lên đơn đi.", "events": {}, "decision": "mua"}
    decision = "mua" if payload["session"]["channel"] == "hotline" else "hen_lai"
    return {"say": "Ok em, vậy nhé.", "events": {}, "end_call": True, "decision": decision}


def _agent(payload: dict, _prompt: str) -> dict:
    """Quote, read the order back (hotline), create it once the customer agrees."""
    results = payload["tool_results_this_turn"]
    if any(r["result"].get("note") == "customer_hung_up" for r in results):
        return {"say": "Dạ.", "end_call": True}  # nothing to book after the hang-up
    contact = payload["incoming_contact"]
    said = sum(1 for turn in payload["conversation"] if turn["speaker"] == "A")
    if contact["channel"] == "hotline" and said == 1:
        if not results:
            return {"tool_calls": [{"name": "order.create", "args": {
                "customer_phone": contact["channel_identity"], "sku": "SKU-AP-X", "qty": 1,
                "payment": "COD", "address": ADDRESS}}]}
        return {"say": "Dạ em đã lên đơn rồi ạ.", "end_call": False}
    if not results:
        return {"tool_calls": [{"name": "pricing.get_quote", "args": {"sku": "SKU-AP-X"}},
                               {"name": "inventory.check", "args": {"sku": "SKU-AP-X"}}]}
    price = f"{results[0]['result']['final_price_vnd']:,}".replace(",", ".")
    if contact["channel"] == "hotline" and said == 0:
        return {"say": f"Dạ máy giá {price}đ, giao về {ADDRESS}, thanh toán COD, anh đồng ý em lên đơn nhé?",
                "end_call": False}
    return {"say": f"Dạ máy giá {price}đ ạ.", "end_call": False}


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
            self.assertTrue(second["turns"][3]["tool_calls"][0]["result"]["order_id"].startswith("OD"))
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

            # --redo: the old sessions move to logs/archive/<run>/, outside what the gates read.
            run_batch(SOURCE_ROOT, out, {"customer": [customer], "agent": [agent]}, seed=7, journey_ids=["J001"], redo=True)
            archived = list((out / "logs" / "archive").glob("*/S00*.json"))
            self.assertEqual(sorted(p.name for p in archived), ["S001.json", "S002.json"])
            self.assertEqual(len((out / "S001-S020.jsonl").read_text().splitlines()), 2)
            self.assertEqual(len(list(out.glob("*/S*.json"))), 2)

    def test_rerun_starts_from_a_clean_mock_world(self) -> None:
        customer, agent = FakeLLM("openai", _customer), FakeLLM("gemini", _agent)
        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [customer], "agent": [agent]}, seed=0, journey_ids=["J001"])
            start = len(agent.prompts)
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [customer], "agent": [agent]}, seed=0, journey_ids=["J001"],
                      redo=True)
        self.assertTrue(any('"order_id": "OD6' in p for p in agent.prompts[:start]))  # first run ordered in call_2
        self.assertNotIn("OD6", agent.prompts[start])  # call_1 of the rerun does not see that order

    def test_customer_cannot_lose_patience_before_the_agent_speaks(self) -> None:
        def impatient_opener(payload: dict, prompt: str) -> dict:
            if not payload["conversation"]:  # opening turn: the model mislabels its own questions as re-asks
                slots = [{"slot": f"s{i}", "kind": "open"} for i in range(6)]
                return {"say": "Alo em, giá với diện tích phòng còn đúng không?", "events": {"reasked_slots": slots}}
            return _customer(payload, prompt)

        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", impatient_opener)],
                                               "agent": [FakeLLM("gemini", _agent)]}, seed=0, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S001.json").read_text())
        self.assertEqual(record["turns"][1]["speaker"], "A")
        self.assertEqual(record["turns"][0]["events"]["reasked_slots"], [])

    def test_buying_customer_with_wrong_event_labels_still_reaches_the_order(self) -> None:
        def mislabelling(payload: dict, prompt: str) -> dict:  # C tags every turn as a conflict, as S090 / S136 did
            reply = _customer(payload, prompt)
            return {**reply, "events": {"price_conflict": True, "reasked_slots": [{"slot": "gia", "kind": "open"}]}}

        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", mislabelling)],
                                               "agent": [FakeLLM("gemini", _agent)]}, seed=0, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S002.json").read_text())
        self.assertEqual(record["outcome"], "chot_don")
        self.assertLessEqual(record["simulator_log"]["patience_trace"][-1], 0)  # still recorded

    def test_fabricated_price_is_flagged(self) -> None:
        def lying_agent(_payload: dict, _prompt: str) -> dict:
            return {"say": "Dạ máy đang giảm còn 3.990.000đ ạ."}

        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", _customer)], "agent": [FakeLLM("gemini", lying_agent)]},
                      seed=0, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S001.json").read_text())
            self.assertTrue(any("3.990.000" in warning for warning in record["warnings"]))


    def test_session_closes_after_order_even_if_customer_keeps_talking(self) -> None:
        def chatty_customer(payload: dict, _prompt: str) -> dict:
            if not payload["conversation"]:  # gives the address itself: the mock world holds no earlier order
                return {"say": f"Alo em, AirPure X giá sao, giao về {ADDRESS} nhé.", "events": {}}
            return {"say": "Ok em.", "events": {}}

        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", chatty_customer)], "agent": [FakeLLM("gemini", _agent)]},
                      seed=0, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S002.json").read_text())
            self.assertEqual((record["outcome"], record["ended_by"]), ("chot_don", "customer"))
            # C opens, A reads back, C agrees, A creates the order, C gets CLOSING_CUSTOMER_TURNS more turn
            # (no goodbye) and A answers it once.
            self.assertEqual(sum(1 for turn in record["turns"] if turn["speaker"] == "C"), 3)
            self.assertEqual(record["turns"][-1]["speaker"], "A")

    def test_customer_answers_a_closing_question_once(self) -> None:
        def chatty_customer(payload: dict, _prompt: str) -> dict:
            if not payload["conversation"]:
                return {"say": f"Alo em, AirPure X giá sao, giao về {ADDRESS} nhé.", "events": {}}
            return {"say": "Ok em.", "events": {}}

        def asking_agent(payload: dict, prompt: str) -> dict:
            reply = _agent(payload, prompt)
            if reply.get("say"):
                reply["say"] = reply["say"].rstrip() + " Chị cần em hỗ trợ gì thêm không ạ?"
            return reply

        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", chatty_customer)],
                                               "agent": [FakeLLM("gemini", asking_agent)]}, seed=0, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S002.json").read_text())
            # Same call as above, but the agent's last word asks something: the customer answers once more.
            self.assertEqual(sum(1 for turn in record["turns"] if turn["speaker"] == "C"), 4)
            self.assertEqual(record["turns"][-1]["speaker"], "A")

    def test_order_before_read_back_is_blocked(self) -> None:
        def eager_agent(payload: dict, _prompt: str) -> dict:
            contact = payload["incoming_contact"]
            if not payload["tool_results_this_turn"]:
                return {"tool_calls": [{"name": "order.create", "args": {
                    "customer_phone": contact["channel_identity"], "sku": "SKU-AP-X", "qty": 1, "payment": "COD"}}]}
            return {"say": "Dạ anh cho em xin địa chỉ giao hàng ạ.", "end_call": False}

        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", _customer)], "agent": [FakeLLM("gemini", eager_agent)]},
                      seed=0, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S002.json").read_text())
        self.assertFalse([c for t in record["turns"] for c in t.get("tool_calls") or [] if c["name"] == "order.create"])
        blocked = [w for w in record["warnings"] if w.startswith("blocked order.create")]
        self.assertTrue(blocked and "stock_unchecked" in blocked[0] and "address" in blocked[0])

    def test_order_to_an_address_nobody_gave_is_blocked(self) -> None:
        def inventing_agent(payload: dict, _prompt: str) -> dict:
            contact = payload["incoming_contact"]
            if not payload["tool_results_this_turn"]:
                return {"tool_calls": [{"name": "order.create", "args": {
                    "customer_phone": contact["channel_identity"], "sku": "SKU-AP-X", "qty": 1, "payment": "COD",
                    "address": "9 ngõ 165 Cầu Giấy, Hà Nội"}}]}
            return {"say": "Dạ anh cho em xin địa chỉ giao hàng ạ.", "end_call": False}

        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", _customer)], "agent": [FakeLLM("gemini", inventing_agent)]},
                      seed=0, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S002.json").read_text())
        self.assertTrue(any("address_unknown" in w for w in record["warnings"]))

    def test_price_from_last_session_must_be_quoted_again(self) -> None:
        def remembering_agent(payload: dict, _prompt: str) -> dict:
            results = payload["tool_results_this_turn"]
            if any(r["result"].get("note") == "customer_hung_up" for r in results):
                return {"say": "Dạ.", "end_call": True}
            if payload["previous_sessions"] and not results:
                return {"say": "Dạ máy vẫn 4.890.000đ như hôm trước ạ.", "end_call": False}
            if payload["previous_sessions"] and results[-1]["name"] == "system.check":
                return {"tool_calls": [{"name": "pricing.get_quote", "args": {"sku": "SKU-AP-X"}}]}
            if not results:
                return {"tool_calls": [{"name": "pricing.get_quote", "args": {"sku": "SKU-AP-X"}}]}
            price = f"{results[-1]['result']['final_price_vnd']:,}".replace(",", ".")
            return {"say": f"Dạ em vừa tra, máy giá {price}đ ạ.", "end_call": False}

        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", _customer)], "agent": [FakeLLM("gemini", remembering_agent)]},
                      seed=0, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S002.json").read_text())
        first_reply = record["turns"][1]
        self.assertEqual([c["name"] for c in first_reply["tool_calls"]], ["pricing.get_quote"])
        self.assertIn("em vừa tra", first_reply["text"])
        self.assertTrue(any(w.startswith("blocked stale price") for w in record["warnings"]))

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
            self.assertEqual(record["outcome"], "tu_choi")  # BTC's 4 values only; the hard gate mua_no_order redoes it
            self.assertIn("customer decided mua but no successful order.create", record["warnings"])

    def test_callback_after_hang_up_is_booked_once(self) -> None:
        def hanging_up_customer(payload: dict, _prompt: str) -> dict:
            if not payload["conversation"]:
                return {"say": "Máy này giá bn em?", "events": {}}
            return {"say": "Ok để chị xem thêm rồi gọi lại sau nhé.", "events": {}, "end_call": True, "decision": "hen_lai"}

        def booking_agent(payload: dict, _prompt: str) -> dict:
            if any(r["result"].get("note") == "customer_hung_up" for r in payload["tool_results_this_turn"]) or \
                    any(r["name"] == "schedule.callback" for r in payload["tool_results_this_turn"]):
                contact = payload["incoming_contact"]
                return {"tool_calls": [{"name": "schedule.callback",
                                        "args": {"customer_phone": contact["channel_identity"], "callback_at": "2026-10-16T10:00"}}]}
            return {"say": "Dạ máy giá 4.890.000đ ạ.", "end_call": False}

        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", hanging_up_customer)], "agent": [FakeLLM("gemini", booking_agent)]},
                      seed=0, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S001.json").read_text())
            booked = [c for t in record["turns"] for c in t.get("tool_calls") or [] if c["name"] == "schedule.callback"]
            self.assertEqual(len(booked), 1)
            self.assertEqual(record["outcome"], "hen_goi_lai")

    def test_repeated_turns_are_sent_back_once(self) -> None:
        line = "Em chưa trả lời câu chị hỏi về phí giao hàng về Đà Nẵng."
        no_info = "Dạ em chưa có thông tin phí giao hàng về Đà Nẵng trong hệ thống ạ."

        def repeating_customer(payload: dict, _prompt: str) -> dict:
            said = sum(1 for turn in payload["conversation"] if turn["speaker"] == "C")
            if payload.get("luu_y"):
                return {"say": "Thôi để chị xem lại.", "events": {}, "end_call": True}
            if said == 0:
                return {"say": "Phí giao về Đà Nẵng bao nhiêu em?", "events": {}}
            return {"say": line, "events": {}}

        def repeating_agent(payload: dict, _prompt: str) -> dict:
            if any(r["result"].get("error") == "repeated_reply" for r in payload["tool_results_this_turn"]):
                return {"say": "Dạ chị muốn em ghi nhận rồi hẹn báo lại phí giao cho chị không ạ?", "end_call": False}
            return {"say": no_info, "end_call": False}

        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", repeating_customer)], "agent": [FakeLLM("gemini", repeating_agent)]},
                      seed=0, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S001.json").read_text())
            agent_texts = [t["text"] for t in record["turns"] if t["speaker"] == "A"]
            self.assertEqual(agent_texts.count(no_info), 1)
            self.assertIn("blocked agent reply repeating an earlier turn", record["warnings"])
            self.assertIn("blocked customer turn repeating an earlier turn", record["warnings"])
            self.assertEqual(record["turns"][-1]["text"], "Thôi để chị xem lại.")
            self.assertEqual(record["outcome"], "tu_choi")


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


class BasketTest(unittest.TestCase):
    def test_orders_short_of_the_read_back_total_are_reported_to_the_agent(self) -> None:
        from simulator.generation.conversation_loop import _basket_short
        from simulator.types import ToolCall

        read_back = "Dạ em đọc lại đơn: xe đẩy, máy hút sữa, máy tiệt trùng, máy hâm sữa, tổng 11.860.000đ, COD ạ."
        one = [ToolCall(name="order.create", args={}, result={"order_id": "OD1", "total_vnd": 3490000})]
        self.assertEqual(_basket_short(read_back, one), {"read_back_total_vnd": 11860000, "orders_total_vnd": 3490000})
        rest = [ToolCall(name="order.create", args={}, result={"order_id": f"OD{i}", "total_vnd": v})
                for i, v in enumerate((5990000, 1890000, 490000), start=2)]
        self.assertIsNone(_basket_short(read_back, one + rest))


class OrderRulesTest(unittest.TestCase):
    def test_stock_must_be_checked_before_the_read_back(self) -> None:
        from simulator.order_rules import order_not_ready

        args = {"sku": "SKU-AP-X", "qty": 1, "price_vnd": 4890000, "payment": "COD", "address": "12 Lê Lợi, Quận 1"}
        read_back = "Dạ em đọc lại: AirPure X 4.890.000đ, giao về 12 Lê Lợi, Quận 1, COD ạ?"
        self.assertEqual(order_not_ready(args, read_back, checked=set()), ["stock_unchecked"])
        self.assertEqual(order_not_ready(args, read_back, checked={"SKU-AP-X"}), [])

    def test_total_may_use_the_quantity_that_was_quoted(self) -> None:
        from simulator.order_rules import wrong_total

        calls = [{"name": "pricing.get_quote", "args": {"sku": "SKU-FAN-SEN", "qty": 4},
                  "result": {"final_price_vnd": 590000}},
                 {"name": "pricing.get_quote", "args": {"sku": "SKU-AF-XM", "qty": 1},
                  "result": {"final_price_vnd": 1590000}}]
        self.assertIsNone(wrong_total("4 cái quạt là 2.360.000đ, nồi 1.590.000đ, tổng 3.950.000đ ạ.", calls))
        self.assertEqual(wrong_total("tổng 3.960.000đ ạ.", calls), 3960000)

    def test_read_back_total_may_include_shipping(self) -> None:
        from simulator.order_rules import basket_matches

        self.assertTrue(basket_matches(1795000, 1770000))  # 3 fans + 25.000đ inner-city shipping (VC-02)
        self.assertFalse(basket_matches(1819000, 1521000))  # a second item was never ordered

    def test_total_found_after_a_count(self) -> None:
        from simulator.order_rules import read_back_total

        self.assertEqual(read_back_total("Dạ 2 đơn, giao về 120 Lý Tự Trọng, tổng cả 2 đơn vẫn 11.860.000đ ạ."), 11860000)
        self.assertIsNone(read_back_total("Dạ tổng 2 món. Giá mỗi món 590.000đ ạ."))

    def test_handoff_without_cue_is_blocked(self) -> None:
        def transferring_agent(payload: dict, _prompt: str) -> dict:
            if not payload["tool_results_this_turn"]:
                return {"tool_calls": [{"name": "handoff.transfer", "args": {"escalation_reason": "gia"}}]}
            return {"say": "Dạ giá hiện tại là giá đúng của hệ thống ạ.", "end_call": False}

        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", _customer)], "agent": [FakeLLM("gemini", transferring_agent)]},
                      seed=0, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S002.json").read_text())
        self.assertFalse([c for t in record["turns"] for c in t.get("tool_calls") or [] if c["name"] == "handoff.transfer"])
        self.assertTrue(any(w.startswith("blocked handoff.transfer") for w in record["warnings"]))

    def test_product_ordered_in_an_earlier_call_is_a_duplicate(self) -> None:
        from simulator.quality_report import duplicate_orders

        def call(sid: str) -> dict:
            return {"turns": [{"turn_id": f"{sid}-T002", "speaker": "A", "text": "", "tool_calls": [
                {"name": "order.create", "args": {"sku": "SKU-AP-Y"}, "result": {"order_id": f"OD{sid}"}}]}]}

        self.assertEqual(duplicate_orders(call("S063"), [call("S061")]), ["S063-T002: SKU-AP-Y ordered again"])
        self.assertEqual(duplicate_orders(call("S061")), [])

    def test_same_order_change_twice_is_one_key(self) -> None:
        from simulator.order_rules import update_key

        first = {"order_id": "OD600002", "action": "update_address", "reason": "đổi sang 12 Láng Hạ"}
        again = {"order_id": "OD600002", "action": "update_address", "reason": "khách xác nhận 12 Láng Hạ"}
        self.assertEqual(update_key(first), update_key(again))
        self.assertNotEqual(update_key(first), update_key({**first, "order_id": "OD600003"}))


class ProductPriceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from simulator.order_rules import Catalog

        products = json.loads((SOURCE_ROOT / "catalog" / "products.json").read_text(encoding="utf-8"))["products"]
        cls.catalog = Catalog(products)

    def wrong(self, text: str, calls: list | None = None) -> list:
        from simulator.order_rules import misattributed_prices

        return misattributed_prices(text, self.catalog, calls or [])

    def test_another_products_price_is_flagged(self) -> None:
        # S146 before regeneration: the Combi Sugocal price said for the Joie Pact.
        self.assertEqual(self.wrong("Dạ xe Joie Pact là 6.790.000đ ạ."), [("joie pact", 6790000)])

    def test_prices_bound_to_their_own_products_pass(self) -> None:
        self.assertEqual(self.wrong("Dạ Combi 6.790.000đ, còn Joie Pact 3.490.000đ ạ."), [])
        self.assertEqual(self.wrong("Dạ em đọc lại: xe Joie Pact 3.490.000đ, máy hâm sữa Fatz 490.000đ, "
                                    "tổng 3.980.000đ ạ."), [])
        self.assertEqual(self.wrong("Combo AirPure Y + 2 màng lọc giá 6.390.000đ ạ."), [])
        self.assertEqual(self.wrong("Màng lọc thay thế riêng cho AirPure Pro giá 990.000đ ạ."), [])
        self.assertEqual(self.wrong("AirPure X dùng màng lọc thay thế 690.000đ ạ."), [])

    def test_total_must_add_up_from_this_sessions_quotes(self) -> None:
        from simulator.order_rules import wrong_total

        # J062: breast pump, sterilizer, bottle warmer, Joie Pact (the customer dropped the Combi).
        quotes = [{"name": "pricing.get_quote", "args": {"sku": sku}, "result": {"sku": sku, "final_price_vnd": price}}
                  for sku, price in [("SKU-MB-PUMP2", 5990000), ("SKU-MB-STER", 1890000), ("SKU-MB-MON", 490000),
                                     ("SKU-MB-STR1", 3490000)]]
        self.assertIsNone(wrong_total("Dạ tổng cả 4 đơn là 11.860.000đ ạ.", quotes))
        self.assertIsNone(wrong_total("Dạ tổng 11.885.000đ, đã gồm 25.000đ phí ship ạ.", quotes))
        self.assertEqual(wrong_total("Dạ tổng vẫn 15.160.000đ ạ.", quotes), 15160000)  # the old Combi basket
        self.assertEqual(wrong_total("Dạ tổng còn 14.960.000đ ạ.", quotes), 14960000)

    def test_quoted_price_counts_for_its_product(self) -> None:
        quote = {"name": "pricing.get_quote", "args": {"sku": "SKU-AP-X"},
                 "result": {"sku": "SKU-AP-X", "list_price_vnd": 4890000, "final_price_vnd": 4290000}}
        self.assertEqual(self.wrong("Dạ AirPure X sau giảm còn 4.290.000đ ạ.", [quote]), [])
        self.assertEqual(self.wrong("Dạ AirPure X sau giảm còn 4.290.000đ ạ."), [("airpure x", 4290000)])

    def test_old_price_stays_stale_until_that_product_is_quoted(self) -> None:
        from simulator.order_rules import amounts_by_product, quoted_products, stale_amounts

        def quote(sku: str, final: int) -> dict:
            return {"name": "pricing.get_quote", "args": {"sku": sku}, "result": {"sku": sku, "final_price_vnd": final}}

        by_product = amounts_by_product([quote("SKU-MB-STR2", 6111000)], self.catalog)
        text = "Dạ xe vẫn 6.111.000đ như hôm trước ạ."
        other = quoted_products([quote("SKU-MB-STR1", 3490000)], self.catalog)
        same = quoted_products([quote("SKU-MB-STR2", 6111000)], self.catalog)
        self.assertEqual(stale_amounts(text, {6111000}, True, by_product, other), [6111000])
        self.assertEqual(stale_amounts(text, {6111000}, True, by_product, same), [])
        # An amount tied to no product (a total) keeps the old rule: stale only before any quote.
        self.assertEqual(stale_amounts("Tổng 9.601.000đ ạ.", {9601000}, False, by_product), [9601000])
        self.assertEqual(stale_amounts("Tổng 9.601.000đ ạ.", {9601000}, True, by_product), [])

    def test_agent_must_fix_a_price_said_for_the_wrong_product(self) -> None:
        def mixing_agent(payload: dict, _prompt: str) -> dict:
            results = payload["tool_results_this_turn"]
            if any(r["result"].get("note") == "customer_hung_up" for r in results):
                return {"say": "Dạ.", "end_call": True}
            if not results:
                return {"say": "Dạ AirPure X giá 5.200.000đ ạ.", "end_call": False}  # the AirPure Y price
            if results[-1]["result"].get("error") == "wrong_product_price":
                return {"tool_calls": [{"name": "pricing.get_quote", "args": {"sku": "SKU-AP-X"}}]}
            if results[-1]["result"].get("error") == "repeated_reply":
                return {"say": "Dạ anh cần em hỗ trợ thêm gì không ạ?", "end_call": False}
            price = f"{results[-1]['result']['final_price_vnd']:,}".replace(",", ".")
            return {"say": f"Dạ AirPure X giá {price}đ ạ.", "end_call": False}

        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", _customer)], "agent": [FakeLLM("gemini", mixing_agent)]},
                      seed=0, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S001.json").read_text())
        first_reply = record["turns"][1]
        self.assertNotIn("5.200.000", first_reply["text"])
        self.assertEqual([c["name"] for c in first_reply["tool_calls"]], ["pricing.get_quote"])
        self.assertTrue(any(w.startswith("blocked price said for the wrong product") for w in record["warnings"]))


class DoneClaimTest(unittest.TestCase):
    def test_change_announced_before_its_tool_ran(self) -> None:
        from simulator.order_rules import unbacked_claims

        s132 = "Dạ em đã ghi nhận đổi địa chỉ sang 12 Láng Hạ, Đống Đa, Hà Nội cho đơn OD600004 rồi anh ạ."
        self.assertEqual(unbacked_claims(s132, set()), ["order.update"])
        self.assertEqual(unbacked_claims(s132, {"order.update"}), [])
        self.assertEqual(unbacked_claims("Dạ em lên đơn rồi ạ.", set()), ["order.create"])
        self.assertEqual(unbacked_claims("Dạ em đã ghi lịch 10 giờ sáng thứ Sáu ạ.", set()), ["schedule.callback"])

    def test_basket_edits_and_handoffs_are_not_order_changes(self) -> None:
        from simulator.order_rules import unbacked_claims

        for text in ("Dạ em đã đổi sang size L màu be cho anh rồi ạ, giá vẫn 690.000đ.",
                     "Dạ em đã chuyển yêu cầu sang dược sĩ rồi ạ.",
                     "Dạ em đổi sang Joie Pact rồi anh nhé."):
            self.assertEqual(unbacked_claims(text, set()), [], text)

    def test_agent_must_call_the_tool_before_saying_it_is_done(self) -> None:
        def eager_agent(payload: dict, _prompt: str) -> dict:
            results = payload["tool_results_this_turn"]
            if payload["previous_sessions"] and not results:
                return {"say": "Dạ em đã đặt lịch gọi lại cho anh rồi ạ.", "end_call": False}
            if results and results[-1]["name"] == "system.check":
                return {"say": "Dạ anh tiện nghe máy lúc mấy giờ ạ?", "end_call": False}
            return _agent(payload, _prompt)

        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", _customer)], "agent": [FakeLLM("gemini", eager_agent)]},
                      seed=0, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S002.json").read_text())
        self.assertNotIn("đã đặt lịch", record["turns"][1]["text"])
        self.assertTrue(any(w.startswith("blocked done-claim") for w in record["warnings"]))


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

        chunks = plan_chunks(read_customer_journey())
        self.assertEqual(
            [c["name"] for c in chunks],
            ["S001-S020", "S021-S040", "S041-S060", "S061-S081", "S082-S102", "S103-S122", "S123-S142", "S143-S162",
             "S163-S183", "S184-S204", "S205-S224", "S225-S246", "S247-S267", "S268-S287", "S288-S312",
             "S313-S326", "S327-S347", "S348-S365"],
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

    def test_patience_zero_ends_the_call_only_in_m2_spec_mode_and_timeout_always(self) -> None:
        self.assertIsNone(CustomerState.start(1).apply({"price_conflict": True}))  # generation follows customer_goal
        self.assertEqual(CustomerState.start(1, stop_on_patience=True).apply({"price_conflict": True}), "patience_exhausted")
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


def _customer_asks_safety_then_defers(payload: dict, prompt: str) -> dict:
    if not payload["conversation"]:
        return {"say": "Alo em, máy lọc AirPure X chạy UV có an toàn cho trẻ nhỏ không?", "events": {}}
    return _customer_defers(payload, prompt)


def _agent_hands_off_then_books(payload: dict, prompt: str) -> dict:
    said = sum(1 for turn in payload["conversation"] if turn["speaker"] == "C")
    if said == 1 and not payload["tool_results_this_turn"]:
        phone = payload["incoming_contact"]["channel_identity"]
        return {"tool_calls": [{"name": "handoff.transfer", "args": {"brief": {
            "customer_phone": phone, "customer_name": "Khoa", "escalation_reason": "an toàn UV cho trẻ nhỏ",
            "conversation_summary": "khách hỏi UV", "product_advised": "SKU-AP-X", "price_quoted_vnd": 0,
            "open_questions": ["UV có an toàn cho trẻ nhỏ không"], "next_action": "nhân viên gọi lại",
            "generated_at": "2026-10-15T09:00"}}}]}
    if said == 1:
        return {"say": "Dạ phần an toàn em đã chuyển nhân viên phụ trách ạ.", "end_call": False}
    return _agent_books_after_hangup(payload, prompt)


class HandoffThenCallbackTest(unittest.TestCase):
    def test_callback_is_booked_after_hang_up_even_after_a_handoff(self) -> None:
        customer = FakeLLM("openai", _customer_asks_safety_then_defers)
        agent = FakeLLM("gemini", _agent_hands_off_then_books)
        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [customer], "agent": [agent]}, seed=1, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S002.json").read_text())
        names = [c["name"] for t in record["turns"] for c in t.get("tool_calls") or [] if "error" not in c["result"]]
        self.assertIn("handoff.transfer", names)
        self.assertEqual(record["turns"][-1]["tool_calls"][0]["name"], "schedule.callback")


def _customer_reopens(payload: dict, _prompt: str) -> dict:
    """Asks, defers, gives an hour, then buys after all (S124)."""
    said = sum(1 for turn in payload["conversation"] if turn["speaker"] == "C")
    script = [({"say": "Alo em, máy lọc không khí AirPure X giá bao nhiêu?"}, None),
              ({"say": "Để anh xem thêm đã nhé."}, "hen_lai"),
              ({"say": "Chiều mai 3 giờ em gọi anh nhé."}, "hen_lai"),
              ({"say": f"Thôi vợ anh đồng ý rồi, chốt luôn cho anh, giao về {ADDRESS}, COD nhé."}, "mua"),
              ({"say": "Ừ đúng rồi, lên đơn đi em."}, "mua")]
    if said < len(script):
        reply, decision = script[said]
        return {**reply, "events": {}, "decision": decision}
    return {"say": "Ok em, cảm ơn em.", "events": {}, "end_call": True, "decision": "mua"}


def _agent_follows(payload: dict, _prompt: str) -> dict:
    results, contact = payload["tool_results_this_turn"], payload["incoming_contact"]
    last = next(t["text"] for t in reversed(payload["conversation"]) if t["speaker"] == "C")
    if "giá bao nhiêu" in last:
        if not results:
            return {"tool_calls": [{"name": "pricing.get_quote", "args": {"sku": "SKU-AP-X"}},
                                   {"name": "inventory.check", "args": {"sku": "SKU-AP-X"}}]}
        return {"say": "Dạ máy giá 4.890.000đ ạ."}
    if "xem thêm" in last:
        return {"say": "Dạ anh cho em xin khung giờ để em gọi lại nhé?"}
    if "3 giờ" in last:
        if not results:
            return {"tool_calls": [{"name": "schedule.callback", "args": {
                "customer_phone": contact["channel_identity"], "callback_at": "2026-10-16T15:00"}}]}
        return {"say": "Dạ em đã đặt lịch 15:00 chiều mai ạ."}
    if "chốt luôn" in last:
        return {"say": f"Dạ em đọc lại: AirPure X 4.890.000đ, giao về {ADDRESS}, thanh toán COD, anh xác nhận nhé?"}
    if "lên đơn" in last:
        if not results:
            return {"tool_calls": [{"name": "order.create", "args": {
                "customer_phone": contact["channel_identity"], "sku": "SKU-AP-X", "qty": 1, "price_vnd": 4890000,
                "payment": "COD", "address": ADDRESS}}]}
        return {"say": "Dạ em đã lên đơn rồi ạ."}
    return {"say": "Dạ em cảm ơn anh ạ.", "end_call": False}


class ReopenToBuyTest(unittest.TestCase):
    def test_customer_who_buys_after_booking_a_callback_gets_the_order(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", _customer_reopens)],
                                               "agent": [FakeLLM("gemini", _agent_follows)]}, seed=0, journey_ids=["J001"])
            record = json.loads((Path(tmp) / "S001-S020/S001.json").read_text())  # S002 would order it again
        names = [c["name"] for t in record["turns"] for c in t.get("tool_calls") or []]
        self.assertIn("schedule.callback", names)
        self.assertEqual(record["outcome"], "chot_don")
