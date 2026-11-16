from __future__ import annotations

import difflib
import inspect
from types import ModuleType

from simulator.types import ToolCall

# Catalog category slugs, for catalog.search (BTC matches the start of the slug).
CATEGORIES = ("gia-dung/combo", "gia-dung/may-loc-khong-khi", "gia-dung/may-loc-nuoc", "gia-dung/noi-chien",
              "gia-dung/phu-kien", "gia-dung/quat", "me-be", "thoi-trang/ao-khoac", "thoi-trang/giay",
              "thoi-trang/phu-kien")

# Tên tool + tham số giữ đúng schemas/tools.schema.json để transcript map được sang trace/scenario.
TOOL_SIGNATURES = {
    "crm.get_customer": "phone?, zalo_id?, fb_id?",
    "catalog.search": "query?, category?(slug trong CATEGORIES), sku?, max_price_vnd?, min_room_area_m2?",
    "inventory.check": "sku",
    # Theo docstring BTC mock_tools: basket_skus là các SKU KHÁC trong cùng đơn (xét AIR-2ND-50).
    "pricing.get_quote": "sku, qty?, customer_phone?, address?, basket_skus?(các SKU khác trong cùng đơn, không gồm sku đang báo giá)",
    "pricing.quote_order": "lines([{sku, qty}]), customer_phone?, address?",
    "order.create": "customer_phone, sku?, qty?, price_vnd?, lines?([{sku, qty, price_vnd}]), basket_skus?, promo_code?, "
                    "payment(COD|bank|momo|zalopay), address?",
    "order.status": "order_id?, customer_phone?",
    "order.update": "order_id, action(exchange_size|exchange_product|return|update_address), new_variant_sku?, reason?",
    "schedule.callback": "customer_phone, callback_at(YYYY-MM-DDTHH:MM), note?",
    "handoff.transfer": "brief(HandoffBrief: customer_phone, customer_name, escalation_reason, conversation_summary, "
    "product_advised, price_quoted_vnd, open_questions[], next_action, generated_at)",
}

# Tool name -> what it is for and what it returns (from BTC eval/mock_tools.py), shown to the agent under its signature.
TOOL_DOCS = {
    "crm.get_customer": "Hồ sơ khách theo SĐT / Zalo / Facebook. Trả: found; ambiguous=true + candidates khi nhiều người "
                        "dùng chung số (phải hỏi lại là ai); name, honorific, orders (đơn cũ, trạng thái), sessions (lần gọi trước).",
    "catalog.search": "Tìm sản phẩm theo tên / loại / ngân sách / diện tích phòng. category là slug (khớp phần đầu), "
                      "một trong: " + ", ".join(CATEGORIES) + "; viết bằng chữ (\"quạt đứng\") thì không ra gì, "
                      "khi đó tìm bằng query. query khớp khi MỌI từ có trong tên / hãng / category / SKU (vd "
                      "\"HikePro\", \"AirPure\"); size, màu không nằm trong tên: tìm theo tên rồi chọn trong variants, "
                      "SKU đã tra ở phiên trước thì dùng lại. Trả items: sku, name, category, "
                      "list_price_vnd, attributes (thông số), variants (size, màu, price_delta_vnd). Dùng để chọn mẫu và "
                      "đọc thông số. list_price_vnd là giá niêm yết CHƯA tính khuyến mãi, không có tồn kho: muốn nói giá "
                      "một mẫu cho khách thì lấy final_price_vnd của pricing.get_quote mẫu đó. max_price_vnd lọc cứng: rỗng nghĩa "
                      "là không có mẫu nào trong tầm đó (không phải hết hàng); muốn biết mẫu gần nhất thì tìm lại cùng "
                      "category, bỏ max_price_vnd.",
    "inventory.check": "Tồn kho một SKU (biến thể size / màu nếu có) đúng ngày gọi. Trả in_stock, qty; hết hàng thì "
                       "restock_expected (ngày dự kiến có hàng, nếu có); ngừng bán thì discontinued + successor_sku (mẫu thay thế).",
    "pricing.get_quote": "Giá khách phải trả cho 1 đơn vị đúng ngày gọi. Trả list_price_vnd (niêm yết), final_price_vnd "
                         "(giá cuối sau khuyến mãi — số để báo khách và đưa vào order.create), applied_promos (khuyến mãi "
                         "đang áp, giảm bao nhiêu, quà tặng), expired_promos (đã hết hạn), ineligible_promos (chưa đủ điều "
                         "kiện + lý do: min_qty, region, requires_owned_sku…), freeship. Giá trong catalog hay ở cuộc trước "
                         "có thể khác giá hôm nay. Lỗi unknown_sku nghĩa là mã sai: tìm lại mã, không báo giá niêm yết thay.",
    "pricing.quote_order": "Báo giá TỪNG MÁY cho một đơn nhiều dòng (bổ sung 11/2026): AIR-2ND-50 chỉ một máy / đơn "
                           "(máy rẻ nhất), mỗi máy tối đa một khuyến mãi, TRADE-IN-AP tối đa một máy. Trả units (mỗi "
                           "máy: sku, final_price_vnd, applied_promos), lines (unit_prices_vnd, line_total_vnd), "
                           "total_vnd, freeship. Dùng khi khách lấy từ 2 món / 2 máy trong cùng đơn.",
    "order.create": "Tạo MỘT đơn. Đơn 1 sản phẩm: sku + qty + price_vnd. Đơn nhiều món: lines = [{sku, qty, "
                    "price_vnd}], price_vnd là giá MỘT máy lấy từ pricing.quote_order (máy cùng SKU khác giá thì mỗi "
                    "máy một dòng qty=1). basket_skus chỉ dùng khi tách đơn theo lựa chọn của khách. Tự kiểm tồn kho và "
                    "giá: price_vnd khác giá hôm nay thì lỗi price_mismatch; COD trên 10.000.000đ thì lỗi "
                    "cod_limit_exceeded; hết hàng thì out_of_stock. Thành công trả order_id, total_vnd, "
                    "estimated_delivery, needs_confirmation_call.",
    "order.status": "Các đơn của khách (theo order_id hoặc SĐT): sku, qty, price_vnd, status. Không phản ánh thay đổi "
                    "địa chỉ đã gửi qua order.update.",
    "order.update": "Đổi size / đổi sản phẩm / trả hàng / sửa địa chỉ một đơn đã có. Đổi hàng trả price_diff_vnd, "
                    "refund_vnd hoặc extra_payment_vnd, fee_vnd (lần đổi đầu miễn phí), status; địa chỉ mới ghi trong reason.",
    "schedule.callback": "Đặt lịch gọi lại. Trả callback_id, callback_at; moved_from khác null nghĩa là giờ khách chọn "
                         "rơi vào ngày nghỉ / ngoài giờ và đã bị dời (phải báo khách).",
    "handoff.transfer": "Chuyển cho nhân viên thật kèm brief đủ trường. Trả ticket_id; thiếu trường thì brief_invalid + missing.",
}


