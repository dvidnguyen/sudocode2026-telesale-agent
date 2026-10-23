from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import re
from pathlib import Path
from uuid import uuid4

import jsonschema

from AgentHarness.contracts.models import ChatRequest, ChatResponse, RequestConflict
from AgentHarness.core.guardrails.interface import FALLBACK, clean, redact
from AgentHarness.core.harness.impl.graph import HarnessGraph, PROMPT_VERSION, TurnContext, now

ROOT = Path(__file__).resolve().parents[4]
SCHEMAS = ROOT / "AgentHarness/contracts/schemas"
SIDE_EFFECTS = {"order.create", "order.update", "schedule.callback", "handoff.transfer"}


def validate_btc(value, filename):
    schema = json.loads((SCHEMAS / filename).read_text(encoding="utf-8"))
    jsonschema.validate(value, schema)


class HarnessService:
    def __init__(self, llm, tools, memory, rag, output_dir="outputs/harness", deadline=30, max_rounds=3):
        self.llm, self.tools, self.memory, self.rag = llm, tools, memory, rag
        self.output_dir = Path(output_dir)
        self.deadline, self.max_rounds = deadline, max_rounds
        self.run_id = str(uuid4())
        self.graph = HarnessGraph()
        self.sessions, self.cache, self.locks, self.request_locks = {}, {}, {}, {}
        self.tool_names, self.llm_tools = {}, []
        self.closed_sessions = set()
        self.provider_cooldown_until = 0.0

    async def initialize(self):
        for spec in await self.tools.list_tools():
            name = spec["name"].replace(".", "__")
            self.tool_names[name] = spec["name"]
            params = copy.deepcopy(spec["parameters"])
            # The LLM cannot choose a customer identity or override business date.
            for key in ("on", "customer_phone", "phone", "fb_id", "zalo_id"):
                if spec["name"] != "crm.get_customer":
                    params.get("properties", {}).pop(key, None)
                    if key in params.get("required", []):
                        params["required"].remove(key)
            self.llm_tools.append({"name": name, "description": spec["description"], "parameters": params})
        self.tool_names["rag__retrieve"] = "rag.retrieve"
        self.llm_tools.append({"name": "rag__retrieve", "description": "Tra chính sách/FAQ. Mock fixtures, không trả lời từ trí nhớ model.", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}})

    async def execute(self, name, arguments, state, ctx):
        args = ctx.restore(copy.deepcopy(arguments))
        allowed = {s["name"] for s in await self.tools.list_tools()}
        if name not in allowed:
            return {"error": "unknown_tool"}, {}
        if name == "crm.get_customer":
            # Identity is exclusively established by harness, not by model-supplied identifiers.
            return state["customer"], {}
        if state["customer"].get("ambiguous"):
            return {"error": "identity_unresolved"}, {}
        for key in ("phone", "customer_phone", "fb_id", "zalo_id", "on"):
            args.pop(key, None)
        if name in ("inventory.check", "pricing.get_quote", "order.create", "order.update"):
            args["on"] = ctx.request.call_date.isoformat()
        if name in ("order.create", "order.status", "schedule.callback", "pricing.get_quote"):
            args["customer_phone"] = ctx.phone
        if name in SIDE_EFFECTS and not re.fullmatch(r"0\d{9}", ctx.phone):
            return {"error": "missing_verified_phone"}, args
        if name == "schedule.callback":
            requested = args.get("callback_at", "")
            try:
                from datetime import datetime
                when = datetime.fromisoformat(requested)
            except (ValueError, TypeError):
                return {"error": "invalid_callback_time"}, args
            user_context = state["text"] + " " + " ".join(m["content"] for m in ctx.session.get("messages", []) if m["role"] == "user")
            times = [(int(m[1]), int(m[2] or 0)) for m in re.finditer(r"\b(\d{1,2})(?::|h|\s*giờ)\s*(\d{2})?", user_context)]
            if when.date().isoformat() not in user_context or (when.hour, when.minute) not in times:
                return {"error": "callback_time_not_confirmed", "next_action": "ask_customer_for_date_and_time"}, args
        if name in ("order.update", "order.status") and args.get("order_id"):
            owned = await self.tools.call("order.status", {"customer_phone": ctx.phone})
            if args["order_id"] not in {o.get("order_id") for o in owned.get("orders", [])}:
                return {"error": "order_not_owned"}, args
        if name == "handoff.transfer":
            if state["route"] != "handoff":
                return {"error": "handoff_not_required"}, args
            brief = args.get("brief", {})
            brief.update(customer_phone=ctx.phone, customer_id=ctx.customer_id, customer_name=state["customer"].get("name"), generated_at=now(), channel=ctx.request.channel)
            args["brief"] = brief
            try:
                validate_btc(brief, "handoff_brief.schema.json")
            except jsonschema.ValidationError:
                return {"error": "brief_invalid"}, args
        if name == "order.create":
            required = ("sku", "qty", "price_vnd", "address", "payment")
            if any(args.get(k) in (None, "") for k in required):
                return {"error": "missing_order_information", "required": list(required)}, args
            if args["qty"] <= 0 or "[PII_" in args["address"]:
                return {"error": "invalid_order_information"}, args
            known_address = args["address"].strip() in ctx.request.text
            previous_proposal = ctx.session.get("proposal", {}).get("args", {})
            if not known_address and args["address"] != previous_proposal.get("address"):
                return {"error": "address_not_supplied_by_customer"}, args
            proposal = ctx.session.get("proposal")
            confirmed = bool(re.search(r"\b(?:đồng ý|đúng rồi|xác nhận|ok|ừ|vâng)\b", state["text"], re.I))
            same = proposal and all(args.get(k) == proposal["args"].get(k) for k in required)
            last = ctx.session.get("messages", [])[-1:]
            readback_shown = bool(proposal and last and last[0]["content"] == proposal["readback"])
            if not (confirmed and same and readback_shown):
                readback = f"Anh/chị xác nhận đơn {args['sku']}, số lượng {args['qty']}, giá mỗi sản phẩm {args['price_vnd']:,} đồng, tổng {args['price_vnd'] * args['qty']:,} đồng, giao về địa chỉ đã cung cấp, thanh toán {args['payment']} đúng không ạ?"
                ctx.session["proposal"] = {"args": args, "readback": readback}
                ctx.session["force_readback"] = readback
                return {"error": "confirmation_required", "readback": readback}, args
        # For non-idempotent tools, one execution per identical action in this request.
        signature = hashlib.sha256(json.dumps([ctx.request.request_id, name, args], sort_keys=True).encode()).hexdigest()
        actions = ctx.session.setdefault("actions", {})
        if name in SIDE_EFFECTS and signature in actions:
            return actions[signature], args
        if name in SIDE_EFFECTS and ctx.session.get("uncertain_action"):
            return {"error": "previous_action_outcome_unknown", "next_action": "verify_state_before_retry"}, args
        if name in SIDE_EFFECTS:
            ctx.session["uncertain_action"] = name
        result = await self.tools.call(name, args)
        if name in SIDE_EFFECTS:
            ctx.session.pop("uncertain_action", None)
            actions[signature] = result
        if name == "order.create" and result.get("order_id"):
            ctx.session.pop("proposal", None)
        return result, args

    async def chat(self, request: ChatRequest, emit=None):
        fingerprint = hashlib.sha256(request.model_dump_json().encode()).hexdigest()
        async with self.request_locks.setdefault(request.request_id, asyncio.Lock()):
            if request.request_id in self.cache:
                old_fingerprint, response = self.cache[request.request_id]
                if old_fingerprint != fingerprint:
                    raise RequestConflict("request_id reused with different content")
                if emit:
                    await emit({"event": "answer", "data": {"text": response.answer}})
                return response.model_copy(deep=True)
            async with self.locks.setdefault(request.session_id, asyncio.Lock()):
                if request.session_id in self.closed_sessions:
                    raise RequestConflict("session is closed")
                binding = hashlib.sha256(f"{request.channel}:{request.channel_identity}:{request.config}".encode()).hexdigest()
                session = self.sessions.setdefault(request.session_id, {"binding": binding, "turn": 0, "messages": []})
                if session["binding"] != binding:
                    raise RequestConflict("session identity/config cannot change")
                session["turn"] += 1
                session.pop("force_readback", None)
                ctx = TurnContext(request=request, service=self, session=session, emit=emit, vault=session.setdefault("vault", {}))
                initial = {"request_id": request.request_id, "session_id": request.session_id, "text": "", "customer": {}, "memory": {}, "call_brief": {}, "route": "unknown", "messages": [], "pending": [], "tool_calls": [], "rag": {"chunks": []}, "rounds": 0, "draft": "", "answer": "", "repairs": 0, "verdicts": [], "status": "ok", "writes": [], "stages": [], "errors": [], "trace": {}, "timings": {}}
                try:
                    state = await asyncio.wait_for(self.graph.compiled.ainvoke(initial, config={"configurable": {"thread_id": request.session_id}, "recursion_limit": 60}, context=ctx), self.deadline)
                except Exception as exc:
                    checkpoint = await self.graph.compiled.aget_state({"configurable": {"thread_id": request.session_id}})
                    if checkpoint.values.get("request_id") == request.request_id:
                        initial.update(checkpoint.values)
                    initial.update(text=redact(request.text), answer=FALLBACK, status="fallback", errors=initial.get("errors", []) + ["turn_failed:" + type(exc).__name__])
                    if not ctx.customer_id:
                        ctx.customer_id = "unresolved"
                    if not initial["call_brief"]:
                        from AgentHarness.core.briefs.interface import build_brief
                        initial["call_brief"] = build_brief({}, {}, request.session_id, "[CONTACT_PHONE]", request.call_date.isoformat())
                    # Never retry graph/tool operations on deadline; outcome may be uncertain.
                    initial.update(await self.graph.write_trace(initial, ctx))
                    state = initial
                validate_btc(state["call_brief"], "call_brief.schema.json")
                validate_btc(state["trace"], "trace_log.schema.json")
                diagnostics = {"request_id": request.request_id, "session_id": request.session_id, "model": self.llm.model, "parameters": getattr(self.llm, "parameters", {}), "prompt_version": PROMPT_VERSION, "stages": state["stages"], "stage_ms": state["timings"], "guardrails": state["verdicts"], "errors": state["errors"], "provider_first_token_ms": ctx.provider_first_token_ms, "stream_mode": "buffered_guarded", "generated_at": now()}
                self.persist("trace.jsonl", state["trace"])
                self.persist("diagnostics.jsonl", diagnostics)
                response = ChatResponse(request_id=request.request_id, session_id=request.session_id, answer=state["answer"], status=state["status"], call_brief=state["call_brief"], trace_id=request.request_id, latency=state["trace"]["latency"])
                self.cache[request.request_id] = (fingerprint, response)
                if emit:
                    await emit({"event": "answer", "data": {"text": response.answer}})
                return response

    def persist(self, filename, record):
        self.output_dir.mkdir(parents=True, exist_ok=True)
        with (self.output_dir / filename).open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(clean(record), ensure_ascii=False) + "\n")

    async def end_session(self, session_id):
        async with self.locks.setdefault(session_id, asyncio.Lock()):
            if session_id not in self.sessions:
                return {"ok": False, "error": "unknown_session"}
            result = await self.memory.end_session(session_id)
            self.closed_sessions.add(session_id)
            return result


