"""The agent's tools: BTC's 9 business tools reached through the `mcp-catalog` server, plus
`privacy__delete_data` (ours, QT-06) and `memory__search` (ours, over `mcp-memory`, read-only).

This file is the harness policy layer; the servers hold no notion of a call:
- Tool names use `__` instead of `.` (`crm.get_customer` → `crm__get_customer`); argument names follow
  `schemas/tools.schema.json`.
- `on` (call date) comes from `CallState.on`; hidden from the LLM.
- PII: the LLM never sees a phone number. `customer_phone` is filled from `state.customer` (or from the vault
  via `phone_ref="[PHONE_n]"` for another recipient); addresses are `[ADDRESS_n]` tokens restored from the
  vault; phones in results are replaced by vault tokens (`core/loop/pii.py`).
- `crm__get_customer` returns full data only for the customer identified in `state.customer` (known, verified);
  otherwise names and honorifics only. `order__status` returns full orders only for that customer's orders.
- `order__create` only takes a SKU quoted in this call (`pricing__get_quote`, a variant of a quoted product
  counts) or in the Call Brief; otherwise `{"error": "sku_not_quoted"}`.
- Server failures: timeout → `{"error": "tool_timeout"}`, protocol error → `{"error": "tool_error"}`; the
  prompt tells the agent to say it will check again rather than invent a result.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Annotated, Literal

import re

from langchain.tools import ToolRuntime
from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, Field

from core.btc_tools import load_btc_tools  # noqa: F401 (re-exported for tests)
from core.loop import pii
from core.loop.context import CallContext
from core.loop.state import CallState
from core.mcp.client import MCPClient, ToolError
from core.mcp.proxies import CATALOG, MEMORY
from core.loop.router import fold
from core.memory.consolidate import tool_calls

PHONE_REF = "SĐT người nhận nếu khác SĐT khách, dạng [PHONE_n]; bỏ trống = SĐT khách"


class QuoteLine(BaseModel):
    sku: str = Field(description="SKU hoặc variant_sku")
    qty: int = Field(default=1, description="Số máy")


class OrderLine(QuoteLine):
    price_vnd: int = Field(description="Giá MỘT máy sau KM, lấy từ pricing__quote_order (units[].final_price_vnd)")


def in_memory_client() -> MCPClient:
    """Client over an in-process `mcp-catalog` with its own BTC state (tests, and callers without servers)."""
    from mcp_servers.catalog.server import build_server

    return MCPClient({CATALOG: build_server(load_btc_tools())}).start()


UNKNOWN_SKU = ("Mã này không có trong catalog (mã sai, KHÔNG phải hết hàng). Gọi catalog__search theo tên mẫu khách "
               "nói để lấy đúng SKU rồi tra lại; không báo khách là hết hàng.")


def _sku(value: str | None) -> str | None:
    return value.strip().upper() if isinstance(value, str) else value


def _offered(state: CallState) -> set[str]:
    """SKUs the customer was offered: quoted in this call or listed in the Call Brief."""
    quoted = set()
    for _, name, _, r in tool_calls(state.get("messages", [])):
        if r.get("error"):
            continue
        if name == "pricing__get_quote" and r.get("sku"):
            quoted.add(r["sku"])
        elif name == "pricing__quote_order":
            quoted |= {u["sku"] for u in r.get("units", []) if u.get("sku")}
    brief = state.get("brief") or {}
    return quoted | {p["sku"] for p in brief.get("products_advised", [])}


def _is_offered(sku: str | None, offered: set[str]) -> bool:
    return bool(sku) and any(sku == s or sku.startswith(f"{s}-") for s in offered)


def _full_access(customer: dict) -> bool:
    """Known and verified: tools may return that customer's orders and history."""
    return customer.get("status") == "known" and customer.get("verified", True)


