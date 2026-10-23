"""Load the unmodified BTC module once per server; retain its runtime state."""
from __future__ import annotations

import importlib.util
import inspect
from pathlib import Path
from typing import Any

from pydantic import create_model

ROOT = Path(__file__).resolve().parents[4]
BTC = ROOT / "BTC-Data-Vong1-TEAMS"


def load_btc():
    spec = importlib.util.spec_from_file_location("btc_reference_tools", BTC / "eval/mock_tools.py")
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
        fields, parameters = {}, []
        for p in inspect.signature(function).parameters.values():
            annotation = parameter_type(p.name)
            if p.default is None:
                annotation = annotation | None
            fields[p.name] = (annotation, ... if p.default is inspect.Parameter.empty else p.default)
            parameters.append(p.replace(annotation=annotation))
        model = create_model(name.replace(".", "_") + "Args", __config__={"extra": "forbid", "strict": True}, **fields)
        registry[name] = (function, model, parameters)
    return registry


def register_commerce(server):
    module = load_btc()
    for name, (function, model, parameters) in build_registry(module).items():
        def factory(fn, args_model, params, tool_name):
            def invoke(**kwargs) -> dict:
                try:
                    args = args_model.model_validate(kwargs).model_dump()
                    if tool_name == "handoff.transfer":
                        import json
                        import jsonschema
                        schema = json.loads((BTC / "schemas/handoff_brief.schema.json").read_text(encoding="utf-8"))
                        jsonschema.validate(args["brief"], schema, format_checker=jsonschema.FormatChecker())
                    if args.get("qty", 1) <= 0:
                        return {"error": "bad_args", "field": "qty"}
                    return strip_internal(fn(**args))
                except Exception as exc:
                    # Validation exceptions may contain raw arguments; never echo them.
                    return {"error": "bad_args", "error_type": type(exc).__name__}
            invoke.__name__ = tool_name.replace(".", "_")
            invoke.__doc__ = f"BTC reference tool {tool_name}; business dates are supplied by the harness."
            invoke.__signature__ = inspect.Signature(params, return_annotation=dict)
            invoke.__annotations__ = {p.name: p.annotation for p in params} | {"return": dict}
            return invoke
        server.add_tool(factory(function, model, parameters, name), name=name)
