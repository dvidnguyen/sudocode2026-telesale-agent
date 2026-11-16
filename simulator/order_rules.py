"""Rules the reference agent must follow, checked in code (HD-01, HD-02).

Used twice: by the conversation loop to block a bad call before it reaches the transcript, and by
`quality_report` as a gate on sessions already written.
"""

from __future__ import annotations

import itertools
import re
import unicodedata

# Amounts: 4.890.000 / 4,890,000 / 4890000 (not 0-leading phones / CCCD, not ids such as OD600007).
PRICE_RX = re.compile(r"(?<![\w.,])(?:[1-9]\d{0,2}(?:[.,]\d{3})+|[1-9]\d{5,})(?![\d.,]\d)")
# The agent confirming an address it already holds instead of reading it out (HD-02 allows "vẫn giao về … ").
KNOWN_ADDRESS_RX = re.compile(r"địa chỉ (cũ|trên|này|đó|như (lần|hôm) trước|lần trước|hôm trước|đã lưu|quen)", re.I)


def amounts(text: str) -> set[int]:
    """Money amounts written in `text`."""
    return {int(re.sub(r"[.,]", "", m)) for m in PRICE_RX.findall(text or "")}


# An internal SKU code; the agent never reads it to the customer.
SKU_RX = re.compile(r"\bSKU-[A-Z0-9-]+")


# An amount with its smaller part in words or shorthand ("4 triệu 290 nghìn", "4tr290", "290 nghìn", "500k").
# Transcripts write amounts as digits (4.290.000đ); words are made later for audio (simulator.audio.spoken).
# Round thresholds ("đơn trên 2 triệu") do not match.
SPOKEN_AMOUNT_RX = re.compile(r"\d\s*triệu\s*(?:\d+|rưỡi)|\d\s*tr\s*\d+|\d{1,3}\s*(?:nghìn|ngàn)\b|\d+\s*k\b", re.I)


def spoken_amounts(text: str, customer_said: str = "") -> list[str]:
    """Amounts in `text` not written as digits, except the ones the customer said that way (an echo is fine)."""
    said = re.sub(r"\s+", "", (customer_said or "").lower())
    return [m.group() for m in SPOKEN_AMOUNT_RX.finditer(text or "") if re.sub(r"\s+", "", m.group().lower()) not in said]


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFC", (text or "").lower())
    return re.sub(r"\s+", " ", text)


# Words around a house number / street that people add or drop ("số nhà 12, đường X" = "12 X").
ADDRESS_FILLERS = frozenset({"so", "nha", "duong", "sn", "d"})


def _address_words(text: str) -> list[str]:
    """Lower-case words of `text` without diacritics and address fillers (also matches no-diacritics chat)."""
    text = unicodedata.normalize("NFD", (text or "").lower().replace("đ", "d"))
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return [w for w in re.findall(r"[a-z0-9/]+", text) if w not in ADDRESS_FILLERS]


def _address_head(address: str) -> list[str]:
    """House number + street of `address`: its comma parts up to the first one with a name in it."""
    head: list[str] = []
    for part in address.split(","):
        head += _address_words(part)
        if any(not w.isdigit() for w in head):
            break
    return head


def mentions_address(text: str, address: str) -> bool:
    """`text` contains the house number + street of `address`, however it is written."""
    head, words = _address_head(address), _address_words(text)
    return bool(head) and any(words[i:i + len(head)] == head for i in range(len(words) - len(head) + 1))


def address_read_back(text: str, address: str) -> bool:
    """`text` reads out `address` (house number + street) or points at a known address."""
    return bool(KNOWN_ADDRESS_RX.search(text or "")) or mentions_address(text, address)


def customer_text(turns) -> str:
    """All customer turns joined (`turns` are ConversationTurn objects or dicts)."""
    return "\n".join((t["text"] if isinstance(t, dict) else t.text) or "" for t in turns
                     if (t["speaker"] if isinstance(t, dict) else t.speaker) == "C")


