"""What A and C are given (simulator/role_inputs.py), checked on real journey plan rows."""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

from simulator import role_inputs
from simulator.agent_tools import CATEGORIES, TOOL_SIGNATURES, AgentToolRunner, reset_tool_state
from simulator.replay import replay_failures
from simulator.context_loader import build_simulation_context, load_agent_knowledge, load_mock_tools, read_customer_journey
from simulator.generation.batch_run import check_call_brief, run_batch
from simulator.generation.conversation_loop import GenerationError
from simulator.prompt_builder import CUSTOMER_BEATS, NOT_CUSTOMER_BEATS, build_messages_for_role
from simulator.quality_report import HARD
from simulator.types import ConversationTurn, ToolCall
from simulator.tests.test_conversation_loop import ADDRESS, SOURCE_ROOT, FakeLLM, _agent, _customer

ROWS = {row["session_id"]: row for row in read_customer_journey(SOURCE_ROOT)}
MEMORY = [{"session_id": "S000", "channel": "hotline", "call_date": "2026-10-01", "outcome": "hen_goi_lai",
           "turns": [{"speaker": "C", "text": "alo em"}], "tool_facts": []}]


# One exchange so far: the agent looked up a price before answering.
TURNS = [ConversationTurn("T1", "C", "Alo em, giá sao em?"),
         ConversationTurn("T2", "A", "Dạ em báo giá ạ.", tool_calls=(
             ToolCall("pricing.get_quote", {"sku": "SKU-AP-X"}, {"final_price_vnd": 4890000}),))]


def _messages(session_id: str, role: str) -> list:
    reset_tool_state(load_mock_tools(SOURCE_ROOT))
    context = build_simulation_context(ROWS[session_id], SOURCE_ROOT)
    return build_messages_for_role(role, context, TURNS, customer_state={"mood": "Bình thường."},  # type: ignore[arg-type]
                                   previous_sessions=MEMORY)


def _prompt(session_id: str, role: str) -> tuple[str, dict]:
    """(whole prompt text, Context JSON) the role gets after TURNS in `session_id`."""
    messages = _messages(session_id, role)
    payload = json.loads(messages[-1].content.split("Context JSON:\n", 1)[1])
    return "\n".join(m.content for m in messages), payload


def _test_names() -> set[str]:
    files = [*Path(__file__).parent.glob("test_*.py"), *(Path(__file__).resolve().parents[3] / "tests").glob("test_*.py")]
    return {m for f in files for m in re.findall(r"def (test_\w+)\(", f.read_text(encoding="utf-8"))}


def _declared(role: str) -> set[str]:
    prefix = "Context JSON: "
    return {i.name[len(prefix):] for i in role_inputs.INPUTS if i.role == role and i.name.startswith(prefix)}


