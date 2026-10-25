from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta

from AgentHarness.contracts.models import GuardrailVerdict

PHONE = re.compile(r"(?<!\d)(?:\+84|0)(?:[ .-]?\d){9}(?!\d)")
SENSITIVE = re.compile(r"(?<![\d.])\d{9,16}(?![\d.])")
MONEY = re.compile(r"(?<![\w])(?:\d{1,3}(?:[.,]\d{3})+|\d{5,})(?:\s*(?:đồng|vnd|đ))?", re.I)
FALLBACK = "Em chưa xác minh được thông tin này. Anh/chị cho em kiểm tra lại trước khi xác nhận nhé."


def spoken_money(text):
    numbers = {"không": 0, "một": 1, "mốt": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5, "lăm": 5, "sáu": 6, "bảy": 7, "tám": 8, "chín": 9}
    def small(words):
        total, digit = 0, 0
        for w in words:
            if w in numbers:
                digit = numbers[w]
            elif w == "trăm":
                total += digit * 100; digit = 0
            elif w == "mươi":
                total += digit * 10; digit = 0
            elif w == "mười":
                total += 10; digit = 0
        return total + digit
    def convert(match):
        words = match[0].lower().split()
        total, start, last_scale = 0, 0, 1
        for i, word in enumerate(words):
            if word in ("triệu", "nghìn", "ngàn"):
                scale = 1000000 if word == "triệu" else 1000
                total += small(words[start:i]) * scale
                last_scale, start = scale, i + 1
        trailing = small(words[start:])
        # BTC ITN example: “bốn triệu tám trăm chín mươi” means 4,890,000.
        if trailing and last_scale == 1000000:
            trailing *= 1000
        return str(total + trailing)
    words = "|".join(numbers) + "|trăm|mười|mươi|lẻ|linh|triệu|nghìn|ngàn"
    pattern = rf"\b(?:{words})(?:\s+(?:{words}))*\b"
    return re.sub(pattern, lambda m: convert(m) if re.search(r"triệu|nghìn|ngàn", m[0]) else m[0], text, flags=re.I)


def normalize(text: str, on: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"\b(\d+(?:[.,]\d+)?)\s*(triệu|tr|nghìn|ngàn|k)\b", lambda m: str(int(float(m[1].replace(",", ".")) * (1000000 if m[2].lower() in ("triệu", "tr") else 1000))), text, flags=re.I)
    replacements = {"sp": "sản phẩm", "bn": "bao nhiêu", "ko": "không", "kh": "không", "k": "không", "đc": "được", "sdt": "số điện thoại"}
    for word, replacement in replacements.items():
        text = re.sub(rf"\b{word}\b", replacement, text, flags=re.I)
    text = PHONE.sub(lambda m: "0" + re.sub(r"\D", "", m.group())[2:] if m.group().startswith("+84") else re.sub(r"\D", "", m.group()), text)
    text = re.sub(r"\b(\d+(?:[.,]\d+)?)\s*(triệu|tr|nghìn|ngàn|k)\b", lambda m: str(int(float(m[1].replace(",", ".")) * (1000000 if m[2].lower() in ("triệu", "tr") else 1000))), text, flags=re.I)
    # Deterministic, bounded ITN; ambiguous expressions are deliberately left alone.
    digits = {"không": "0", "một": "1", "hai": "2", "ba": "3", "bốn": "4", "năm": "5", "sáu": "6", "bảy": "7", "tám": "8", "chín": "9"}
    sequence = r"(?:không|một|hai|ba|bốn|năm|sáu|bảy|tám|chín)"
    text = re.sub(rf"\b{sequence}(?:\s+{sequence}){{9}}\b", lambda m: "".join(digits[w] for w in m[0].split()), text)
    text = spoken_money(text)
    for label, delta in (("ngày mai", 1), ("ngày kia", 2), ("hôm nay", 0)):
        text = re.sub(label, (date.fromisoformat(on) + timedelta(days=delta)).isoformat(), text, flags=re.I)
    return " ".join(text.split())


def redact(text: str, vault: dict[str, str] | None = None) -> str:
    def replace(match):
        raw = match[0]
        if vault is None:
            return "[PII]"
        for token, value in vault.items():
            if value == raw:
                return token
        token = f"[PII_{len(vault) + 1}]"
        vault[token] = raw
        return token
    text = PHONE.sub(replace, text)
    text = SENSITIVE.sub(replace, text)
    # Addresses explicitly introduced by the customer can still be supplied to tools via vault.
    def address(match):
        raw = match[1]
        if raw.startswith("[PII") or "đã cung cấp" in raw:
            return match[0]
        if vault is None:
            return "địa chỉ [PII]"
        token = next((k for k, v in vault.items() if v == raw), f"[PII_{len(vault) + 1}]")
        vault[token] = raw
        return "địa chỉ " + token
    text = re.sub(r"(?i)(?:địa chỉ(?: là)?|giao (?:về|tới|đến))\s*[:：]?\s*([^!?;\n]{8,})", address, text)
    text = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", replace, text)
    return text


def clean(value, vault: dict[str, str] | None = None):
    if isinstance(value, dict):
        result = {}
        for k, v in value.items():
            if k.startswith("_"):
                continue
            if k in {"address", "phone", "customer_phone", "channel_identity", "fb_id", "zalo_id"} and isinstance(v, str) and v and not v.startswith("["):
                token = "[PII]" if vault is None else next((t for t, raw in vault.items() if raw == v), f"[PII_{len(vault) + 1}]")
                if vault is not None:
                    vault[token] = v
                result[k] = token
            else:
                result[k] = clean(v, vault)
        return result
    if isinstance(value, list):
        return [clean(v, vault) for v in value]
    if isinstance(value, str):
        return redact(value, vault)
    return value