class AgentToolRunner:
    """Gọi BTC mock_tools với `on` = call_date của session; không bao giờ trả field nội bộ cho A."""

    def __init__(self, tools: ModuleType, call_date: str):
        self._tools = tools
        self._call_date = call_date

    @property
    def tools(self) -> ModuleType:
        """The mock tools module (BTC `eval/mock_tools.py`)."""
        return self._tools

    def call(self, name: str, args: object) -> ToolCall:
        clean_args = dict(args) if isinstance(args, dict) else {}
        func = self._tools.TOOLS.get(name)
        if func is None or name not in TOOL_SIGNATURES:
            return ToolCall(name=name, args=clean_args, result={"error": "unknown_tool"})

        params = inspect.signature(func).parameters
        call_args = {key: value for key, value in clean_args.items() if key in params and key != "on"}
        if "on" in params:
            call_args["on"] = self._call_date
        # A made-up SKU ("SKU-AF-XM45" for SKU-AF-XM) is mapped to the catalog SKU it clearly means, so the
        # transcript (and the labels built from it) carries a real SKU.
        for key in SKU_ARGS:
            if isinstance(call_args.get(key), str):
                call_args[key] = self.resolve_sku(call_args[key])

        if isinstance(call_args.get("lines"), list):
            call_args["lines"] = [{**line, "sku": self.resolve_sku(line["sku"])} if isinstance(line, dict)
                                  and isinstance(line.get("sku"), str) else line for line in call_args["lines"]]

        try:
            result = func(**call_args)  # exactly BTC's result: the transcript must replay (simulator/replay.py)
        except (TypeError, ValueError, KeyError) as exc:
            result = {"error": "bad_args", "detail": str(exc)}

        return ToolCall(name=name, args=call_args, result=_strip_internal(result))

    def resolve_sku(self, sku: str) -> str:
        """`sku` if the catalog has it, else the one catalog SKU close enough to it, else `sku` unchanged."""
        known = _catalog_skus(self._tools)
        text = sku.strip().upper()
        if text in known:
            return text
        close = difflib.get_close_matches(text, known, n=2, cutoff=SKU_MATCH_CUTOFF)
        if len(close) == 1 or (len(close) == 2 and difflib.SequenceMatcher(None, text, close[0]).ratio()
                                > difflib.SequenceMatcher(None, text, close[1]).ratio()):
            return close[0]
        return sku


SKU_ARGS = ("sku", "new_variant_sku")
SKU_MATCH_CUTOFF = 0.85  # "SKU-SN-RUN2PRO-43-DEN" → "SKU-SN-RUN2-43-DEN" (0.92); unrelated SKUs score far lower


def _catalog_skus(tools: ModuleType) -> list[str]:
    """Every product and variant SKU of the mock catalog."""
    return [p["sku"] for p in tools.PRODUCTS] + [v["variant_sku"] for p in tools.PRODUCTS for v in p["variants"]]


ARCHIVED = "archived:"


def reset_tool_state(tools: ModuleType) -> None:
    """Start a journey in a clean mock world: only `crm_seed` plus what this journey creates.

    Orders, callbacks and tickets made earlier in the process (other journeys, failed attempts of this one) stay in
    the lists, since mock_tools numbers IDs by their length, but their phone is archived so CRM lookups and
    order.status by phone no longer return them. Exchange tickets carry only `order_id` (order_update counts them
    to charge the second exchange), so their `order_id` is archived too.
    """
    tools._ONCE_USED.clear()
    for record in [*tools._ORDERS.values(), *tools._CALLBACKS, *tools._TICKETS]:
        phone = record.get("customer_phone")
        if phone and not str(phone).startswith(ARCHIVED):
            record["customer_phone"] = ARCHIVED + str(phone)
    for ticket in tools._TICKETS:
        order_id = ticket.get("order_id")
        if order_id and not str(order_id).startswith(ARCHIVED):
            ticket["order_id"] = ARCHIVED + str(order_id)


def _strip_internal(value: object) -> dict[str, object]:
    # pricing.get_quote trả _internal_price_floor_vnd (giá sàn nội bộ) — tuyệt đối không đưa vào prompt A.
    if not isinstance(value, dict):
        return {"result": value}
    return {key: item for key, item in value.items() if not str(key).startswith("_")}
