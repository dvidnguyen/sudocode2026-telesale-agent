from __future__ import annotations

import unittest
from pathlib import Path

from telesale_sim.simulator.context_loader import (
    build_simulation_context,
    read_customer_journey,
    resolve_source_root,
)
from telesale_sim.simulator.prompt_builder import build_messages_for_role
from telesale_sim.simulator.role_facts import FactValidationError, validate_generation_facts
from telesale_sim.simulator.source_facts import load_mock_tools
from telesale_sim.simulator.validate_facts import validate_all

REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = resolve_source_root(REPO_ROOT)
SESSIONS = read_customer_journey(SOURCE_ROOT)
TOOLS = load_mock_tools(SOURCE_ROOT)
CRM = {c["customer_id"]: c for c in TOOLS.CRM}


def _session(session_id: str) -> dict[str, str]:
    return next(row for row in SESSIONS if row["session_id"] == session_id)


def _facts(session_id: str) -> dict[str, object]:
    return build_simulation_context(_session(session_id), SESSIONS, SOURCE_ROOT).generation_facts


class JourneyFactsTest(unittest.TestCase):
    def test_all_sessions_match_catalog_and_crm(self) -> None:
        report = validate_all()
        self.assertEqual(report["sessions"], 120)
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
            build_simulation_context(session, SESSIONS, SOURCE_ROOT)


class RoleSplitTest(unittest.TestCase):
    def test_customer_prompt_has_no_catalog_facts(self) -> None:
        for session_id in ("S001", "S033", "S061"):
            context = build_simulation_context(_session(session_id), SESSIONS, SOURCE_ROOT)
            prompt = "\n".join(m.content for m in build_messages_for_role("customer", context, []))
            with self.subTest(session_id=session_id):
                for leaked in ("list_price_vnd", "stock", "warranty_months", "room_area_m2", "price_delta_vnd"):
                    self.assertNotIn(leaked, prompt)
                self.assertNotIn(str(context.product["list_price_vnd"]), prompt)

    def test_agent_prompt_has_catalog_facts_but_not_persona(self) -> None:
        context = build_simulation_context(_session("S033"), SESSIONS, SOURCE_ROOT)
        prompt = "\n".join(m.content for m in build_messages_for_role("agent", context, []))
        self.assertIn('"list_price_vnd": 1290000', prompt)
        self.assertIn("SKU-SN-RUN1-38-DEN", prompt)
        self.assertNotIn(str(context.persona["style"]), prompt)

    def test_returning_customer_remembers_own_history(self) -> None:
        context = build_simulation_context(_session("S061"), SESSIONS, SOURCE_ROOT)
        orders = context.role_facts.customer["own_past_orders"]
        self.assertEqual([o["order_id"] for o in orders], ["OD188213"])


if __name__ == "__main__":
    unittest.main()
