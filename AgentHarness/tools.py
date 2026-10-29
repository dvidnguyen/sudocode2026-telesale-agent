from __future__ import annotations

import asyncio
import importlib.util
import json
import os
from functools import wraps
from pathlib import Path

from langchain_core.tools import StructuredTool

from AgentHarness.rag import build_rag_tool


def load_btc_reference():
    """Nạp module tools gốc của BTC."""
    root = Path(__file__).resolve().parents[1]
    data_dir = Path(os.getenv("BTC_DATA_DIR", root / "BTC-Data-Vong1-TEAMS"))
    source = data_dir / "eval" / "mock_tools.py"
    if not source.is_file():
        raise FileNotFoundError(f"BTC reference not found: {source}")
    spec = importlib.util.spec_from_file_location("btc_reference_tools", source)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load BTC reference: {source}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build_tools() -> list[StructuredTool]:
    """Bọc toàn bộ BTC tools thành LangChain tools."""
    btc = load_btc_reference()
    tools: list[StructuredTool] = []
    for canonical_name, function in btc.TOOLS.items():
        @wraps(function)
        def invoke_sync(_function=function, **kwargs):
            if isinstance(kwargs.get("sku"), str):
                kwargs["sku"] = kwargs["sku"].upper()
            if isinstance(kwargs.get("new_variant_sku"), str):
                kwargs["new_variant_sku"] = kwargs["new_variant_sku"].upper()
            result = _function(**kwargs)
            if isinstance(result, dict):
                result = {key: value for key, value in result.items() if not key.startswith("_")}
            return json.dumps(result, ensure_ascii=False)

        async def invoke(_function=function, **kwargs):
            if isinstance(kwargs.get("sku"), str):
                kwargs["sku"] = kwargs["sku"].upper()
            if isinstance(kwargs.get("new_variant_sku"), str):
                kwargs["new_variant_sku"] = kwargs["new_variant_sku"].upper()
            result = await asyncio.to_thread(_function, **kwargs)
            if isinstance(result, dict):
                result = {
                    key: value
                    for key, value in result.items()
                    if not key.startswith("_")
                }
            return json.dumps(result, ensure_ascii=False)
        tools.append(
            StructuredTool.from_function(
                func=invoke_sync,
                coroutine=invoke,
                name=canonical_name.replace(".", "__"),
                description=f"BTC tool: {canonical_name}",
            )
        )
    tools.append(build_rag_tool())
    return tools
