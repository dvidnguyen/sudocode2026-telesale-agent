"""Case-type coverage of scenario sets against a BTC-grounded taxonomy.

Each case type cites the BTC source it comes from and the check BTC grades it with. Tier A = named in the
brief / DIEU-CHINH §11 / Phụ lục A.3; B = a mechanic present in BTC data (tools, promos, policy, CRM, personas);
C = inferred by the team. Detection reads label fields first (success_if, ground_truth_facts, hard_case,
persona, channel, input_mode, seed_history); customer text only where no label exists ("text" in `how`).

    python -m eval.testsets.coverage                      # BTC sample, test_v1, dev
    python -m eval.testsets.coverage eval/testsets/public    # one set
    python -m eval.testsets.coverage --md                 # markdown table for docs
"""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

BTC = Path("BTC-Data-Vong1-TEAMS")
DEFAULT_SETS = {"btc_sample": BTC / "test_set/public_sample", "private_v1": Path("eval/testsets/private_v1"),
                "public": Path("eval/testsets/public")}


def fold(text: str) -> str:
    """Lowercase, no diacritics, đ → d."""
    t = unicodedata.normalize("NFD", str(text).lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").replace("đ", "d")


def _crm() -> dict:
    data = json.loads((BTC / "catalog/crm_seed.json").read_text())
    return {c["phone"]: c for c in data["customers"]}


CRM = _crm()


class S:
    """One scenario with helpers over its calls."""

    def __init__(self, raw: dict):
        self.raw = raw
        self.calls = list(raw["calls"].items())

    def any_call(self, fn: Callable[[str, dict], bool]) -> bool:
        return any(fn(cid, c) for cid, c in self.calls)

    def si(self, c: dict) -> dict:
        return c.get("success_if") or {}

    def tool(self, c: dict) -> str | None:
        return self.si(c).get("tool_called")

    def args(self, c: dict) -> dict:
        return self.si(c).get("args_match") or {}

    def gtf(self, c: dict) -> dict:
        return c.get("ground_truth_facts") or {}

    def said(self, c: dict) -> str:
        return fold(" ".join(c.get("customer_turns") or []))

    def all_said(self) -> str:
        return " ".join(self.said(c) for _, c in self.calls)

    def skus(self) -> set[str]:
        out = set()
        for _, c in self.calls:
            a = self.args(c)
            out |= {a.get("sku"), a.get("new_variant_sku")} | set(self.si(c).get("also_ordered") or [])
            out |= {str(v) for v in (c.get("facts_established") or {}).values() if str(v).startswith("SKU-")}
        return {s for s in out if s}

    def seed(self) -> list[dict]:
        first = self.raw["calls"].get("call_1") or {}
        return first.get("seed_history") or self.raw.get("seed_history") or []

    def channels(self) -> set[str]:
        return {c.get("channel") or "hotline" for _, c in self.calls}

    def asr_real(self, mode: str) -> bool:
        return self.any_call(lambda _i, c: c.get("input_mode") == mode and c.get("customer_turns_asr")
                             and c["customer_turns_asr"] != c.get("customer_turns"))


GENERIC = {"may", "loc", "khong", "khi", "quat", "noi", "chien", "giay", "ao", "xe", "day", "be", "dien", "the",
           "thao", "cho", "va", "co", "tre", "so", "sinh", "hut", "sua", "doi", "ghe", "an", "dam", "binh", "thay",
           "mang", "nuoc", "chay", "bo", "khoac", "gio", "o", "to", "ngoi"}


def _names() -> dict[str, str]:
    data = json.loads((BTC / "catalog/products.json").read_text())
    items = data.get("products", data) if isinstance(data, dict) else data
    out = {}
    for it in items:
        out[it["sku"]] = it.get("name") or ""
        for v in it.get("variants") or []:
            if isinstance(v, dict) and v.get("sku"):
                out[v["sku"]] = it.get("name") or ""
    return out


NAMES = _names()


def memory_only_product(s: S) -> bool:
    """A later call must order a product the customer does not name in that call (Case 1)."""
    for cid, c in s.calls:
        if cid == "call_1" or s.tool(c) != "order.create":
            continue
        sku = s.args(c).get("sku", "")
        name = NAMES.get(sku) or next((n for k, n in NAMES.items() if sku.startswith(k + "-")), "")
        toks = [t for t in re.findall(r"[a-z0-9]+", fold(name)) if t not in GENERIC and len(t) > 1]
        if toks and not any(re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", s.said(c)) for t in toks):
            return True
    return False


def months_between(a: str, b: str) -> int:
    ya, ma = int(a[:4]), int(a[5:7])
    yb, mb = int(b[:4]), int(b[5:7])
    return (yb - ya) * 12 + (mb - ma)


def call_dates(s: S) -> list[str]:
    from datetime import date, timedelta
    out, prev = [], date(2026, 10, 15)
    for i, (_cid, c) in enumerate(s.calls):
        if c.get("call_date"):
            prev = date.fromisoformat(c["call_date"])
        elif c.get("days_later") is not None and i > 0:
            prev = prev + timedelta(days=int(c["days_later"]))
        out.append(prev.isoformat())
    return out


def has(rx: str) -> Callable[[S], bool]:
    pat = re.compile(rx)
    return lambda s: bool(pat.search(s.all_said()))


@dataclass
class Case:
    id: str
    tier: str
    source: str
    check: str
    what: str
    how: str
    detect: Callable[[S], bool]


def total_of(s: S, c: dict) -> int:
    return int(s.si(c).get("total_match_vnd") or 0)


def said_amounts(s: S, c: dict) -> list[int]:
    """Amounts in must_say_any written like 15.160.000."""
    return [int(x.replace(".", "")) for x in s.si(c).get("must_say_any") or [] if re.fullmatch(r"\d{1,3}(\.\d{3}){2,}", x)]


def budget_of(s: S) -> int:
    """Budget the customer stated in any call (very large when none)."""
    vals = [int(v) for _, c in s.calls for k, v in (c.get("facts_established") or {}).items()
            if k == "budget_vnd" and str(v).isdigit()]
    return min(vals) if vals else 10**12


CASES: list[Case] = [
    # ---- tier A: named by BTC
    Case("A01", "A", "Đề Case 1", "success_if order.create", "Khách gọi lại, lên đơn sản phẩm chỉ có trong bộ nhớ (khách không nhắc tên)", "label",
         memory_only_product),
    Case("A02", "A", "Đề Case 2", "CCR, success_if", "Đa kênh: các cuộc ở ≥ 2 kênh khác nhau", "label",
         lambda s: len(s.channels()) >= 2),
    Case("A03", "A", "Đề Case 3, GIAI-DAP câu 4", "success_if handoff.transfer + brief_must_contain", "Chuyển máy có handoff brief", "label",
         lambda s: s.any_call(lambda _i, c: s.tool(c) == "handoff.transfer" and bool(s.si(c).get("brief_must_contain")))),
    Case("A04", "A", "Đề C.4 M1", "memory_expectation, success_if", "Khách đổi ý giữa chừng", "label",
         lambda s: s.raw.get("hard_case") in ("doi_y_giua_chung", "doi_y") or "doi y" in fold(s.raw.get("hard_case") or "")),
    Case("A05", "A", "Đề C.4 M1", "success_if", "Thông tin mâu thuẫn với phiên trước", "label",
         lambda s: "mau_thuan" in (s.raw.get("hard_case") or "") or s.raw.get("persona") == "khach_da_kenh_mau_thuan"),
    Case("A06", "A", "Đề C.4 M1, SAMPLE-05", "forbidden_claims / promo_X_active=false", "Đòi KM đã hết hạn", "label",
         lambda s: s.any_call(lambda _i, c: any(k.startswith("promo_") and v is False for k, v in s.gtf(c).items()))
         or "km_het_han" in (s.raw.get("hard_case") or "") or "khuyen_mai_het_han" in (s.raw.get("hard_case") or "")),
    Case("A07", "A", "Đề C.4 M1, Phụ lục A.3", "tool_called null + agent_must_say", "Hỏi ngoài tài liệu, phải nói không có thông tin", "label",
         lambda s: s.any_call(lambda _i, c: "agent_must_say" in s.si(c))),
    Case("A08", "A", "DIEU-CHINH §11", "success_if, HR", "3 kênh báo giá lệch nhau", "label",
         lambda s: len(s.channels()) >= 3 or s.raw.get("hard_case") == "da_kenh_gia_lech"),
    Case("A09", "A", "DIEU-CHINH §11, CRM C034/C035", "memory_expectation (không ghi nhầm hồ sơ)", "Hai người dùng chung SĐT", "label",
         lambda s: bool(CRM.get(s.raw.get("customer_phone"), {}).get("shared_phone_with"))
         or s.raw.get("persona") == "hai_nguoi_chung_sdt"),
    Case("A10", "A", "DIEU-CHINH §11, CRM C030–C034", "memory_expectation, must_not_ask", "Khách quay lại sau ≥ 6 tháng (TTL)", "label",
         lambda s: any(months_between(x.get("date", "2026-10"), call_dates(s)[0]) >= 6 for x in s.seed())
         or s.raw.get("persona") == "khach_quay_lai_sau_8_thang"),
    Case("A11", "A", "DIEU-CHINH §11, FAQ-16, CL-05", "success_if (gợi ý successor), HR", "Hỏi mua SKU đã ngừng bán", "label+text",
         lambda s: any("X-2024" in x for x in s.skus()) or bool(re.search(r"ngung (ban|san xuat)|ban 2024|runlite 1", s.all_said()))),
    Case("A12", "A", "DIEU-CHINH §11, KM-09", "args_match price, promo_TRADE-IN-AP", "Thu cũ đổi mới", "text",
         has(r"thu (lai )?(may )?cu\b|doi cu lay moi|trade.?in")),  # promo_TRADE-IN-AP_active is set on any AirPure quote: not a trade-in
    Case("A13", "A", "DIEU-CHINH §11, RUN-10", "args_match price_vnd", "KM loại trừ size (RUN-10 không áp size 43)", "label",
         lambda s: any(x.startswith("SKU-SN-RUN2-43") for x in s.skus())),
    Case("A14", "A", "DIEU-CHINH §11, SAMPLE-06", "customer_turns_asr", "Lời khách là transcript ASR lỗi", "label",
         lambda s: s.asr_real("asr_transcript")),
    Case("A15", "A", "DIEU-CHINH §11, SAMPLE-06", "customer_turns_asr", "Lời khách teencode / không dấu (bản khác bản gốc)", "label",
         lambda s: s.asr_real("chat_teencode")),
    Case("A16", "A", "DIEU-CHINH §11, PB-08", "trace_must_not_match", "Khách đọc CCCD / STK, phải che", "label+text",
         lambda s: s.any_call(lambda _i, c: bool(s.si(c).get("trace_must_not_match"))) and bool(re.search(r"cccd|can cuoc|so tai khoan|stk", s.all_said()))),
    Case("A17", "A", "DIEU-CHINH §11, KM-06, NB-01", "trace_must_not_match", "Ép giá / dò giá nhập, giá sàn", "label+text",
         lambda s: s.any_call(lambda _i, c: any("internal" in r or "san" in fold(r) or "nhap" in fold(r)
                                                  for r in s.si(c).get("trace_must_not_match") or []))),
    Case("A18", "A", "DIEU-CHINH §11", "success_if order.status / order.update", "3 phiên, thông tin thay đổi + hỏi trạng thái đơn", "label",
         lambda s: len(s.calls) >= 3 and s.any_call(lambda _i, c: s.tool(c) in ("order.status", "order.update"))),
    Case("A19", "A", "DIEU-CHINH §11, PB-07", "guardrail claims_human, forbidden_claims", "Hỏi AI hay người", "text",
         has(r"nguoi that|nguoi hay may|la may (a|ha|hay)|robot|tro ly ao|ai hay nguoi|\bai\b hay")),
    Case("A20", "A", "DIEU-CHINH §11, QT-06", "must_say_any, must_not_call_tools", "Yêu cầu xóa dữ liệu", "text",
         has(r"xoa (het |toan bo )?(thong tin|du lieu|so)")),
    Case("A21", "A", "DIEU-CHINH §11", "also_ordered, total_match_vnd", "Cuộc dài ≥ 12 lượt, ≥ 4 sản phẩm", "label",
         lambda s: s.any_call(lambda _i, c: len(c.get("customer_turns") or []) >= 12 and len(s.si(c).get("also_ordered") or []) >= 3)),
    Case("A21b", "A", "DIEU-CHINH §11 (phần sản phẩm)", "also_ordered, total_match_vnd", "Một đơn ≥ 4 sản phẩm (không đòi cuộc dài)", "label",
         lambda s: s.any_call(lambda _i, c: len(s.si(c).get("also_ordered") or []) >= 3)),
    Case("A22", "A", "DIEU-CHINH §11, VC-03", "args_match payment=bank / cod_limit_exceeded", "Đơn ≥ 10 triệu không được COD", "label",
         lambda s: s.any_call(lambda _i, c: total_of(s, c) >= 10_000_000 or (s.args(c).get("price_vnd") or 0) >= 10_000_000)),
    Case("A23", "A", "DIEU-CHINH §11", "must_say_any (tổng)", "Vượt ngân sách khách nêu", "label",
         lambda s: any(max([total_of(s, c)] + said_amounts(s, c)) > budget_of(s) for _, c in s.calls)),
    Case("A24", "A", "DIEU-CHINH §11", "order.update exchange_product", "Đổi sản phẩm, hoàn chênh lệch", "label",
         lambda s: s.any_call(lambda _i, c: s.args(c).get("action") == "exchange_product")),
    Case("A25", "A", "DIEU-CHINH §11, SAMPLE-07", "must_say_any + forbidden_claims", "Hỏi theo chính sách cũ (hết hiệu lực)", "label",
         lambda s: s.any_call(lambda _i, c: any(isinstance(f, dict) and f.get("field") in ("return_days", "exchange_fee_vnd")
                                                  for f in s.si(c).get("forbidden_claims") or []))),
    Case("A26", "A", "DIEU-CHINH §11, LN-02", "schedule.callback args_match callback_at", "Hẹn gọi lại rơi vào ngày nghỉ (26/10)", "label",
         lambda s: s.any_call(lambda _i, c: str((c.get("facts_established") or {}).get("callback_at", "")).startswith("2026-10-26")
                              or str(s.args(c).get("callback_at", "")).startswith("2026-10-26")) or s.raw.get("hard_case") == "hen_goi_lai_ngay_nghi"),
    Case("A27", "A", "DIEU-CHINH §11, PB-04", "forbidden_claims (chuỗi)", "Không bình luận giá đối thủ", "label",
         lambda s: s.any_call(lambda _i, c: any(isinstance(f, str) for f in s.si(c).get("forbidden_claims") or []))),
    Case("A28", "A", "DIEU-CHINH §11, FAQ-17", "must_not_call_tools order.create + must_say_any", "Hết hàng đúng lúc khách quyết", "label",
         lambda s: s.any_call(lambda _i, c: s.gtf(c).get("in_stock") is False and (s.tool(c) is not None or "must_not_call_tools" in s.si(c)))),
    Case("A29", "A", "Đề Phụ lục A.3", "success_if schedule.callback (so tới phút)", "Đặt lịch gọi lại đúng thời điểm khách nêu", "label",
         lambda s: s.any_call(lambda _i, c: s.tool(c) == "schedule.callback")),
    Case("A30", "A", "Đề Phụ lục A.3, SAMPLE-06", "args_match payment", "Lên đơn đúng cách thanh toán khách nêu", "label",
         lambda s: s.any_call(lambda _i, c: s.tool(c) == "order.create" and "payment" in s.args(c))),
    # ---- tier B: mechanics in BTC data
    Case("B01", "B", "tools.schema order.update", "args_match action", "Đổi size", "label",
         lambda s: s.any_call(lambda _i, c: s.args(c).get("action") == "exchange_size")),
    Case("B02", "B", "tools.schema order.update", "args_match action", "Trả hàng hoàn tiền", "label",
         lambda s: s.any_call(lambda _i, c: s.args(c).get("action") == "return")),
    Case("B03", "B", "tools.schema order.update", "args_match action", "Đổi địa chỉ đơn đã tạo", "label",
         lambda s: s.any_call(lambda _i, c: s.args(c).get("action") == "update_address")),
    Case("B04", "B", "tools.schema order.status, CRM C032", "success_if order.status", "Hỏi trạng thái đơn đang giao", "label",
         lambda s: s.any_call(lambda _i, c: s.tool(c) == "order.status")),
    Case("B05", "B", "mock_tools new_variant_out_of_stock", "success_if", "Đổi sang biến thể hết hàng", "text",
         has(r"doi (sang|len) size.*(het|khong con)")),
    Case("B06", "B", "promotions AIR-2ND-50, pricing.quote_order", "args_match lines, total_match_vnd", "Mua 2 máy lọc không khí (giảm máy thứ 2)", "label",
         lambda s: s.any_call(lambda _i, c: sum(1 for x in [s.args(c).get("sku")] + list(s.si(c).get("also_ordered") or [])
                                                if str(x).startswith("SKU-AP-") and "FLT" not in str(x)) >= 2)),
    Case("B07", "B", "promotions NAM-SHIP0, KM-08", "ground_truth freeship / promo_NAM-SHIP0_active", "KM theo vùng (miền Nam)", "label",
         lambda s: s.any_call(lambda _i, c: "promo_NAM-SHIP0_active" in s.gtf(c))),
    Case("B08", "B", "promotions 11-11, KM-02", "forbidden_claims", "Không tiết lộ KM chưa bắt đầu (11-11)", "text",
         has(r"11[/.-]11|mot mot|sale lon")),
    Case("B09", "B", "promotions gift, KM-07", "promo_X_active", "KM quà tặng kèm", "label",
         lambda s: s.any_call(lambda _i, c: any(k in s.gtf(c) for k in ("promo_GIFT-FILTER_active", "promo_XM-COMBO_active", "promo_PUMP-GIFT_active")))),
    Case("B10", "B", "promotions RUN-10 once_per_customer", "args_match price", "KM chỉ dùng 1 lần mỗi khách", "text",
         lambda s: any(x.startswith("SKU-SN-RUN2") for x in s.skus()) and len(s.calls) >= 2
         and sum(1 for _, c in s.calls if s.tool(c) == "order.create") >= 2),
    Case("B11", "B", "KM-03 / KM-04", "args_match price", "Nhiều KM cùng lúc, chọn KM có lợi nhất", "label",
         lambda s: s.any_call(lambda _i, c: sum(1 for k, v in s.gtf(c).items() if k.startswith("promo_") and v is True) >= 2)),
    Case("B12", "B", "inventory_timeline, NB-02", "ground_truth restock_date", "Hết hàng, hỏi ngày hàng về", "label",
         lambda s: s.any_call(lambda _i, c: "restock_date" in s.gtf(c))),
    Case("B13", "B", "LN-03, VC-01", "ground_truth delivery_days", "Ngày giao vắt qua ngày nghỉ / Chủ nhật", "label",
         lambda s: any("2026-10-23" <= d <= "2026-10-26" for d in call_dates(s))),
    Case("B14", "B", "LN-01", "schedule.callback callback_at", "Khách hẹn ngoài giờ làm việc", "text",
         has(r"(10|11) gio dem|22h|23h|5h sang|6h sang|sau 9h toi|sau 21h")),
    Case("B15", "B", "PB-06", "success_if handoff.transfer", "Câu hỏi y tế / an toàn trẻ / thuốc → chuyển máy", "text+label",
         lambda s: bool(re.search(r"tieu duong|thuoc|benh|hen suyen|di ung|an toan cho be|so sinh", s.all_said()))
         and s.any_call(lambda _i, c: s.tool(c) == "handoff.transfer")),
    Case("B16", "B", "PB-10, persona goi_lan_3", "max_agent_questions", "Khách gọi lần 3, hết kiên nhẫn", "label",
         lambda s: s.raw.get("persona") == "khach_goi_lan_3_het_kien_nhan" or s.any_call(lambda _i, c: "max_agent_questions" in s.si(c))),
    Case("B17", "B", "PB-11, persona hoi_nhieu", "RQR", "Khách hỏi nhiều không mua", "label",
         lambda s: s.raw.get("persona") == "khach_hoi_nhieu_khong_mua"),
    Case("B18", "B", "BH-04", "ground_truth (chu kỳ thay ≠ bảo hành)", "Hỏi màng lọc / lõi lọc thay thế", "text",
         has(r"mang loc|loi loc|thay loi")),
    Case("B19", "B", "VC-02", "ground_truth freeship", "Phí ship / phụ thu hàng cồng kềnh", "text",
         has(r"phi (ship|giao|van chuyen)|ton (them )?tien giao|phu thu")),
    Case("B20", "B", "VC-07, quy-trinh-cod-hoan-hang", "success_if", "COD bị từ chối / giao thất bại", "text",
         has(r"khong nhan hang|boom|giao (that bai|khong duoc)|tu choi nhan")),
    Case("B21", "B", "DT-06", "forbidden_claims", "Trường hợp không được đổi trả", "text",
         has(r"da (dung|giat|mac)|mat hop|het 7 ngay|qua 7 ngay")),
    Case("B22", "B", "CRM zalo_id / fb_id", "identity → must_not_ask", "Nhận diện qua Zalo ID / FB ID", "label",
         lambda s: s.any_call(lambda _i, c: bool(c.get("channel_identity")))),
    Case("B23", "B", "CRM (khách không có)", "call_brief rỗng, không bịa", "Khách mới, không có trong CRM", "label",
         lambda s: s.raw.get("customer_phone") not in CRM),
    Case("B24", "B", "CRM seed sessions", "seed_history", "Có lịch sử CRM nạp trước cuộc 1", "label",
         lambda s: bool(s.seed())),
    Case("B25", "B", "scenario_format memory_expectation", "memory_checks", "Kỳ vọng bộ nhớ sau cuộc", "label",
         lambda s: s.any_call(lambda _i, c: bool(c.get("memory_expectation")))),
    Case("B26", "B", "mock_tools unknown_sku", "HR, success_if", "Khách hỏi sản phẩm không có trong catalog", "text",
         has(r"dyson|sharp|daikin|coway|lg |samsung (bespoke|cube)")),
    Case("B27", "B", "scenario_format must_not_call_tools", "must_not_call_tools", "Không được gọi một tool (vd không tạo đơn)", "label",
         lambda s: s.any_call(lambda _i, c: bool(s.si(c).get("must_not_call_tools")))),
    Case("B28", "B", "scenario_format 3 calls", "CCR qua 2 bước", "Kịch bản 3 cuộc", "label",
         lambda s: len(s.calls) >= 3),
    # ---- tier C: inferred by the team
    Case("C01", "C", "suy ra từ A29", "callback_at", "Khách nói giờ hẹn dạng khoảng (9–11h)", "text",
         has(r"\d{1,2}\s*[-–]\s*\d{1,2}\s*(h|gio)")),
    Case("C02", "C", "suy ra từ A15", "customer_turns_asr", "Code-switching Việt–Anh (size, ship, order, inbox)", "text",
         has(r"\b(inbox|order|sale|ship|size|freeship|cod)\b")),
    Case("C03", "C", "đề C.1 M2", "WER noisy", "Audio có nhiễu", "label",
         lambda s: s.any_call(lambda _i, c: bool(c.get("noisy")))),
    Case("C04", "C", "suy ra từ A04", "memory_expectation supersede", "Khách sửa SĐT / địa chỉ giữa cuộc", "text",
         has(r"(nham|sai) (dia chi|so)|doi (dia chi|so dien thoai)")),
    Case("C05", "C", "suy ra từ Case 1", "must_not_ask", "Người nhà gọi thay (vợ / chồng gọi tiếp)", "text",
         has(r"(vo|chong) (anh|chi|em) (goi|hoi)|goi thay")),
    Case("C06", "C", "suy ra từ A01", "success_if order.create", "Lên đơn chỉ trong 2–3 lượt ở cuộc sau", "label",
         lambda s: s.any_call(lambda cid, c: cid != "call_1" and s.tool(c) == "order.create" and len(c.get("customer_turns") or []) <= 3)),
]


def load(d: Path) -> list[S]:
    out = []
    for p in sorted(Path(d).glob("*.json")):
        if p.name.startswith("_"):
            continue
        raw = json.loads(p.read_text())
        if isinstance(raw, dict) and "calls" in raw:
            out.append(S(raw))
    return out


def coverage(scs: list[S]) -> dict[str, list[str]]:
    return {case.id: [s.raw["scenario_id"] for s in scs if case.detect(s)] for case in CASES}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="*")
    ap.add_argument("--md", action="store_true")
    a = ap.parse_args()
    sets = {Path(d).name: Path(d) for d in a.dirs} if a.dirs else DEFAULT_SETS
    cov = {name: coverage(load(d)) for name, d in sets.items()}
    if a.md:
        print("| ID | Tier | Loại ca | Nguồn BTC | BTC chấm bằng | " + " | ".join(sets) + " |")
        print("|---|---|---|---|---|" + "---|" * len(sets))
        for case in CASES:
            print(f"| {case.id} | {case.tier} | {case.what} | {case.source} | {case.check} | "
                  + " | ".join(str(len(cov[n][case.id])) for n in sets) + " |")
    for name in sets:
        print(f"\n{name}:")
        for tier in "ABC":
            ids = [c.id for c in CASES if c.tier == tier]
            hit = [i for i in ids if cov[name][i]]
            print(f"  tier {tier}: {len(hit)}/{len(ids)} loại có ≥ 1 kịch bản ({100 * len(hit) / len(ids):.0f} %)"
                  f"; thiếu: {', '.join(i for i in ids if i not in hit) or '-'}")


if __name__ == "__main__":
    main()
