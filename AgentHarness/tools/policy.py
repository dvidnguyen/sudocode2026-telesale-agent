"""Business authorization before BTC tool execution. No model or graph loop here."""

import copy
import hashlib
import json
import re

import jsonschema

from AgentHarness.contracts.validation import validate_btc
from AgentHarness.graph.utils import conversation, now
from AgentHarness.tools.capabilities import allowed_tools

SIDE_EFFECTS = {"order.create", "order.update", "schedule.callback", "handoff.transfer"}
ORDER_DECLINED = re.compile(
    r"\b(?:không|chưa)\s+(?:đồng ý|xác nhận|mua|chốt)|đừng\s+(?:tạo|lên|đặt)|(?:hủy|huỷ)\s+đơn",
    re.I,
)
CONTACT_DECLINED = re.compile(
    r"(?:đừng|khỏi|ngừng|dừng|không\s+(?:muốn|cần)?)\s*(?:(?:shop|em|bạn)\s+)?(?:gọi|liên hệ)|(?:hủy|huỷ)\s+(?:lịch|cuộc gọi)",
    re.I,
)


def confirms_order(text: str) -> bool:
    """A refusal or conditional response is not permission to create an order."""
    if ORDER_DECLINED.search(text) or re.search(
        r"\b(?:nhưng|nếu|khoan|chờ)\b|trước khi|sau khi", text, re.I
    ):
        return False
    return bool(re.search(r"\b(?:đồng ý|đúng rồi|xác nhận|ok|ừ|vâng)\b", text, re.I))