class HandoffBrief(BaseModel):
    """BTC `schemas/handoff_brief.schema.json`. `customer_phone`, `customer_id`, `generated_at` are set by the harness."""

    customer_phone: str | None = Field(None, description="Bỏ trống: hệ thống tự điền SĐT khách")
    customer_name: str | None = None
    customer_id: str | None = Field(None, description="ID trong CRM nếu đã nhận diện")
    channel: Literal["hotline", "chat_fanpage", "zalo_oa", "web_chat", "other"] | None = None
    escalation_reason: Literal[
        "cau_hoi_y_te", "ngoai_pham_vi_tai_lieu", "khach_yeu_cau_gap_nguoi",
        "khieu_nai_nghiem_trong", "loi_he_thong", "khach_mat_kien_nhan", "khac",
    ]
    escalation_reason_detail: str | None = Field(None, description="Câu hỏi/nội dung cụ thể khiến phải chuyển")
    conversation_summary: str = Field(
        description="2–5 câu: khách cần gì, đã tư vấn gì, đang ở đâu trong quy trình",
        min_length=20, max_length=800,
    )
    product_advised: str | None = Field(description="SKU hoặc variant_sku đã tư vấn, null nếu chưa có")
    price_quoted_vnd: int | None = Field(description="Giá đã báo, null nếu chưa báo")
    promo_code: str | None = None
    facts_confirmed: dict = Field(default_factory=dict, description="Slot đã xác nhận, để người nhận không hỏi lại")
    open_questions: list[str] = Field(description="Câu khách hỏi mà agent chưa trả lời được")
    sentiment: Literal["binh_thuong", "hai_long", "kho_chiu", "gian"] | None = None
    next_action: str = Field(description="Người nhận nên làm gì ngay")


# How many items the customer asked for, in their own words ("lấy thêm 1 máy", "ừ 2 cái"): folded text, a number
# (digits or a word) before a unit, in a turn with a buying word. Ambiguous words ("sáu" = "sau", "tư" = "từ") are left out.
QTY_WORDS = {"mot": 1, "hai": 2, "ba": 3, "bon": 4, "nam": 5, "bay": 7, "tam": 8, "chin": 9, "muoi": 10}
QTY_RX = re.compile(r"\b(them\s+)?(\d{1,2}|" + "|".join(QTY_WORDS) + r")\s+(may|cai|chiec|bo|doi|hop|goi|chai|tui|thung|con)\b")
BUY_RX = re.compile(r"\b(lay|mua|dat|len don|chot|them|u|ok|dung|giao|ship)\b")


def stated_qty(texts: list[str]) -> tuple[set[int], str] | None:
    """(quantities the order may have, the customer's words) from the latest customer turn that states one quantity
    with a buying word; None when no turn does or that turn names several quantities ("4 cái quạt với 1 cái nồi").
    "thêm N" right after another quantity in this call also allows the sum (2 cái, then "thêm 1 cái" = 3)."""
    said = []
    for text in texts:
        folded = fold(text)
        if text.startswith("[Hệ thống:") or not BUY_RX.search(folded):
            continue
        found = {(int(m.group(2)) if m.group(2).isdigit() else QTY_WORDS[m.group(2)], bool(m.group(1)))
                 for m in QTY_RX.finditer(folded)}
        if found:
            said.append((found, text))
    if not said or len({n for n, _ in said[-1][0]}) != 1:
        return None
    n, more = next(iter(said[-1][0]))
    allowed = {n}
    if more and len(said) > 1 and len({m for m, _ in said[-2][0]}) == 1:
        allowed.add(next(iter(said[-2][0]))[0] + n)
    return allowed, said[-1][1]


