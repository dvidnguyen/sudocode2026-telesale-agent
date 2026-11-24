"""The shop price list on Google Sheets: seeded from BTC `catalog/products.json`, then checked against it.

The agent never quotes from the sheet: prices said to a customer come from `pricing__get_quote` (mcp-catalog), which
applies BTC's promotions. The sheet stands for the price list a real shop keeps; when someone edits it, the check
reports the difference (Dashboard), so the catalog behind the agent can be corrected.

One row per sellable SKU: each variant (list price = product `list_price_vnd` + variant `price_delta_vnd`), or the
product itself when it has no variants. Tab `TAB`; other tabs of the file are never touched.

    python -m core.integrations.price_sheet --check     # read-only: sheet vs catalog
    python -m core.integrations.price_sheet --seed      # writes tab `bang_gia` (asks before writing)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
from datetime import datetime

from core.btc.mock_tools import btc_dir

TAB = "bang_gia"
HEADER = ["sku", "ten_san_pham", "size", "mau", "gia_niem_yet_vnd"]


def catalog_prices() -> dict[str, dict]:
    """sku → {name, size, color, price} for every sellable SKU of the catalog."""
    products = json.loads((btc_dir() / "catalog" / "products.json").read_text(encoding="utf-8"))["products"]
    out: dict[str, dict] = {}
    for p in products:
        variants = p.get("variants") or []
        if not variants:
            out[p["sku"]] = {"name": p["name"], "size": "", "color": "", "price": int(p["list_price_vnd"])}
        for v in variants:
            out[v["variant_sku"]] = {"name": p["name"], "size": str(v.get("size") or ""), "color": str(v.get("color") or ""),
                                     "price": int(p["list_price_vnd"]) + int(v.get("price_delta_vnd") or 0)}
    return out


def seed_rows(prices: dict[str, dict] | None = None) -> list[list]:
    prices = prices or catalog_prices()
    return [HEADER] + [[sku, p["name"], p["size"], p["color"], p["price"]] for sku, p in sorted(prices.items())]


def _amount(value) -> int | None:
    digits = re.sub(r"[^\d]", "", str(value or ""))
    return int(digits) if digits else None


def compare(rows: list[list], prices: dict[str, dict] | None = None) -> dict:
    """Sheet rows (header first) vs the catalog: {"counts": {match, mismatch, missing, extra, unreadable}, "rows": [...]}.

    `mismatch`: same SKU, another price; `missing`: in the catalog, not on the sheet; `extra`: on the sheet only;
    `unreadable`: no price in the row. Columns are found by header name, so their order may change."""
    prices = prices or catalog_prices()
    header = [str(h).strip().lower() for h in (rows[0] if rows else [])]
    sku_col = next((i for i, h in enumerate(header) if h in ("sku", "ma", "mã")), 0)
    price_col = next((i for i, h in enumerate(header) if "gia" in h or "giá" in h or "price" in h), len(header) - 1)
    seen, out = set(), []
    counts = {"match": 0, "mismatch": 0, "missing": 0, "extra": 0, "unreadable": 0}
    for row in rows[1:]:
        if not row or not str(row[sku_col] if sku_col < len(row) else "").strip():
            continue
        sku = str(row[sku_col]).strip().upper()
        sheet = _amount(row[price_col]) if price_col < len(row) else None
        seen.add(sku)
        if sku not in prices:
            status = "extra"
        elif sheet is None:
            status = "unreadable"
        else:
            status = "match" if sheet == prices[sku]["price"] else "mismatch"
        counts[status] += 1
        if status != "match":
            out.append({"sku": sku, "sheet_vnd": sheet, "catalog_vnd": (prices.get(sku) or {}).get("price"), "status": status})
    for sku in sorted(set(prices) - seen):
        counts["missing"] += 1
        out.append({"sku": sku, "sheet_vnd": None, "catalog_vnd": prices[sku]["price"], "status": "missing"})
    return {"counts": counts, "rows": out, "checked_at": datetime.now().isoformat(timespec="seconds")}


async def check(sheet) -> dict:
    """Read tab `TAB` of the price sheet (`google.PriceSheet`) and compare it with the catalog."""
    if TAB not in await sheet.tabs():
        return {"error": "no_tab", "detail": f"Chưa có tab {TAB}: chạy --seed trước."}
    return compare(await sheet.read(TAB))


async def _main(args) -> int:
    from config.env import load_env_file
    from core.integrations.google import Google

    load_env_file()
    google = Google().start()
    await google.wait()
    try:
        if google.sheet is None:
            print("Google Sheets chưa sẵn sàng:", google.status)
            return 1
        if args.seed:
            rows = seed_rows()
            answer = input(f"Ghi {len(rows) - 1} dòng vào tab '{TAB}' của Google Sheet giá? [y/N] ").strip().lower()
            if answer != "y":
                print("Không ghi gì.")
                return 1
            print(json.dumps(await google.sheet.write(TAB, rows), ensure_ascii=False)[:300])
        report = await check(google.sheet)
        print(json.dumps({k: v for k, v in report.items() if k != "rows"}, ensure_ascii=False))
        for row in report.get("rows", [])[:20]:
            print(" ", row)
        return 0
    finally:
        google.close()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--seed", action="store_true", help=f"write the catalog into tab {TAB} (asks first)")
    ap.add_argument("--check", action="store_true", help="read-only comparison (default)")
    raise SystemExit(asyncio.run(_main(ap.parse_args())))


if __name__ == "__main__":
    main()
