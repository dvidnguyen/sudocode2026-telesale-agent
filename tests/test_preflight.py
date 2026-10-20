from __future__ import annotations

import contextlib
import io
import os
import unittest
from unittest import mock

from telesale_sim.generation.preflight import _check_providers

ENV = {
    "SIM_CUSTOMER_PROVIDER_SEQUENCE": "openai,deepseek",
    "SIM_AGENT_PROVIDER_SEQUENCE": "deepseek",
    "OPENAI_API_KEY": "sk-test-secret",
    "DEEPSEEK_API_KEY": "",
}


class PreflightTest(unittest.TestCase):
    def test_reports_key_presence_without_leaking_value(self) -> None:
        out = io.StringIO()
        with mock.patch.dict(os.environ, ENV), contextlib.redirect_stdout(out):
            result = _check_providers()

        self.assertEqual(result, {"openai": True, "deepseek": False})
        self.assertNotIn("sk-test-secret", out.getvalue())
        self.assertIn("thiếu DEEPSEEK_API_KEY", out.getvalue())


if __name__ == "__main__":
    unittest.main()