def last_agent_text(turns) -> str:
    """Text of the agent's latest spoken turn (`turns` are ConversationTurn objects or dicts)."""
    for turn in reversed(list(turns)):
        speaker = turn["speaker"] if isinstance(turn, dict) else turn.speaker
        text = turn["text"] if isinstance(turn, dict) else turn.text
        if speaker == "A" and text:
            return text
    return ""


def order_not_ready(args: dict, read_back: str, known: str | None = None, checked: set[str] | None = None) -> list[str]:
    """What is missing before `order.create(args)` may run, given the agent's last spoken turn (HD-02).

    `known`: text the address may come from (customer turns, earlier sessions, CRM); None skips that check.
    `checked`: SKUs with a successful `inventory.check` this session before this call; None skips that check.
    """
    missing = []
    lines = order_lines(args)
    if checked is not None and any(line.get("sku") not in checked for line in lines):
        missing.append("stock_unchecked")
    if not str(args.get("address") or "").strip():
        missing.append("address")
    elif known is not None and not mentions_address(known, str(args["address"])):
        missing.append("address_unknown")  # not said by the customer nor on file
    if not str(args.get("payment") or "").strip():
        missing.append("payment")
    said = amounts(read_back)
    # A basket read-back may give only the total, which is larger than any one item's price.
    if not said or any(isinstance(line.get("price_vnd"), int)
                       and not {line["price_vnd"], line["price_vnd"] * int(line.get("qty") or 1)} & said
                       and max(said) <= line["price_vnd"] * int(line.get("qty") or 1) for line in lines):
        missing.append("read_back_price")
    if not {"address", "address_unknown"} & set(missing) and not address_read_back(read_back, str(args["address"])):
        missing.append("read_back_address")
    return missing


# VC-02: 25.000đ inner city, 35.000đ between provinces, +30.000đ for bulky goods outside the city.
SHIPPING_FEES_VND = {25_000, 35_000, 30_000, 55_000, 65_000}
# Customer cues that justify handoff.transfer (HD-04): medical / child safety questions, or asking for a person.
HANDOFF_CUES = re.compile(r"gặp (người|nhân viên)|người thật|người (có trách nhiệm|phụ trách)|quản lý|cấp trên|bác sĩ|"
                          r"thuốc|bệnh|mang thai|có bầu|cho con bú|dị ứng|an toàn cho|trẻ nhỏ|con nhỏ|người già|"
                          r"lớn tuổi|khiếu nại|tiểu đường|huyết áp", re.I)


def basket_matches(said: int, orders_total: int) -> bool:
    """The total read back equals the orders' total, or the orders' total plus a shipping fee (HD-06, VC-02)."""
    return said == orders_total or said - orders_total in SHIPPING_FEES_VND


# "tổng …" up to the end of the sentence: "tổng 11.860.000đ", "tổng cả 2 đơn vẫn 11.860.000đ".
TOTAL_RX = re.compile(r"tổng([^.?!]|[.,](?=\d))*", re.I)


def read_back_total(read_back: str) -> int | None:
    """The total said in the read-back: the largest amount after "tổng" in the same sentence, if any."""
    found = [max(said) for m in TOTAL_RX.finditer(read_back or "") if (said := amounts(m.group()))]
    return max(found) if found else None


# The agent saying a change is done (HD-02 step 5): tool name -> claim. order.update needs an existing order in the
# same sentence (an order id, "địa chỉ giao", "đơn đã đặt"...) so editing a basket before any order is not counted.
DONE_CLAIM_RX = {
    "order.create": re.compile(r"\b(đã|vừa)\s+(lên|tạo|chốt)\s+đơn\b|\blên đơn\s+(rồi|xong)\b", re.I),
    "order.update": re.compile(r"\b(đã|vừa)\s+(ghi nhận\s+)?(cập nhật|đổi|sửa)\b"
                               r"(?=[^.?!]*(OD\d|địa chỉ giao|\bđơn\s+(hàng\s+)?(của|cũ|đã)))", re.I),
    "schedule.callback": re.compile(r"\b(đã|vừa)\s+(ghi|đặt|lên)\s+lịch\b|\bghi lịch\s+rồi\b", re.I),
}


