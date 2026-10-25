"""Load the BTC reference once per harness and expose local LangChain tools."""

from __future__ import annotations

import asyncio
import importlib.util
import inspect
import json
import os
from pathlib import Path
from typing import Any

import jsonschema
from langchain_core.tools import StructuredTool
from pydantic import ValidationError, create_model

ROOT = Path(__file__).resolve().parents[2]


def btc_data_dir() -> Path:
    """Resolve at construction time, after bootstrap has loaded .env."""
    return Path(os.getenv("BTC_DATA_DIR", str(ROOT / "BTC-Data-Vong1-TEAMS"))).resolve()


def load_btc():
    BTC = btc_data_dir()
    if not (BTC / "eval/mock_tools.py").is_file():
        raise FileNotFoundError(
            "BTC reference data missing; set BTC_DATA_DIR to BTC-Data-Vong1-TEAMS"
        )
    spec = importlib.util.spec_from_file_location(
        "btc_reference_tools", BTC / "eval/mock_tools.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def strip_internal(value):
    if isinstance(value, dict):
        return {k: strip_internal(v) for k, v in value.items() if not k.startswith("_")}
    if isinstance(value, list):
        return [strip_internal(v) for v in value]
    return value


def parameter_type(name: str):
    if name in ("qty", "price_vnd", "max_price_vnd", "min_room_area_m2"):
        return int
    if name == "basket_skus":
        return list[str]
    if name == "brief":
        return dict[str, Any]
    if name == "include_discontinued":
        return bool
    return str


def build_registry(module):
    registry = {}
    for name, function in module.TOOLS.items():
        fields = {}
        for p in inspect.signature(function).parameters.values():
            annotation = parameter_type(p.name)
            if p.default is None:
                annotation = annotation | None
            fields[p.name] = (
                annotation,
                ... if p.default is inspect.Parameter.empty else p.default,
            )
        model = create_model(
            name.replace(".", "_") + "Args",
            __config__={"extra": "forbid", "strict": True},
            **fields,
        )
        registry[name] = (function, model)
    return registry


DESCRIPTIONS = {
    "crm.get_customer": "Identify a customer from trusted channel metadata; flag shared identities.",
    "catalog.search": "Find products matching category, budget, room area or product keywords.",
    "inventory.check": "Check whether a SKU is in stock on the supplied business date.",
    "pricing.get_quote": "Get the current price and applicable promotions for a SKU and customer.",
    "order.create": "Create an order after the harness validates details and customer confirmation.",
    "order.status": "Read orders belonging to the verified customer.",
    "order.update": "Update an owned order, including exchange or return, after policy validation.",
    "schedule.callback": "Schedule a callback at the date and time confirmed by the customer.",
    "handoff.transfer": "Transfer to a human with a complete, validated handoff brief.",
}


def _validated_call(function, arguments, name, handoff_schema):
    """Keep validation failures structured; never echo raw tool arguments."""

    def invoke(**kwargs):
        try:
            args = arguments.model_validate(kwargs).model_dump()
            if name == "handoff.transfer":
                jsonschema.validate(
                    args["brief"],
                    handoff_schema,
                    format_checker=jsonschema.FormatChecker(),
                )
            if args.get("qty", 1) <= 0:
                return {"error": "bad_args", "field": "qty"}
        except (ValidationError, jsonschema.ValidationError):
            return {"error": "bad_args"}
        return strip_internal(function(**args))

    return invoke


def _async_call(function):
    async def invoke(**kwargs):
        # BTC fixtures only do bounded in-memory computation. Run them on the
        # event loop so cancellation cannot leave a mutation running in a thread.
        return function(**kwargs)

    return invoke


class LocalCommerceTools:
    """One BTC module per harness; its orders/callbacks survive across sessions.

    All invocations are serialized because BTC's reference module owns mutable
    lists. Trusted identity/date injection and write authorization remain in the
    harness policy layer before this execution boundary.
    """

    def __init__(self):
        self.module = load_btc()
        self.lock = asyncio.Lock()
        self.tools: dict[str, StructuredTool] = {}
        schema = json.loads(
            (btc_data_dir() / "schemas/handoff_brief.schema.json").read_text(
                encoding="utf-8"
            )
        )
        for name, (function, arguments) in build_registry(self.module).items():
            invoke = _validated_call(function, arguments, name, schema)
            self.tools[name] = StructuredTool.from_function(
                func=invoke,
                coroutine=_async_call(invoke),
                name=name,
                description=DESCRIPTIONS[name],
                args_schema=arguments,
            )

    async def list_tools(self):
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.args_schema.model_json_schema(),
            }
            for tool in self.tools.values()
        ]

    async def call(self, name: str, args: dict):
        tool = self.tools.get(name)
        if tool is None:
            return {"error": "unknown_tool"}
        async with self.lock:
            try:
                return await tool.ainvoke(args)
            except ValidationError:
                return {"error": "bad_args"}
