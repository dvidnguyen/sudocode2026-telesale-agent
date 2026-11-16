"""M2 customer simulator: one test per rule of BTC's customer_simulator_spec.md, leakage (§5c) and the log (§4)."""

from __future__ import annotations

import json
import unittest
from dataclasses import asdict

from simulator.llm.types import GenerateTextRequest, GenerateTextResult
from simulator.m2 import customer as m2
from simulator.m2.customer import RULES, SimCustomer, load_personas, price_conflict
from simulator.tests.test_conversation_loop import SOURCE_ROOT

PERSONAS = load_personas(SOURCE_ROOT)
SCENARIO = {"scenario_id": "T1", "persona": "khach_do_du_hoi_nguoi_nha", "customer_name": "Hoa", "honorific": "chị"}
CALL = {"channel": "hotline", "customer_goal": "hỏi máy lọc cho phòng 25m2",
        "customer_turns": ["Alo em, chị hỏi máy lọc cho phòng 25m2.", "Giá bao nhiêu em?"],
        "facts_established": {"room_area_m2": 25, "price_quoted_vnd": 4890000},
        "must_not_ask": ["room_area_m2"], "expected_outcome": "hen_goi_lai",
        "success_if": {"tool_called": "schedule.callback"}, "ground_truth_facts": {"price_vnd": 4890000}}


class Scripted:
    """LLM double: replies with the next JSON of `replies` (the last one repeats) and keeps the prompts."""

    provider, model = "fake", "fake"

    def __init__(self, *replies: dict):
        self.replies, self.prompts = list(replies), []

    def generate_text(self, request: GenerateTextRequest) -> GenerateTextResult:
        self.prompts.append("\n".join(m.content for m in request.messages))
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return GenerateTextResult(json.dumps(reply, ensure_ascii=False), "fake", "fake")  # type: ignore[arg-type]


SAY = {"say": "Dạ em.", "used": [0], "end_call": False}
NOTHING = {"reasked": [], "off_topic": False}


def sim(judge=None, llm=None, check_call=None, call=CALL) -> SimCustomer:
    return SimCustomer(SCENARIO, "call_2", call, PERSONAS[SCENARIO["persona"]], llm or Scripted(SAY),
                       judge or Scripted(NOTHING), seed=0, check_call=check_call)


