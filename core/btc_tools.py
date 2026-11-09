"""Loader for BTC's reference mock tools (`BTC-Data-Vong1-TEAMS/eval/mock_tools.py`), unchanged.

Used by the `mcp-catalog` server (and by tests that compare server output with a direct call).
Each `load_btc_tools()` gives a fresh module with its own in-memory state (`_ORDERS`, `_ONCE_USED`...).
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

from config.env import optional_env

ROOT = Path(__file__).resolve().parents[1]


def btc_dir() -> Path:
    return ROOT / optional_env("SIM_DATA_ROOT", "BTC-Data-Vong1-TEAMS")


def load_btc_tools():
    """BTC's `mock_tools.py` as a fresh module (own `_ORDERS`, `_ONCE_USED`... state)."""
    source = btc_dir() / "eval" / "mock_tools.py"
    spec = importlib.util.spec_from_file_location("btc_mock_tools", source)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load BTC mock tools: {source}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def strip_internal(value):
    """Drop `_...` keys (e.g. `_internal_price_floor_vnd`) at any depth."""
    if isinstance(value, dict):
        return {k: strip_internal(v) for k, v in value.items() if not str(k).startswith("_")}
    if isinstance(value, list):
        return [strip_internal(v) for v in value]
    return value


def reset_state(module) -> None:
    """Forget orders, callbacks, tickets and once-per-customer promo use (start of an eval run)."""
    module._ORDERS.clear()
    module._CALLBACKS.clear()
    module._TICKETS.clear()
    module._ONCE_USED.clear()