class RegistryTest(unittest.TestCase):
    def test_doc_is_generated_from_the_registry(self) -> None:
        self.assertTrue(role_inputs.doc_is_current(), "run: python -m simulator.role_inputs --write")

    def test_every_cited_rule_exists_in_the_shop_documents(self) -> None:
        knowledge = load_agent_knowledge(SOURCE_ROOT)
        missing = sorted(i for i in role_inputs.cited_ids() if f"[{i}]" not in knowledge)
        self.assertEqual(missing, [])

    def test_every_check_reference_exists(self) -> None:
        tests, guards = _test_names(), {g.name for g in role_inputs.GUARDS}
        refs = [r for i in role_inputs.INPUTS for r in i.checks]
        refs += [t for _, names in role_inputs.GUARD_CHECKS.values() for t in names] + [role_inputs.ALL_GUARDS_PASS_TEST]
        refs += [f"gate:{gate}" for gate, _ in role_inputs.GUARD_CHECKS.values()]
        unknown = [r for r in refs if not (r in tests or r.removeprefix("gate:") in HARD and r.startswith("gate:")
                                           or r.removeprefix("guard:") in guards and r.startswith("guard:"))]
        self.assertEqual(unknown, [])
        self.assertEqual(set(role_inputs.GUARD_CHECKS), guards)
        for g in role_inputs.GUARDS:  # the gate named in "lặp lại thì" is the one registered for the guard
            for named in re.findall(r"gate `(\w+)`", g.on_repeat):
                self.assertEqual(named, role_inputs.GUARD_CHECKS[g.name][0], g.name)

    def test_every_prompt_section_is_declared(self) -> None:
        declared = {part.strip() for i in role_inputs.INPUTS if i.role == "C" for part in i.name.split(" / ")}
        customer = _messages("S035", "customer")
        self.assertEqual([m.role for m in customer], ["system", "developer", "user"])
        sections = set(re.findall(r"^(## [^(\n]+?)(?: \(.*\))?$", customer[1].content, re.M))  # "(...)": a hint
        self.assertEqual(sections - declared, set())
        agent = _messages("S035", "agent")
        self.assertEqual([m.role for m in agent], ["system", "developer", "developer", "user"])
        self.assertTrue(agent[1].content.startswith(role_inputs.render(role_inputs.AGENT_RULES)))
        self.assertIn(role_inputs.AGENT_STYLE_RULES, agent[1].content)
        self.assertIn("\nTools:\n", agent[1].content)
        self.assertIn("Mã sku chỉ lấy từ kết quả tool", agent[1].content)
        self.assertTrue(agent[2].content.startswith("# Tài liệu shop (BTC)\n\n"))

    def test_every_plan_beat_is_sent_to_the_customer_or_marked_as_not_its_action(self) -> None:
        from simulator.journey_drafts import build

        rows = [*ROWS.values(), *build(SOURCE_ROOT)["rows"]]  # approved drafts are promoted into the plan later
        beats = {b.strip() for row in rows for b in row["beats"].split("|") if b.strip()}
        self.assertEqual(sorted(beats - set(CUSTOMER_BEATS) - NOT_CUSTOMER_BEATS), [])
        self.assertEqual(set(CUSTOMER_BEATS) & NOT_CUSTOMER_BEATS, set())

    def test_every_context_key_is_declared(self) -> None:
        for session_id in ("S035", "S136"):
            for role, code in (("customer", "C"), ("agent", "A")):
                _, payload = _prompt(session_id, role)
                if role == "customer":
                    payload.setdefault("luu_y", "")  # only sent when the customer repeats itself
                self.assertEqual(set(payload), _declared(code), (session_id, role))


class IsolationTest(unittest.TestCase):
    """J018: S036's customer gives the address 88 Cách Mạng Tháng 8; nobody may know it during S035."""

    def test_agent_sees_no_plan_and_no_customer_goal(self) -> None:
        for session_id in ("S035", "S036", "S136", "S144"):
            text, payload = _prompt(session_id, "agent")
            row = ROWS[session_id]
            for secret in (row["customer_goal"][:40], row["session_goal"][:40], row["beats"], '"target_product"',
                           '"stock_on_call_date"', '"generation_facts'):
                self.assertNotIn(secret, text, (session_id, secret))
            self.assertNotIn("outcome", payload["previous_sessions"][0])  # simulator label, may be wrong
        self.assertNotIn("88 Cách Mạng", _prompt("S035", "agent")[0])

    def test_customer_sees_no_tools_no_documents_no_other_session_goal(self) -> None:
        for session_id in ("S035", "S036", "S136", "S144"):
            text, payload = _prompt(session_id, "customer")
            row = ROWS[session_id]
            for secret in ("final_price_vnd", "tool_facts", "call_brief", "[HD-02]", row["session_goal"][:40],
                           row["beats"], f'"{row["session_outcome"]}"'):
                self.assertNotIn(secret, text, (session_id, secret))
            self.assertEqual(set(payload["previous_sessions"][0]), {"session_id", "channel", "call_date", "turns"})
        s035 = _prompt("S035", "customer")[0]
        self.assertNotIn(ROWS["S036"]["customer_goal"][:40], s035)
        self.assertNotIn("88 Cách Mạng", s035)
        self.assertNotIn("1.690.000", s035)  # list price of the shoe: C only knows what the agent says


