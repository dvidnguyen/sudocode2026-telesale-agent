"""Team-made customers (data/new_customers.json): readable by the simulator, unknown to BTC's CRM mock."""

from __future__ import annotations

import json
import unittest

from simulator.context_loader import REPO_ROOT, TEAM_CUSTOMERS_FILE, load_customers, load_mock_tools, resolve_source_root

SOURCE_ROOT = resolve_source_root()


class NewCustomerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.btc = json.loads((SOURCE_ROOT / "catalog/crm_seed.json").read_text(encoding="utf-8"))["customers"]
        self.team = json.loads((REPO_ROOT / TEAM_CUSTOMERS_FILE).read_text(encoding="utf-8"))["customers"]

    def test_loaded_after_btc_customers(self) -> None:
        ids = [c["customer_id"] for c in load_customers(SOURCE_ROOT)]
        self.assertEqual(ids, [c["customer_id"] for c in self.btc] + [c["customer_id"] for c in self.team])

    def test_no_identity_shared_with_btc_crm(self) -> None:
        taken = {c[k] for c in self.btc for k in ("customer_id", "phone", "zalo_id", "fb_id") if c.get(k)}
        for c in self.team:
            self.assertFalse({c["customer_id"], c["phone"], c["zalo_id"], c["fb_id"]} & taken, c["customer_id"])

    def test_btc_mock_does_not_know_them(self) -> None:
        tools = load_mock_tools(SOURCE_ROOT)
        result = tools.crm_get_customer(phone=self.team[0]["phone"])
        self.assertFalse(result.get("found"), result)


if __name__ == "__main__":
    unittest.main()