def unbacked_claims(text: str, done: set[str]) -> list[str]:
    """Tools whose result `text` announces although none of them has succeeded yet (`done`: tools that have)."""
    return [tool for tool, rx in DONE_CLAIM_RX.items() if tool not in done and rx.search(text or "")]


def checked_skus(turns) -> set[str]:
    """SKUs with a successful `inventory.check` in `turns` (ConversationTurn objects or dicts)."""
    return stock_checked([c for t in turns for c in (t.get("tool_calls") if isinstance(t, dict) else t.tool_calls) or []])


def stock_checked(calls) -> set[str]:
    """SKUs with a successful `inventory.check` among `calls` (ToolCall objects or dicts)."""
    out = set()
    for call in calls:
        name, args, result = (call["name"], call.get("args") or {}, call.get("result") or {}) if isinstance(call, dict) \
            else (call.name, call.args, call.result)
        if name == "inventory.check" and "error" not in result:
            out.add(args.get("sku"))
    return out


def update_key(args: dict) -> tuple:
    """What an `order.update` changes. The new address only travels in `reason`, so two address updates of one order
    count as the same change (no journey changes an address twice)."""
    return args.get("order_id"), args.get("action"), args.get("new_variant_sku")


def stale_amounts(text: str, stale_pool: set[int], quoted_this_session: bool,
                  stale_skus: dict[int, set[str]] | None = None, quoted_skus: set[str] = frozenset()) -> list[int]:
    """Amounts in `text` that only come from an earlier session and were not quoted again in this one (HD-01).

    `stale_skus`: amount -> products it was quoted / ordered for in earlier sessions. Such an amount stays stale until
    one of those products is quoted again in this session; an amount tied to no product stays stale until any quote.
    """
    out = []
    for value in sorted(amounts(text) & stale_pool):
        products = (stale_skus or {}).get(value)
        if products and not products & set(quoted_skus) or not products and not quoted_this_session:
            out.append(value)
    return out


MAX_QTY = 10


def is_grounded(amount: int, base: set[int]) -> bool:
    """`amount` is a tool / fact number, a qty multiple, a sum or difference of two, or a three-item basket total.

    Checked per amount instead of expanding every combination (policy docs alone hold hundreds of numbers).
    """
    singles = {n for n in base if n >= 1000}
    multiples = {n * k for n in singles for k in range(1, MAX_QTY + 1)}
    if amount in multiples:
        return True
    for a in multiples:  # pair: a + b = amount or |a - b| = amount
        if (amount - a) in multiples or (amount + a) in multiples:
            return True
    for a in multiples:  # three items: amount - a is itself a pair sum
        rest = amount - a
        if rest > 0 and any((rest - b) in multiples for b in multiples):
            return True
    return False


# ------------------------------------------------------------------ price said for the wrong product (HD-01)

def _call_parts(call) -> tuple[str, dict, dict]:
    if isinstance(call, dict):
        return call["name"], call.get("args") or {}, call.get("result") or {}
    return call.name, call.args, call.result


def order_lines(args: dict) -> list[dict]:
    """Lines of an `order.create`: `lines` (one order, several lines; BTC 11/2026) or its single sku / qty / price_vnd."""
    lines = args.get("lines")
    if isinstance(lines, list) and lines:
        return [line for line in lines if isinstance(line, dict)]
    return [{"sku": args.get("sku"), "qty": args.get("qty") or 1, "price_vnd": args.get("price_vnd")}]


def per_product(calls):
    """(name, args, result) per product: a multi-line `order.create` gives one entry per line, a `pricing.quote_order`
    one `pricing.get_quote`-like entry per unit; other calls pass unchanged. `calls`: ToolCall objects or dicts."""
    for call in calls:
        name, args, result = _call_parts(call)
        if name == "order.create" and args.get("lines"):
            rest = {k: v for k, v in args.items() if k != "lines"}
            for line in order_lines(args):
                yield name, {**rest, **line}, result
        elif name == "pricing.quote_order" and isinstance(result.get("units"), list):
            for unit in result["units"]:
                yield "pricing.get_quote", {"sku": unit.get("sku"), "qty": 1}, unit
        else:
            yield name, args, result