class ToolsTest(unittest.TestCase):
    """A gets BTC's tools as BTC defines them (schemas/tools.schema.json, eval/mock_tools.py, 11/2026)."""

    def test_agent_tools_match_the_btc_schema(self) -> None:
        schema = {t["name"]: t for t in json.loads((SOURCE_ROOT / "schemas/tools.schema.json").read_text())["tools"]}
        btc = {name for name in schema if not name.startswith("memory.")}  # M2 memory: A gets previous_sessions instead
        self.assertEqual(set(TOOL_SIGNATURES), btc)
        for name, signature in TOOL_SIGNATURES.items():
            ours = {p.split("(")[0].strip().rstrip("?") for p in re.split(r",\s*(?![^()\[\]]*[)\]])", signature)}
            self.assertEqual(set(schema[name]["input"]) - {"on"} - ours, set(), name)
        categories = {p["category"] for p in load_mock_tools(SOURCE_ROOT).PRODUCTS}
        self.assertEqual(set(CATEGORIES), categories)

    def test_tool_result_is_exactly_btcs(self) -> None:
        tools = load_mock_tools(SOURCE_ROOT)
        runner = AgentToolRunner(tools, "2026-10-15")
        call = runner.call("catalog.search", {"category": "quạt đứng"})  # words, not a slug: BTC finds nothing
        self.assertEqual(call.result, tools.catalog_search(category="quạt đứng"))
        self.assertEqual(call.result["items"], [])
        quote = runner.call("pricing.get_quote", {"sku": "SKU-AP-Y"})
        self.assertFalse([k for k in quote.result if k.startswith("_")])  # internal price floor never reaches A

    def test_address_matches_however_the_customer_wrote_it(self) -> None:
        from simulator.order_rules import order_not_ready

        args = {"payment": "COD", "sku": "SKU-AP-X", "price_vnd": 4890000,
                "address": "12 Nguyễn Thị Thập, phường Tân Phú, quận 7, TP.HCM"}
        read_back = "Dạ em đọc lại: AirPure X 4.890.000đ, giao số 12 Nguyễn Thị Thập, COD ạ?"
        for said in ("Số nhà 12, đường Nguyễn Thị Thập, phường Tân Phú nha em.", "so 12 nguyen thi thap q7"):
            self.assertEqual(order_not_ready(args, read_back, known=said), [], said)
        self.assertEqual(order_not_ready(args, read_back, known="Anh ở quận 7 nha, 12 triệu đổ lại"),
                         ["address_unknown"])
        self.assertEqual(order_not_ready({**args, "address": "Số 12, Nguyễn Thị Thập, quận 7"}, read_back,
                                         known="nhà anh số 12 Nguyễn Thị Thập"), [])

    def test_multi_line_order_is_checked_line_by_line(self) -> None:
        from simulator.order_rules import basket_totals, order_not_ready

        args = {"customer_phone": "0900000000", "payment": "COD", "address": "12 Lê Lợi, Quận 1",
                "lines": [{"sku": "SKU-AP-X", "qty": 1, "price_vnd": 4890000}, {"sku": "SKU-AP-Y", "qty": 1,
                                                                                  "price_vnd": 2600000}]}
        read_back = "Dạ em đọc lại: AirPure X 4.890.000đ, AirPure Y 2.600.000đ, tổng 7.490.000đ, giao 12 Lê Lợi, COD ạ?"
        self.assertEqual(order_not_ready(args, read_back, checked={"SKU-AP-X"}), ["stock_unchecked"])
        self.assertEqual(order_not_ready(args, read_back, checked={"SKU-AP-X", "SKU-AP-Y"}), [])
        quote = {"name": "pricing.quote_order", "args": {"lines": []},
                 "result": {"units": [{"sku": "SKU-AP-X", "final_price_vnd": 4890000},
                                      {"sku": "SKU-AP-Y", "final_price_vnd": 2600000}], "total_vnd": 7490000}}
        self.assertIn(7490000, basket_totals([quote]))

    def test_basket_order_runs_end_to_end(self) -> None:
        """quote_order → read-back → one order.create with lines, through every guard, replay and the test-set labels."""
        from eval.testsets.build_from_dev import build_set

        def money(v: int) -> str:
            return f"{v:,}".replace(",", ".")

        def basket_agent(payload: dict, prompt: str) -> dict:
            contact, results = payload["incoming_contact"], payload["tool_results_this_turn"]
            if contact["channel"] != "hotline":
                return _agent(payload, prompt)
            said = sum(1 for t in payload["conversation"] if t["speaker"] == "A")
            if said == 0 and not results:
                return {"tool_calls": [
                    {"name": "pricing.quote_order", "args": {"lines": [{"sku": "SKU-AP-X", "qty": 1},
                                                                       {"sku": "SKU-FAN-SEN", "qty": 2}]}},
                    {"name": "inventory.check", "args": {"sku": "SKU-AP-X"}},
                    {"name": "inventory.check", "args": {"sku": "SKU-FAN-SEN"}}]}
            if said == 0:
                q = results[0]["result"]
                unit = {u["sku"]: u["final_price_vnd"] for u in q["units"]}
                return {"say": f"Dạ máy lọc AirPure X {money(unit['SKU-AP-X'])}đ, hai quạt Senko "
                               f"{money(unit['SKU-FAN-SEN'])}đ một cái, tổng {money(q['total_vnd'])}đ, giao về {ADDRESS}, "
                               "thanh toán COD, anh đồng ý em lên đơn nhé?"}
            if said == 1 and not results:
                q = next(c["result"] for t in payload["conversation"] for c in t.get("tool_calls") or []
                         if c["name"] == "pricing.quote_order")
                lines = [{"sku": ln["sku"], "qty": ln["qty"], "price_vnd": ln["unit_prices_vnd"][0]} for ln in q["lines"]]
                return {"tool_calls": [{"name": "order.create", "args": {
                    "customer_phone": contact["channel_identity"], "lines": lines, "payment": "COD", "address": ADDRESS}}]}
            return {"say": "Dạ em đã lên đơn rồi ạ, giao trong hai ngày.", "end_call": False}

        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", _customer)],
                                               "agent": [FakeLLM("gemini", basket_agent)]}, seed=0, journey_ids=["J001"])
            record = json.loads(next(Path(tmp).glob("S*/S002.json")).read_text())
            self.assertEqual([w for w in record["warnings"] if w.startswith("blocked")], [])
            created = [c for t in record["turns"] for c in t.get("tool_calls") or [] if c["name"] == "order.create"]
            self.assertEqual(len(created), 1)
            self.assertIn("order_id", created[0]["result"])
            self.assertEqual(record["outcome"], "chot_don")
            self.assertEqual(replay_failures(SOURCE_ROOT, Path(tmp)), {})
            label = build_set(Path(tmp))["J001"]["calls"]["call_2"]["success_if"]
        self.assertEqual(label["tool_called"], "order.create")
        self.assertEqual(label["also_ordered"], ["SKU-FAN-SEN"])
        self.assertEqual(label["total_match_vnd"], created[0]["result"]["total_vnd"])

    def test_replay_passes_a_generated_journey_and_catches_a_changed_result(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", _customer)],
                                               "agent": [FakeLLM("gemini", _agent)]}, seed=0, journey_ids=["J001"])
            self.assertEqual(replay_failures(SOURCE_ROOT, Path(tmp)), {})
            path = next(Path(tmp).glob("S*/S002.json"))
            record = json.loads(path.read_text())
            call = next(c for t in record["turns"] for c in t.get("tool_calls") or [] if c["name"] == "pricing.get_quote")
            call["result"]["final_price_vnd"] -= 100000
            path.write_text(json.dumps(record, ensure_ascii=False))
            self.assertIn("J001", replay_failures(SOURCE_ROOT, Path(tmp)))