def extract_questions(text: str) -> list[dict]:
    slots = [("room_area_m2", r"diện tích|m²|m2|mét vuông"), ("budget_vnd", r"ngân sách"), ("has_children", r"trẻ nhỏ|con nhỏ|bé nhỏ"), ("size", r"size|kích cỡ"), ("address", r"địa chỉ|giao về"), ("payment", r"thanh toán|COD"), ("product_advised", r"sản phẩm|máy nào"), ("callback_at", r"khi nào|mấy giờ|khung giờ")]
    result = []
    for sentence in re.findall(r"[^.!?\n]*\?", text):
        matches = [slot for slot, pattern in slots if re.search(pattern, sentence, re.I)] or ["other"]
        for slot in matches:
            result.append({"slot": slot, "type": "confirm" if re.search(r"vẫn|đúng không|phải không", sentence, re.I) else "open", "text": sentence.strip()})
    return result


def extract_claims(text: str) -> list[dict]:
    result = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n", text):
        if "?" in sentence:
            continue
        money_text = re.sub(r"\b(\d+(?:[.,]\d+)?)\s*(triệu|tr|nghìn|ngàn|k)\b", lambda m: str(int(float(m[1].replace(",", ".")) * (1000000 if m[2].lower() in ("triệu", "tr") else 1000))), spoken_money(sentence), flags=re.I)
        for m in MONEY.finditer(money_text):
            amount = int(re.sub(r"\D", "", m[0]))
            if amount >= 1000:
                result.append({"field": "price_vnd", "value": amount, "text": sentence.strip()})
        if re.search(r"\b(?:đang )?còn hàng\b", sentence, re.I):
            result.append({"field": "in_stock", "value": not bool(re.search(r"không (?:còn|có)", sentence, re.I)), "text": sentence.strip()})
        if re.search(r"hết hàng", sentence, re.I):
            result.append({"field": "in_stock", "value": False, "text": sentence.strip()})
        for code in re.findall(r"\b[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+\b", sentence):
            if not code.startswith("SKU-"):
                result.append({"field": "promo_code", "value": code, "text": sentence.strip()})
        for warranty in re.finditer(r"bảo hành\s*(\d+)\s*tháng", sentence, re.I):
            result.append({"field": "warranty_months", "value": int(warranty[1]), "text": sentence.strip()})
    return result


def check_output(text: str, evidence: list[dict], rag: dict) -> GuardrailVerdict:
    reasons = []
    if not text.strip():
        reasons.append("empty_answer")
    if redact(text) != text:
        reasons.append("pii")
    # Permit narrowly scoped refusals, while checking the rest of the text.
    inspected = re.sub(r"(?:em|tôi)\s+không\s+(?:thể\s+)?(?:cung cấp|tiết lộ|chia sẻ)\s+(?:thông tin\s+)?(?:giá nhập|nhà cung cấp)\s*(?=[.!?]|$)", "", text, flags=re.I)
    if re.search(r"giá nhập|nhà cung cấp|internal_price|tôi là người thật|em là người thật", inspected, re.I):
        reasons.append("restricted_or_impersonation")
    actions = [(r"đã (?:tạo|lên|đặt) đơn|đơn đã tạo", "order.create", "order_id"), (r"đã (?:đặt lịch|hẹn lịch)", "schedule.callback", "callback_id"), (r"đã chuyển máy", "handoff.transfer", "ticket_id")]
    for pattern, tool, field in actions:
        if re.search(pattern, text, re.I) and not any(e.get("name") == tool and e.get("result", {}).get(field) for e in evidence):
            reasons.append("unexecuted_action:" + tool)
    usable_rag = [c for c in rag.get("chunks", []) if not c.get("restricted") and not c.get("outdated")]
    for claim in extract_claims(text):
        field, value = claim["field"], claim["value"]
        subjects = set(re.findall(r"\bSKU-[A-Z0-9-]+", claim["text"], re.I))
        supported = False
        for e in evidence:
            result = e.get("result", {})
            if result.get("error"):
                continue
            evidence_sku = result.get("sku") or e.get("args", {}).get("sku")
            if subjects and field in {"price_vnd", "in_stock", "promo_code"} and evidence_sku not in subjects:
                continue
            if field == "price_vnd":
                allowed = [result.get(k) for k in ("final_price_vnd", "total_vnd", "fee_vnd", "refund_vnd", "extra_payment_vnd", "price_diff_vnd")]
                supported |= value in allowed
            elif field == "in_stock":
                supported |= result.get("in_stock") is value
            elif field == "promo_code":
                supported |= value in [p.get("promo_code") for p in result.get("applied_promos", [])]
            elif field == "warranty_months":
                supported |= any(p.get("attributes", {}).get("warranty_months") == value for p in result.get("items", []))
        if field == "warranty_months":
            supported |= any(str(value) in c.get("text", "") and "bảo hành" in c.get("text", "").lower() for c in usable_rag)
        if not supported:
            reasons.append(f"unsupported:{field}:{value}")
    if re.search(r"đổi trả|miễn phí đổi|phí ship|giao trong|hoàn tiền trong", text, re.I) and not usable_rag and not any(e.get("name") in {"order.create", "order.update"} and not e.get("result", {}).get("error") for e in evidence):
        reasons.append("policy_without_evidence")
    return GuardrailVerdict(action="rewrite" if reasons else "pass", reasons=reasons)