def _int_values(value) -> set[int]:
    if isinstance(value, bool):
        return set()
    if isinstance(value, int):
        return {value}
    if isinstance(value, dict):
        return set().union(*(_int_values(v) for v in value.values())) if value else set()
    if isinstance(value, (list, tuple)):
        return set().union(*(_int_values(v) for v in value)) if value else set()
    return set()


_GENERIC = {"lite", "mini", "maxi", "smart", "swing", "classic", "tower", "bebe", "ppsu"}  # model words, not names


class Catalog:
    """Product names and prices from `catalog/products.json`, keyed by parent SKU."""

    def __init__(self, products: list[dict]):
        self.parent: dict[str, str] = {}  # SKU or variant SKU -> parent SKU
        self.prices: dict[str, set[int]] = {}  # parent SKU -> list prices (variants included)
        names: dict[str, set[str]] = {}  # alias -> parent SKUs
        self.heads: dict[str, set[str]] = {}  # first two words of the name ("máy lọc", "màng lọc") -> parent SKUs
        exact: dict[str, str] = {}
        for p in products:
            sku = p["sku"]
            self.parent[sku] = sku
            self.prices[sku] = {p["list_price_vnd"]}
            for v in p.get("variants") or []:
                self.parent[v["variant_sku"]] = sku
                self.prices[sku].add(p["list_price_vnd"] + (v.get("price_delta_vnd") or 0))
            name = re.sub(r"[()]", "", re.sub(r"\s*—.*$", "", p["name"]))
            words = name.split()
            self.heads.setdefault(_fold(" ".join(words[:2])), set()).add(sku)
            start = next((i for i, w in enumerate(words) if i and re.match(r"[A-Z]", w)), len(words))
            tail = words[start:]
            if not tail:
                continue
            exact.setdefault(_fold(" ".join(tail)), sku)  # catalog lists main products before accessories
            if words[0].lower() == "combo":  # its name holds other products' names: only "combo <first product>"
                exact[_fold("combo " + " ".join(tail[:2]))] = sku
                continue
            brands = {w for w in tail if len(w) >= 4 and re.match(r"[A-Z]", w) and w.lower() not in _GENERIC}
            for alias in {" ".join(tail[:2]), *brands}:
                names.setdefault(_fold(alias), set()).add(sku)
        # An alias shared by several products binds to none, unless it is one product's whole model name.
        self.aliases = {a: next(iter(s)) for a, s in names.items() if len(s) == 1}
        self.aliases.update(exact)
        self._rx = re.compile(r"(?<!\w)(" + "|".join(re.escape(a) for a in sorted(self.aliases, key=len, reverse=True))
                              + r")(?!\w)") if self.aliases else None

    def other_type_named(self, text: str, sku: str) -> bool:
        """`text` names a product type that `sku` is not ("màng lọc" next to a purifier)."""
        return any(re.search(rf"(?<!\w){re.escape(head)}(?!\w)", text) and sku not in owners
                   for head, owners in self.heads.items())

    def mentions(self, text: str) -> list[tuple[int, int, str | None]]:
        """(start, end, parent SKU) of each product named in `text` (already folded), longest name first.

        SKU is None when a product type named just before belongs to another product ("màng lọc thay thế cho
        AirPure Pro" is the filter, not the purifier).
        """
        out = []
        for m in self._rx.finditer(text) if self._rx else ():
            sku = self.aliases[m.group(1)]
            before = _BREAK_RX.split(text[max(0, m.start() - 40):m.start()])[-1]
            if self.other_type_named(before, sku):
                sku = None
            out.append((m.start(), m.end(), sku))
        return out


# Between a product name and an amount: these end the part of the sentence that talks about that product.
_BREAK_RX = re.compile(r"[,;\n(+]|\b(và|hoặc|hay|so với|tổng|cộng|còn bên|thay cho|thay vì)\b", re.I)
_MAX_GAP = 60