def build_tools(client: MCPClient | None = None, memory: bool = False) -> list[BaseTool]:
    """Tools over `client` (`in_memory_client()` when None). `memory=True` adds `memory__search` (needs the
    `memory` server on the client)."""
    client = client or in_memory_client()

    def on_of(runtime: ToolRuntime[CallContext, CallState]) -> str:
        return runtime.state.get("on") or "2026-10-15"

    def vault_of(runtime: ToolRuntime[CallContext, CallState]) -> dict:
        return runtime.state.get("pii") or {}

    def phone_of(runtime: ToolRuntime[CallContext, CallState], ref: str | None = None) -> str | None:
        """Real phone for a tool call: `ref` (vault token, or a raw phone) or the identified customer's phone."""
        if ref:
            value = pii.restore(ref, vault_of(runtime))
            if pii.is_phone(value):
                return value
        return (runtime.state.get("customer") or {}).get("phone")

    async def run(name: str, **kwargs) -> dict:
        try:
            return await client.call(CATALOG, name, {k: v for k, v in kwargs.items() if v is not None})
        except ToolError as exc:
            return {"error": "tool_error", "detail": str(exc)[:200]}

    def dump(result: dict, runtime: ToolRuntime[CallContext, CallState] | None = None) -> str:
        text = json.dumps(result, ensure_ascii=False)
        return pii.hide(text, vault_of(runtime)) if runtime is not None else text

    async def call(name: str, runtime: ToolRuntime[CallContext, CallState] | None = None, **kwargs) -> str:
        return dump(await run(name, **kwargs), runtime)

    async def _resolve_sku(value: str | None) -> str | None:
        """A catalog SKU for what the model passed: a real `SKU-...` as is; a made-up one ("SKU-F409", E16) or a
        product name ("Combi Sugocal") → the SKU when the catalog has exactly one match; else None."""
        text = _sku(value)
        if not text:
            return None
        if (await run("catalog__search", sku=text)).get("items"):
            return text
        # "SKU-F409", "SAMSUNG-AX40", "Combi Sugocal": search by the words of the code / name
        code = text[4:] if text.startswith("SKU-") else value.strip()
        queries = [code, code.replace("-", " "), re.sub(r"(?<=[A-Za-z])(?=\d)", "-", code)]
        for query in dict.fromkeys(queries):
            items = (await run("catalog__search", query=query)).get("items") or []
            if len(items) == 1:
                return items[0]["sku"]
        return None

    @tool("crm__get_customer")
    async def crm_get_customer(
        runtime: ToolRuntime[CallContext, CallState],
        phone: Annotated[str | None, "SĐT khách, dạng [PHONE_n]"] = None,
        zalo_id: Annotated[str | None, "Zalo ID"] = None,
        fb_id: Annotated[str | None, "Facebook ID"] = None,
    ) -> str:
        """Tra khách theo SĐT hoặc định danh kênh. Trả về customer + đơn và phiên cũ.
        `ambiguous=true` khi SĐT thuộc ≥2 hồ sơ: phải hỏi xác nhận danh tính."""
        result = await run("crm__get_customer", phone=phone_of(runtime, phone) if phone else None,
                           zalo_id=zalo_id, fb_id=fb_id)
        current = runtime.state.get("customer") or {}
        forgotten = (runtime.state.get("brief") or {}).get("forgotten")  # QT-06: treated as a new customer
        if result.get("ambiguous"):
            names = [{"name": c["name"], "honorific": c["honorific"]} for c in result["candidates"]]
            result = {"found": True, "ambiguous": True, "candidates": names}
        elif result.get("found") and (forgotten or not (
            _full_access(current) and current.get("customer_id") == result["customer_id"]
        )):
            result = {"found": True, "ambiguous": False, "name": result["name"], "honorific": result["honorific"]}
        return dump(result, runtime)

    @tool("catalog__search")
    async def catalog_search(
        query: Annotated[str | None, "Từ khóa có dấu, mọi từ phải có trong tên/hãng/danh mục/SKU"] = None,
        category: Annotated[str | None, "Tiền tố danh mục, vd 'gia-dung/may-loc-khong-khi'"] = None,
        sku: Annotated[str | None, "SKU hoặc variant_sku"] = None,
        max_price_vnd: Annotated[int | None, "Giá niêm yết tối đa"] = None,
        min_room_area_m2: Annotated[int | None, "Diện tích phòng tối thiểu (máy lọc)"] = None,
        include_discontinued: Annotated[bool, "Lấy cả SKU ngừng bán"] = False,
    ) -> str:
        """Tìm sản phẩm trong catalog. Giá ở đây là giá niêm yết, chưa có khuyến mãi.
        max_price_vnd lọc cứng: rỗng nghĩa là không có mẫu trong tầm đó, không phải hết hàng. Tối đa 2 lần tìm:
        không ra thì tìm lại cùng category bỏ max_price_vnd, giới thiệu mẫu gần nhất còn hàng kèm chênh giá; vẫn
        không có thì nói hiện bên em hết loại này. Không hỏi khách nâng ngân sách, không tìm lại cùng một kiểu."""
        return await call(
            "catalog__search", query=query, category=category, sku=_sku(sku), max_price_vnd=max_price_vnd,
            min_room_area_m2=min_room_area_m2, include_discontinued=include_discontinued,
        )

    @tool("inventory__check")
    async def inventory_check(sku: Annotated[str, "SKU hoặc variant_sku"], runtime: ToolRuntime[CallContext, CallState]) -> str:
        """Kiểm tra tồn kho tại ngày cuộc gọi. Hết hàng có thể kèm `restock_expected`;
        SKU ngừng bán kèm `successor_sku`."""
        resolved = await _resolve_sku(sku)
        if not resolved:
            return dump({"error": "unknown_sku", "detail": UNKNOWN_SKU})
        return await call("inventory__check", sku=resolved, on=on_of(runtime))

    @tool("pricing__get_quote")
    async def pricing_get_quote(
        sku: Annotated[str, "SKU hoặc variant_sku"],
        runtime: ToolRuntime[CallContext, CallState],
        qty: Annotated[int, "Số lượng"] = 1,
        phone_ref: Annotated[str | None, PHONE_REF] = None,
        address: Annotated[str | None, "Địa chỉ giao (xét KM theo vùng), dạng [ADDRESS_n] nếu đã có"] = None,
        basket_skus: Annotated[list[str] | None, "Các SKU KHÁC trong cùng đơn, không gồm `sku`"] = None,
    ) -> str:
        """Giá cuối 1 đơn vị sau khuyến mãi còn hiệu lực tại ngày cuộc gọi (chọn KM có lợi nhất).
        Phải gọi tool này trước khi báo giá hoặc tạo đơn."""
        resolved = await _resolve_sku(sku)
        if not resolved:
            return dump({"error": "unknown_sku", "detail": UNKNOWN_SKU})
        return await call(
            "pricing__get_quote", runtime, sku=resolved, on=on_of(runtime), qty=qty,
            customer_phone=phone_of(runtime, phone_ref), address=pii.restore(address, vault_of(runtime)),
            basket_skus=[_sku(s) for s in basket_skus] if basket_skus else None,
        )

    @tool("pricing__quote_order")
    async def pricing_quote_order(
        lines: Annotated[list[QuoteLine], "Các dòng của đơn: [{sku, qty}]"],
        runtime: ToolRuntime[CallContext, CallState],
        phone_ref: Annotated[str | None, PHONE_REF] = None,
        address: Annotated[str | None, "Địa chỉ giao (xét KM theo vùng), dạng [ADDRESS_n] nếu đã có"] = None,
    ) -> str:
        """Giá TỪNG MÁY của một đơn nhiều dòng tại ngày cuộc gọi. Bắt buộc dùng thay pricing__get_quote khi đơn có
        từ 2 máy lọc không khí trở lên: chỉ một máy (rẻ nhất) được giảm 50% (AIR-2ND-50), mỗi máy tối đa một KM.
        Trả `units` (giá từng máy), `total_vnd`; giá mỗi máy dùng cho order__create(lines=...)."""
        return await call(
            "pricing__quote_order", runtime, lines=[{"sku": _sku(ln.sku), "qty": ln.qty} for ln in lines],
            on=on_of(runtime), customer_phone=phone_of(runtime, phone_ref), address=pii.restore(address, vault_of(runtime)),
        )

    @tool("order__create")
    async def order_create(
        runtime: ToolRuntime[CallContext, CallState],
        sku: Annotated[str | None, "SKU hoặc variant_sku (đơn một sản phẩm; bỏ trống khi dùng lines)"] = None,
        qty: Annotated[int, "Số lượng"] = 1,
        price_vnd: Annotated[int | None, "Giá 1 đơn vị SAU khuyến mãi, lấy từ pricing__get_quote"] = None,
        lines: Annotated[list[OrderLine] | None, "Đơn nhiều dòng: [{sku, qty, price_vnd}], giá MỘT máy từ "
                         "pricing__quote_order; máy cùng SKU khác giá thì mỗi máy một dòng qty=1"] = None,
        promo_code: Annotated[str | None, "Mã KM đã báo khách"] = None,
        payment: Annotated[Literal["COD", "bank", "momo", "zalopay"], "Cách thanh toán"] = "COD",
        address: Annotated[str | None, "Địa chỉ giao, dạng [ADDRESS_n] nếu đã có"] = None,
        phone_ref: Annotated[str | None, PHONE_REF] = None,
        basket_skus: Annotated[list[str] | None, "Chỉ khi TÁCH đơn: các máy lọc không khí ở đơn khác cùng ngày"] = None,
    ) -> str:
        """Tạo MỘT đơn: `sku + qty + price_vnd` (một sản phẩm) hoặc `lines` (nhiều dòng). Lỗi có thể gặp:
        sku_not_quoted (chưa báo giá mẫu này), out_of_stock, price_mismatch (giá khác báo giá, kèm expected_units),
        cod_limit_exceeded (>10tr)."""
        phone = phone_of(runtime, phone_ref)
        if not phone:
            return dump({"error": "missing_phone", "detail": "Chưa có SĐT khách. Xin khách SĐT nhận hàng rồi truyền "
                         "phone_ref=[PHONE_n]."})
        items = [{"sku": await _resolve_sku(ln.sku), "qty": ln.qty, "price_vnd": ln.price_vnd} for ln in lines] if lines \
            else [{"sku": await _resolve_sku(sku), "qty": qty, "price_vnd": price_vnd}]
        if any(not it["sku"] for it in items):
            return dump({"error": "unknown_sku", "detail": "Không tìm thấy mẫu này trong catalog. Gọi catalog__search để lấy "
                         "đúng SKU rồi tạo đơn lại."})
        # one order per product per call: lines already ordered in this call are dropped (the model lost track);
        # nothing new left → the existing order id is handed back instead of a second order
        done, existing = set(), None
        for _t, name, _a, r in tool_calls(runtime.state.get("messages", [])):
            if name == "order__create" and r.get("order_id") and not r.get("error"):
                done |= {r.get("sku")} | {ln.get("sku") for ln in r.get("lines") or []} | set(r.get("_skus") or [])
                existing = r["order_id"]
        fresh = [it for it in items if it["sku"] not in done]
        # quantity against the customer's words (E13: "lấy thêm 1 máy" ordered as 2): one product only, warned once
        if fresh and len({it["sku"] for it in fresh}) == 1:
            total = sum(it["qty"] for it in fresh)
            stated = stated_qty([m.text for m in runtime.state.get("messages", []) if isinstance(m, HumanMessage)])
            warned = any(name == "order__create" and r.get("error") == "qty_mismatch" and r.get("qty") == total
                         for _t, name, _a, r in tool_calls(runtime.state.get("messages", [])))
            if stated and total not in stated[0] and not warned:
                return dump({"error": "qty_mismatch", "qty": total, "customer_said": stated[1],
                             "detail": f"Đơn có {total} sản phẩm nhưng lời khách gần nhất là \"{stated[1]}\". Mua thêm sau "
                                       "đơn cũ thì số lượng là số khách nói mua thêm, không cộng máy đã mua. Tạo lại đơn "
                                       "đúng số khách nói; nếu khách thật sự muốn số khác thì đọc lại và hỏi xác nhận."})
        if not fresh:
            return dump({"error": "duplicate_order", "order_id": existing, "detail": "Đơn cho mẫu này đã tạo trong cuộc "
                         "gọi này rồi. Không tạo lại; đọc lại mã đơn đã có cho khách, cần đổi thì dùng order__update."})
        # a SKU the customer was never quoted in this call: quote it now (the price check below still applies), so a
        # model that goes straight to order__create does not stall on "sku_not_quoted"
        offered = _offered(runtime.state)
        for it in fresh:
            if not _is_offered(it["sku"], offered):
                q = await run("pricing__get_quote", sku=it["sku"], on=on_of(runtime), customer_phone=phone,
                              address=pii.restore(address, vault_of(runtime)))
                if q.get("error"):
                    return dump({"error": "sku_not_quoted", "detail": f"Không báo giá được mẫu {it['sku']}: {q.get('error')}."})
                if it["price_vnd"] is None:
                    it["price_vnd"] = q.get("final_price_vnd")
        single = len(fresh) == 1 and not lines
        created = await run(
            "order__create", customer_phone=phone, sku=fresh[0]["sku"] if single else None, qty=fresh[0]["qty"] if single else 1,
            price_vnd=fresh[0]["price_vnd"] if single else None, lines=None if single else fresh,
            promo_code=promo_code, payment=payment, address=pii.restore(address, vault_of(runtime)), on=on_of(runtime),
            basket_skus=[_sku(s) for s in basket_skus] if basket_skus else None,
        )
        if isinstance(created, dict) and created.get("error") == "price_mismatch":
            units = created.get("expected_units") or []
            if len(units) == 1:
                created = {**created, "expected_price_vnd": units[0].get("price_vnd")}
            created["detail"] = ("Giá trong đơn khác giá hiện hành. Tạo lại đơn với đúng giá trong expected_units / "
                                 "expected_price_vnd và nói giá đó cho khách.")
        if isinstance(created, dict) and created.get("order_id") and not created.get("error"):
            created = {**created, "_skus": [it["sku"] for it in fresh]}
        return dump(created, runtime)

    @tool("order__status")
    async def order_status(
        runtime: ToolRuntime[CallContext, CallState],
        order_id: Annotated[str | None, "Mã đơn"] = None,
        by_phone: Annotated[bool, "True = tra theo SĐT khách đang nói chuyện"] = False,
    ) -> str:
        """Tra đơn theo mã đơn hoặc theo SĐT khách (gồm đơn cũ trong CRM và đơn vừa tạo)."""
        current = runtime.state.get("customer") or {}
        result = await run("order__status", order_id=order_id, customer_phone=current.get("phone") if by_phone else None)
        mine = set()
        if _full_access(current) and current.get("phone"):
            own = await run("order__status", customer_phone=current["phone"])
            mine = {o["order_id"] for o in own.get("orders", [])}
        result["orders"] = [o if o.get("order_id") in mine else {"order_id": o.get("order_id"), "status": o.get("status")}
                            for o in result.get("orders", [])]
        return dump(result, runtime)

    @tool("order__update")
    async def order_update(
        order_id: Annotated[str, "Mã đơn"],
        action: Annotated[Literal["exchange_size", "exchange_product", "return", "update_address"], "Việc cần làm"],
        runtime: ToolRuntime[CallContext, CallState],
        new_variant_sku: Annotated[str | None, "variant_sku mới, bắt buộc khi đổi size/sản phẩm"] = None,
        reason: Annotated[str | None, "Lý do"] = None,
    ) -> str:
        """Đổi size/sản phẩm hoặc trả hàng theo chính sách DT-03/DT-07. Trả phí, chênh lệch, tiền hoàn."""
        return await call(
            "order__update", runtime, order_id=order_id, action=action, new_variant_sku=_sku(new_variant_sku),
            reason=reason, on=on_of(runtime),
        )

    @tool("schedule__callback")
    async def schedule_callback(
        callback_at: Annotated[str, "Thời điểm ISO 'YYYY-MM-DDTHH:MM', đã quy đổi từ lời khách theo ngày cuộc gọi"],
        runtime: ToolRuntime[CallContext, CallState],
        note: Annotated[str | None, "Ghi chú cho lần gọi lại"] = None,
        phone_ref: Annotated[str | None, PHONE_REF] = None,
    ) -> str:
        """Đặt lịch gọi lại. Gọi ngay trong lượt khách nêu thời điểm (kể cả câu ngắn "10h sáng mai nha"), một lần
        cho mỗi thời điểm. Lịch chỉ tồn tại khi tool trả `callback_id`: chưa gọi thì không nói "đã đặt / đã ghi lịch".
        Khách nói khoảng giờ ("3-5h chiều") thì đặt mốc đầu. Nếu rơi vào ngày nghỉ/ngoài giờ, lịch bị dời
        (`moved_from`) và phải báo khách thời điểm mới."""
        phone = phone_of(runtime, phone_ref)
        if not phone:
            return dump({"error": "missing_phone", "detail": "Chưa có SĐT để gọi lại. Xin khách SĐT rồi truyền phone_ref."})
        return await call("schedule__callback", runtime, customer_phone=phone, callback_at=callback_at,
                          note=pii.restore(note, vault_of(runtime)))

    @tool("handoff__transfer")
    async def handoff_transfer(brief: HandoffBrief, runtime: ToolRuntime[CallContext, CallState]) -> str:
        """Chuyển máy cho người thật kèm handoff brief. Chỉ dùng khi ngoài phạm vi (y tế, khiếu nại nặng,
        khách đòi gặp người...)."""
        # One transfer per call: a second one is answered with the first ticket (the model looped on it).
        done = [r for _t, name, _a, r in tool_calls(runtime.state.get("messages", []))
                if name == "handoff__transfer" and r.get("ticket_id")]
        if done:
            return dump({"error": "already_transferred", "ticket_id": done[0]["ticket_id"],
                         "detail": "Đã chuyển máy trong cuộc này. Không gọi lại handoff__transfer; trả lời khách "
                                   "ngắn rằng nhân viên chuyên môn sẽ liên hệ."})
        payload = brief.model_dump()
        payload["customer_phone"] = phone_of(runtime, payload.get("customer_phone")) or ""
        current = runtime.state.get("customer") or {}
        payload["customer_id"] = payload.get("customer_id") or (current.get("customer_id") if not current.get("provisional") else None)
        payload["generated_at"] = datetime.now().isoformat(timespec="seconds")
        return await call("handoff__transfer", runtime, brief=payload)

    @tool("privacy__delete_data")
    def privacy_delete_data(reason: Annotated[str | None, "Lời khách, ngắn"] = None) -> str:
        """Ghi nhận yêu cầu xóa dữ liệu cá nhân (QT-06). Chỉ gọi sau khi đã hỏi xác nhận lại một câu và khách
        đồng ý. Hồ sơ và lịch sử tư vấn bị xóa khi kết thúc cuộc gọi; lịch sử đơn hàng vẫn giữ."""
        return dump({"ok": True, "delete_within_hours": 72, "kept": "lịch sử đơn hàng (SĐT ẩn danh)",
                     "after": "khách gọi lại được coi là khách mới"})

    @tool("memory__search")
    async def memory_search(
        query: Annotated[str, "Từ khóa: sản phẩm, đơn, điều khách từng nói"],
        runtime: ToolRuntime[CallContext, CallState],
    ) -> str:
        """Tìm trong lịch sử các cuộc trước của chính khách này (chỉ đọc). Dùng khi khách nhắc chuyện cũ mà
        Call Brief không có."""
        current = runtime.state.get("customer") or {}
        if not _full_access(current):
            return dump({"hits": [], "detail": "Chưa xác định khách, không tra lịch sử."})
        try:
            result = await client.call(MEMORY, "memory__search", {"customer_id": current["customer_id"], "query": query})
        except ToolError as exc:
            result = {"hits": [], "error": "tool_error", "detail": str(exc)[:200]}
        return dump(result, runtime)

    tools = [
        crm_get_customer, catalog_search, inventory_check, pricing_get_quote, pricing_quote_order, order_create,
        order_status, order_update, schedule_callback, handoff_transfer, privacy_delete_data,
    ]
    return tools + [memory_search] if memory else tools