class ToolExecutor:
    def __init__(self, tools):
        self.tools = tools
        self.created_orders: dict[str, set[str]] = {}

    async def _customer_orders(self, state, ctx):
        result = await self.tools.call("order.status", {"customer_phone": ctx.phone})
        orders = result.get("orders", [])
        if ctx.session.confirmed_customer is not None:
            # Shared-phone ownership comes from the selected CRM customer,
            # not all records returned by the reference phone lookup.
            permitted = {
                order["order_id"] for order in state["customer"].get("orders", [])
            }
            permitted |= self.created_orders.get(ctx.customer_id, set())
            orders = [order for order in orders if order["order_id"] in permitted]
        return orders

    async def execute(self, name, arguments, state, ctx):
        args = ctx.restore(copy.deepcopy(arguments))
        allowed = {s["name"] for s in await self.tools.list_tools()}
        if name not in allowed:
            return {"error": "unknown_tool"}, {}
        if name not in allowed_tools(state["route"]):
            return {"error": "tool_not_allowed_for_route"}, {}
        if name == "crm.get_customer":
            # Identity is exclusively established by harness, not by model-supplied identifiers.
            return state["customer"], {}
        if state["customer"].get("ambiguous"):
            return {"error": "identity_unresolved"}, {}
        for key in ("phone", "customer_phone", "fb_id", "zalo_id", "on"):
            args.pop(key, None)
        if name in (
            "inventory.check",
            "pricing.get_quote",
            "order.create",
            "order.update",
        ):
            args["on"] = ctx.request.call_date.isoformat()
        if name in (
            "order.create",
            "order.status",
            "schedule.callback",
            "pricing.get_quote",
        ):
            args["customer_phone"] = ctx.phone
        if name in SIDE_EFFECTS and not re.fullmatch(r"0\d{9}", ctx.phone):
            return {"error": "missing_verified_phone"}, args
        if name == "schedule.callback":
            rejection = self._validate_callback(args, state, ctx)
            if rejection is not None:
                return rejection
        if name in ("order.update", "order.status"):
            orders = await self._customer_orders(state, ctx)
            if args.get("order_id") and args["order_id"] not in {
                order["order_id"] for order in orders
            }:
                return {"error": "order_not_owned"}, args
            if name == "order.status":
                if args.get("order_id"):
                    orders = [
                        order
                        for order in orders
                        if order["order_id"] == args["order_id"]
                    ]
                return {"orders": orders}, args
        if name == "handoff.transfer":
            rejection = self._prepare_handoff(args, state, ctx)
            if rejection is not None:
                return rejection
        signature_args = copy.deepcopy(args)
        if name == "handoff.transfer":
            signature_args["brief"].pop("generated_at", None)
        signature = hashlib.sha256(
            json.dumps(
                [ctx.request.request_id, name, signature_args], sort_keys=True
            ).encode()
        ).hexdigest()
        actions = ctx.session.actions
        # Check completed actions before requiring another confirmation. A tool
        # batch can contain the same order twice with different tool-call IDs.
        if name in SIDE_EFFECTS and signature in actions:
            return actions[signature], args
        if name == "order.create":
            rejection = self._confirm_order(args, state, ctx)
            if rejection is not None:
                return rejection
        # For non-idempotent tools, one execution per identical action in this request.
        if name in SIDE_EFFECTS and ctx.session.uncertain_action:
            return {
                "error": "previous_action_outcome_unknown",
                "next_action": "verify_state_before_retry",
            }, args
        if name in SIDE_EFFECTS:
            ctx.session.uncertain_action = name
        result = await self.tools.call(name, args)
        if name in SIDE_EFFECTS:
            ctx.session.uncertain_action = ""
            actions[signature] = result
        if name == "order.create" and result.get("order_id"):
            self.created_orders.setdefault(ctx.customer_id, set()).add(
                result["order_id"]
            )
            ctx.session.proposal = None
        return result, args

    def _validate_callback(self, args, state, ctx):
        if CONTACT_DECLINED.search(state["text"]):
            return {"error": "customer_declined_contact"}, args
        requested = args.get("callback_at", "")
        try:
            from datetime import datetime

            when = datetime.fromisoformat(requested)
        except (ValueError, TypeError):
            return {"error": "invalid_callback_time"}, args
        user_context = (
            state["text"]
            + " "
            + " ".join(
                m["content"]
                for m in conversation(state["messages"][:-1])
                if m["role"] == "user"
            )
        )
        times = [
            (int(m[1]), int(m[2] or 0))
            for m in re.finditer(r"\b(\d{1,2})(?::|h|\s*giờ)\s*(\d{2})?", user_context)
        ]
        if (
            when.date().isoformat() not in user_context
            or (when.hour, when.minute) not in times
        ):
            return {
                "error": "callback_time_not_confirmed",
                "next_action": "ask_customer_for_date_and_time",
            }, args

    def _prepare_handoff(self, args, state, ctx):
        if state["route"] != "handoff":
            return {"error": "handoff_not_required"}, args
        brief = args.get("brief", {})
        brief.update(
            customer_phone=ctx.phone,
            customer_id=ctx.customer_id,
            customer_name=state["customer"].get("name"),
            generated_at=now(),
            channel=ctx.request.channel,
        )
        args["brief"] = brief
        try:
            validate_btc(brief, "handoff_brief.schema.json")
        except jsonschema.ValidationError:
            return {"error": "brief_invalid"}, args

    def _confirm_order(self, args, state, ctx):
        if ORDER_DECLINED.search(state["text"]):
            ctx.session.proposal = None
            return {"error": "customer_declined_order"}, args
        required = ("sku", "qty", "price_vnd", "address", "payment")
        if any(args.get(k) in (None, "") for k in required):
            return {
                "error": "missing_order_information",
                "required": list(required),
            }, args
        if args["qty"] <= 0 or "[PII_" in args["address"]:
            return {"error": "invalid_order_information"}, args
        known_address = args["address"].strip() in ctx.request.text
        previous_proposal = (ctx.session.proposal or {}).get("args", {})
        if not known_address and args["address"] != previous_proposal.get("address"):
            return {"error": "address_not_supplied_by_customer"}, args
        proposal = ctx.session.proposal
        confirmed = confirms_order(state["text"])
        same = proposal and all(
            args.get(k) == proposal["args"].get(k) for k in required
        )
        last = conversation(state["messages"][:-1])[-1:]
        readback_shown = bool(
            proposal and last and last[0]["content"] == proposal["readback"]
        )
        if not (confirmed and same and readback_shown):
            readback = f"Anh/chị xác nhận đơn {args['sku']}, số lượng {args['qty']}, giá mỗi sản phẩm {args['price_vnd']:,} đồng, tổng {args['price_vnd'] * args['qty']:,} đồng, giao về địa chỉ đã cung cấp, thanh toán {args['payment']} đúng không ạ?"
            ctx.session.proposal = {"args": args, "readback": readback}
            ctx.session.force_readback = readback
            return {"error": "confirmation_required", "readback": readback}, args