def misattributed_prices(text: str, catalog: Catalog, calls) -> list[tuple[str, int]]:
    """(product, amount) pairs where the agent says another product's price right after naming a product.

    An amount is bound to the closest product named before it in the same clause. It is flagged only when it is the
    list / quoted price of a different product and no valid number for the named one (its list prices, quotes,
    orders, qty multiples). `calls`: tool calls of the journey so far (ToolCall objects or dicts).
    """
    own: dict[str, set[int]] = {sku: set(prices) for sku, prices in catalog.prices.items()}
    other_final: dict[str, set[int]] = {sku: set(prices) for sku, prices in catalog.prices.items()}
    for name, args, result in per_product(calls):
        sku = catalog.parent.get(result.get("sku") or args.get("sku") or args.get("new_variant_sku"))
        if sku and name in ("pricing.get_quote", "order.create", "inventory.check", "order.update") and "error" not in result:
            own[sku] |= _int_values({k: v for k, v in result.items() if not k.startswith("_")}) | _int_values(args)
            if "final_price_vnd" in result:
                other_final[sku].add(result["final_price_vnd"])
    folded = _fold(text)
    found = catalog.mentions(folded)
    out = []
    for m in PRICE_RX.finditer(folded):
        before = [x for x in found if x[1] <= m.start()]
        if not before:
            continue
        start, end, sku = before[-1]
        gap = folded[end:m.start()]
        if sku is None or len(gap) > _MAX_GAP or _BREAK_RX.search(gap) or catalog.other_type_named(gap, sku):
            continue
        value = int(re.sub(r"[.,]", "", m.group()))
        valid = {p * k for p in own[sku] for k in range(1, MAX_QTY + 1)}
        if value in valid:
            continue
        if any(value in prices for other, prices in other_final.items() if other != sku):
            out.append((folded[start:end], value))
    return out


def amounts_by_product(calls, catalog: Catalog) -> dict[int, set[str]]:
    """Amount -> products (parent SKU) it was quoted or ordered for (pricing.get_quote / quote_order, order.create)."""
    out: dict[int, set[str]] = {}
    for name, args, result in per_product(calls):
        sku = catalog.parent.get(args.get("sku"))
        if sku and name in ("pricing.get_quote", "order.create") and "error" not in result:
            for value in _int_values({k: v for k, v in result.items() if not k.startswith("_")}) | _int_values(args):
                if value >= 1000:
                    out.setdefault(value, set()).add(sku)
    return out


def quoted_products(calls, catalog: Catalog) -> set[str]:
    """Products (parent SKU) with a successful pricing.get_quote, or a unit of a pricing.quote_order, among `calls`."""
    return {catalog.parent.get(args.get("sku")) for name, args, result in per_product(calls)
            if name == "pricing.get_quote" and "error" not in result} - {None}


MAX_BASKET_QTY = 3


def basket_totals(calls) -> set[int]:
    """Totals the agent may read back this session (HD-06): the latest quote of each product times 0..MAX_BASKET_QTY
    or the quantity quoted, summed, or a sum of created orders / quoted baskets; either plus a shipping fee (VC-02).
    `calls`: this session's tool calls."""
    price: dict[str, tuple[int, int]] = {}  # sku -> (final price, quoted qty)
    orders: list[int] = []  # created order totals and quoted basket totals (pricing.quote_order)
    for call in calls:
        name, args, result = _call_parts(call)
        if "error" not in result and name in ("order.create", "pricing.quote_order") and "total_vnd" in result:
            orders.append(result["total_vnd"])
    for name, args, result in per_product(calls):
        if "error" not in result and name == "pricing.get_quote" and "final_price_vnd" in result:
            price[args.get("sku")] = (result["final_price_vnd"], int(args.get("qty") or 1))
    units = list(price.values())[-6:]
    counts = [sorted(set(range(MAX_BASKET_QTY + 1)) | {qty}) for _, qty in units]
    out = {sum(k * p for k, (p, _) in zip(qty, units)) for qty in itertools.product(*counts)}
    out |= {sum(c) for n in range(1, min(len(orders), 6) + 1) for c in itertools.combinations(orders[-6:], n)}
    return out | {v + fee for v in out for fee in SHIPPING_FEES_VND}


def wrong_total(text: str, calls) -> int | None:
    """The total said in `text` when it is no sum of this session's quotes / orders (plus shipping), else None."""
    said = read_back_total(text)
    return said if said is not None and said not in basket_totals(calls) else None
