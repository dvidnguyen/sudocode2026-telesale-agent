from __future__ import annotations

import unittest
from pathlib import Path

from simulator.context_loader import (
    build_simulation_context,
    load_mock_tools,
    read_customer_journey,
    resolve_source_root,
)
from simulator.prompt_builder import build_messages_for_role
from simulator.role_facts import FactValidationError, validate_generation_facts
from simulator.validate_facts import validate_all

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = resolve_source_root(REPO_ROOT)
SESSIONS = read_customer_journey()
TOOLS = load_mock_tools(SOURCE_ROOT)
CRM = {c["customer_id"]: c for c in TOOLS.CRM}


def _session(session_id: str) -> dict[str, str]:
    return next(row for row in SESSIONS if row["session_id"] == session_id)


def _facts(session_id: str) -> dict[str, object]:
    return build_simulation_context(_session(session_id), SOURCE_ROOT).generation_facts


class JourneyFactsTest(unittest.TestCase):
    def test_all_sessions_match_catalog_and_crm(self) -> None:
        report = validate_all()
        self.assertEqual(report["sessions"], 365)  # 120 BTC-plan + 26 J051–J062 + 27 J063–J075 + 138 M2 J076–J145 + 54 J110, J138, J142, J146–J166
        self.assertEqual(report["errors"], {})

    def test_validator_catches_wrong_price_stock_and_variant(self) -> None:
        session = _session("S033")
        customer = CRM[session["customer_id"]]
        for key, bad_value in (
            ("list_price_vnd", 1),
            ("stock", 999),
            ("variant_price_delta_vnd", 50000),
            ("variant_sku", "SKU-SN-RUN1-99-DEN"),
            ("seed_order_ids", ["OD000000"]),
        ):
            facts = {**_facts("S033"), key: bad_value}
            with self.subTest(key=key):
                self.assertTrue(validate_generation_facts(session, facts, customer, TOOLS))

    def test_invalid_facts_block_context(self) -> None:
        session = {**_session("S001"), "generation_facts_json": '{"target_sku": "SKU-AP-X", "list_price_vnd": 1}'}
        with self.assertRaises(FactValidationError):
            build_simulation_context(session, SOURCE_ROOT)

    def test_change_of_mind_session_starts_from_the_first_variant(self) -> None:
        # J051: call 1 the customer asks M / black then switches; call 2 orders the final choice L / beige.
        first = build_simulation_context(_session("S121"), SOURCE_ROOT)
        second = build_simulation_context(_session("S122"), SOURCE_ROOT)
        self.assertEqual(first.role_facts.customer["desired_variant"], {"size": "M", "color": "den"})
        self.assertEqual(second.role_facts.customer["desired_variant"], {"size": "L", "color": "be"})