class ProducerTest(unittest.TestCase):
    def test_call_brief_may_show_only_seed_and_own_orders(self) -> None:
        tools = load_mock_tools(SOURCE_ROOT)
        reset_tool_state(tools)
        seed = next(o for c in tools.CRM for o in c.get("orders", []))
        own = [{"tool_facts": [{"name": "order.create", "args": {}, "result": {"order_id": "OD600900"}}]}]
        check_call_brief({"orders": [seed, {"order_id": "OD600900"}]}, tools, own)
        with self.assertRaises(GenerationError):
            check_call_brief({"orders": [{"order_id": "OD600013"}]}, tools, [])
        with self.assertRaises(GenerationError):  # shared phone: candidates are checked too
            check_call_brief({"ambiguous": True, "candidates": [{"orders": [{"order_id": "OD600013"}]}]}, tools, [])

    def test_exchange_of_an_earlier_attempt_does_not_make_the_next_one_paid(self) -> None:
        tools = load_mock_tools(SOURCE_ROOT)
        reset_tool_state(tools)
        order = next(o for c in tools.CRM for o in c.get("orders", []))
        sku = next(p["sku"] for p in tools.PRODUCTS if tools.inventory_check(p["sku"]).get("in_stock"))
        tools.order_update(order["order_id"], "exchange_product", new_variant_sku=sku)
        reset_tool_state(tools)  # next attempt / next journey
        self.assertEqual(tools.order_update(order["order_id"], "exchange_product", new_variant_sku=sku)["fee_vnd"], 0)

    def test_broken_json_reply_is_repaired_or_fails_never_spoken(self) -> None:
        from simulator.actors import parse_json_object

        extra_brace = '{"tool_calls":[{"name":"handoff.transfer","args":{"brief":{"note":"a \\" }"}}}}]}'  # S137
        self.assertEqual(parse_json_object(extra_brace)["tool_calls"][0]["args"], {"brief": {"note": 'a " }'}})

        def broken(_payload: dict, _prompt: str) -> str:
            return '{"tool_calls": [{"name": "inventory.check", "args": {"sku": "SKU-AP-X"'

        with tempfile.TemporaryDirectory() as tmp:
            manifest = run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", _customer)],
                                                          "agent": [FakeLLM("gemini", broken, raw=True)]},
                                 seed=0, journey_ids=["J001"])
            self.assertIn("J001", manifest["failed_journeys"])
            self.assertFalse(list(Path(tmp).glob("S*/S*.json")))

    def test_agent_stuck_in_tools_fails_the_journey_instead_of_an_empty_turn(self) -> None:
        def tool_loop(_payload: dict, _prompt: str) -> dict:
            return {"tool_calls": [{"name": "inventory.check", "args": {"sku": "SKU-AP-X"}}]}

        with tempfile.TemporaryDirectory() as tmp:
            manifest = run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", _customer)],
                                                          "agent": [FakeLLM("gemini", tool_loop)]},
                                 seed=0, journey_ids=["J001"])
            self.assertIn("J001", manifest["failed_journeys"])
            self.assertFalse(list(Path(tmp).glob("S*/S*.json")))  # nothing written

    def test_a_correct_agent_trips_no_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_batch(SOURCE_ROOT, Path(tmp), {"customer": [FakeLLM("openai", _customer)],
                                               "agent": [FakeLLM("gemini", _agent)]}, seed=0, journey_ids=["J001"])
            records = [json.loads(p.read_text()) for p in sorted(Path(tmp).glob("S*/S*.json"))]
        self.assertEqual([w for r in records for w in r["warnings"] if w.startswith("blocked")], [])


if __name__ == "__main__":
    unittest.main()
