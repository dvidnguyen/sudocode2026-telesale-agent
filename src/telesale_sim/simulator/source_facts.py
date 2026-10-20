from __future__ import annotations

import importlib.util
from functools import lru_cache
from pathlib import Path
from types import ModuleType


@lru_cache(maxsize=None)
def load_mock_tools(source_root: Path) -> ModuleType:
    """Load BTC reference tools so catalog/stock/CRM facts match what BTC grades with."""
    path = source_root / "eval/mock_tools.py"
    if not path.exists():
        raise RuntimeError(f"Cannot find BTC mock tools at {path}")

    spec = importlib.util.spec_from_file_location("btc_mock_tools", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot import BTC mock tools from {path}")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