class RoleSplitTest(unittest.TestCase):
    def test_customer_prompt_has_no_catalog_facts(self) -> None:
        for session_id in ("S001", "S033", "S061"):
            context = build_simulation_context(_session(session_id), SOURCE_ROOT)
            prompt = "\n".join(m.content for m in build_messages_for_role("customer", context, []))
            with self.subTest(session_id=session_id):
                for leaked in ("list_price_vnd", "stock", "warranty_months", "room_area_m2", "price_delta_vnd"):
                    self.assertNotIn(leaked, prompt)
                self.assertNotIn(str(context.product["list_price_vnd"]), prompt)

    def test_customer_prompt_has_no_planned_destination(self) -> None:
        labels = ("expected_outcome", "session_outcome", "session_goal", "customer_state", "to_state", "session_count", "patience")
        for session in SESSIONS:
            context = build_simulation_context(session, SOURCE_ROOT)
            prompt = "\n".join(m.content for m in build_messages_for_role("customer", context, []))
            with self.subTest(session_id=session["session_id"]):
                # M2 drafts J076–J141 reuse the last call's goal as `to_state`: in that call it tells the customer
                # nothing beyond their own goal, so only a to_state that is not part of this call's goal is a leak.
                destination = () if session["to_state"] in session["customer_goal"] else (session["to_state"],)
                for leaked in (*labels, session["session_outcome"], session["session_goal"], *destination):
                    self.assertNotIn(leaked, prompt)
                self.assertIn("## Tính cách", prompt)
                self.assertNotIn("{xung}", prompt)
                self.assertIn(f"xưng '{session['honorific']}'", prompt)
                self.assertIn(session["customer_goal"].rstrip("."), prompt)

    def test_customer_knows_whether_this_call_may_buy(self) -> None:
        from simulator.role_inputs import CUSTOMER_INTENT

        self.assertEqual({s["session_outcome"] for s in SESSIONS} - set(CUSTOMER_INTENT), set())
        for session_id, said in (("S096", "kịch bản cho phép mua"), ("S095", "chưa đặt đơn"),
                                 ("S013", "chưa đặt đơn")):
            prompt = "\n".join(m.content for m in build_messages_for_role(
                "customer", build_simulation_context(_session(session_id), SOURCE_ROOT), []))
            self.assertIn("## Kịch bản cuộc này\n", prompt)
            self.assertIn(said, prompt, session_id)
            self.assertNotIn("{xung}", prompt)

    def test_agent_prompt_has_call_brief_but_no_plan_or_preloaded_product(self) -> None:
        context = build_simulation_context(_session("S033"), SOURCE_ROOT)
        prompt = "\n".join(m.content for m in build_messages_for_role("agent", context, []))
        self.assertEqual(context.role_facts.agent["call_brief"]["name"], "Hạnh")
        self.assertIn('"call_brief"', prompt)
        # Không có sẵn giá/biến thể của sản phẩm khách sắp hỏi và không có kịch bản: A phải tự tra tool.
        for leaked in ("1290000", "SKU-SN-RUN1-38-DEN", "stock_on_call_date", '"beats"', '"journey_name"',
                       context.session["beats"], context.session["session_outcome"]):
            self.assertNotIn(leaked, prompt)
        self.assertNotIn(str(context.persona["style"]), prompt)
        self.assertNotIn(context.session["customer_goal"], prompt)

    def test_shared_phone_call_brief_is_ambiguous(self) -> None:
        context = build_simulation_context(_session("S072"), SOURCE_ROOT)
        brief = context.role_facts.agent["call_brief"]
        self.assertTrue(brief["ambiguous"])
        self.assertEqual({c["name"] for c in brief["candidates"]}, {"Loan", "Dung"})

    def test_policy_docs_only_for_agent(self) -> None:
        context = build_simulation_context(_session("S001"), SOURCE_ROOT)
        agent = "\n".join(m.content for m in build_messages_for_role("agent", context, []))
        customer = "\n".join(m.content for m in build_messages_for_role("customer", context, []))
        self.assertIn("[PB-03]", agent)
        for section in ("[HD-00]", "[HD-02]", "[HD-05]"):
            self.assertIn(section, agent)
        for internal in ("NỘI BỘ", "[NB-01]", "HẾT HIỆU LỰC", "[NQ-01]"):
            self.assertNotIn(internal, agent)
        self.assertNotIn("[PB-03]", customer)
        self.assertNotIn("[HD-02]", customer)

    def test_agent_sees_full_catalog_attributes(self) -> None:
        context = build_simulation_context(_session("S005"), SOURCE_ROOT)
        attributes = context.role_facts.agent["target_product"]["attributes"]
        self.assertEqual(attributes["features"], "HEPA H11, để bàn")
        self.assertFalse(attributes["child_safe_lock"])

    def test_returning_customer_remembers_own_history(self) -> None:
        context = build_simulation_context(_session("S061"), SOURCE_ROOT)
        orders = context.role_facts.customer["own_past_orders"]
        self.assertEqual([o["order_id"] for o in orders], ["OD188213"])


if __name__ == "__main__":
    unittest.main()