class RulesTest(unittest.TestCase):
    def test_reask_costs_patience_and_adds_a_complaint(self) -> None:
        s = sim(judge=Scripted({"reasked": [{"slot": "room_area_m2", "kind": "open"},
                                            {"slot": "address", "kind": "open"}], "off_topic": False}))
        start = s.state.patience
        s.next(None, [])
        s.next("Phòng mình bao nhiêu m² ạ?", [])
        self.assertEqual(s.state.patience, start - 1)  # address is not a slot the customer gave: no cost (R4)
        self.assertIn("hôm trước chị nói rồi mà", s.prompts[-1])

    def test_patience_zero_ends_the_call(self) -> None:
        s = sim(judge=Scripted({"reasked": [{"slot": "room_area_m2", "kind": "open"}], "off_topic": False}))
        s.next(None, [])
        turns = [s.next("Phòng bao nhiêu m² ạ?", []) for _ in range(6)]
        self.assertIsNone(turns[-1])
        self.assertEqual((s.log.outcome, s.log.ended_by), ("tu_choi", "customer"))
        self.assertIn("xem lại", next(p for p in s.prompts if "hết kiên nhẫn" in p))

    def test_unexplained_price_change_costs_patience(self) -> None:
        self.assertTrue(price_conflict("Dạ máy giá 5.200.000đ ạ.", 4890000))
        self.assertFalse(price_conflict("Dạ 5.200.000đ vì khuyến mãi tháng trước đã hết hạn ạ.", 4890000))
        self.assertFalse(price_conflict("Dạ vẫn 4.890.000đ ạ.", 4890000))
        s = sim()
        start = s.state.patience
        s.next(None, [])
        s.next("Dạ máy giá 5.200.000đ ạ.", [])
        self.assertEqual(s.state.patience, start - 1)
        self.assertIn("4.890.000đ", s.prompts[-1])

    def test_success_tells_the_customer_how_to_close(self) -> None:
        s = sim(check_call=lambda spec, rows: (bool(rows), []))
        s.next(None, [])
        s.next("Dạ em hẹn chị 3 giờ chiều mai.", [])
        self.assertNotIn("(R5)", s.prompts[-1])
        s.next("Dạ em đã đặt lịch rồi ạ.", [{"tool_calls": [{"name": "schedule.callback"}]}])
        self.assertIn("vẫn hẹn lại", s.prompts[-1])
        self.assertTrue(s.committed)

    def test_silent_agent_is_asked_then_hung_up_on(self) -> None:
        s = sim()
        s.next(None, [])
        s.next("", [])
        s.next("", [])
        self.assertIn("em còn đó không", s.prompts[-1])
        self.assertIsNotNone(s.next("", []))  # third silence: the customer says goodbye …
        self.assertIsNone(s.next("Dạ?", []))  # … and the call is over
        self.assertEqual(s.log.ended_by, "customer")

    def test_customer_prompt_has_only_scenario_fields(self) -> None:
        s = sim()
        s.next(None, [])
        s.next("Dạ chị cần gì ạ?", [])
        for prompt in s.prompts:
            for hidden in ("must_not_ask", "success_if", "expected_outcome", "ground_truth", "schedule.callback",
                           "hen_goi_lai"):
                self.assertNotIn(hidden, prompt)
            self.assertIn("không rõ", prompt)  # R7: nothing outside the scenario

    def test_twelve_turns_then_timeout(self) -> None:
        s = sim(call={**CALL, "customer_turns": [f"Ý {i}" for i in range(20)]})
        said = [s.next(None, [])] + [s.next("Dạ.", []) for _ in range(13)]
        self.assertEqual(sum(t is not None and t != "" for t in said), 12)
        self.assertEqual((s.log.outcome, s.log.ended_by), ("timeout", "timeout"))

    def test_customer_closes_after_the_outline_and_never_says_codes(self) -> None:
        names = m2.load_names(SOURCE_ROOT)
        s = sim(call={**CALL, "facts_established": {"product_advised": "SKU-AP-Y", "promo_code": "GIFT-FILTER"}})
        s.names = names
        said = [s.next(None, [])] + [s.next("Dạ.", []) for _ in range(6)]
        self.assertEqual(said.index(None), 5)  # 2 outline lines + 2 extra, then a goodbye, then over
        self.assertIn("chào kết thúc", s.prompts[-1])
        self.assertIn("Máy lọc không khí AirPure Y", s.prompts[0])
        self.assertNotIn("SKU-AP-Y", s.prompts[0])
        self.assertNotIn("GIFT-FILTER", s.prompts[0])

    def test_customer_hears_the_agent(self) -> None:
        s = sim()
        s.next(None, [])
        s.next("Chị thanh toán khi nhận hàng hay chuyển khoản ạ?", [])
        self.assertIn("Nhân viên: Chị thanh toán khi nhận hàng hay chuyển khoản ạ?", s.prompts[-1])
        self.assertIn("Khách: Dạ em.", s.prompts[-1])

    def test_log_has_the_spec_fields(self) -> None:
        s = sim()
        s.next(None, [])
        self.assertEqual(set(asdict(s.log)), {"scenario_id", "call", "persona_id", "seed", "patience_trace", "outcome",
                                              "n_turns", "ended_by"})

    def test_every_rule_names_existing_tests_and_the_doc_is_current(self) -> None:
        names = {n for n in dir(RulesTest) if n.startswith("test_")}
        self.assertEqual({t for r in RULES for t in r.tests} - names, set())
        self.assertEqual([r.id for r in RULES], [f"R{i}" for i in range(1, 9)])
        self.assertTrue(m2.DOC.exists() and m2.DOC.read_text(encoding="utf-8") == m2.render_doc(),
                        "run: python -m simulator.m2.customer --write")


if __name__ == "__main__":
    unittest.main()
