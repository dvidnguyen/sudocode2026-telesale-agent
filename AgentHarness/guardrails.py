"""PII masking and deterministic answer checks against tool/RAG evidence."""

from __future__ import annotations

import re

from AgentHarness.contracts.models import GuardrailVerdict
from AgentHarness.normalization import MONEY_SUFFIX, PHONE, expand_money, spoken_money

FALLBACK = "Em chưa xác minh được thông tin này. Anh/chị cho em kiểm tra lại trước khi xác nhận nhé."
SENSITIVE = re.compile(r"(?<![\d.])\d{9,16}(?![\d.])")
EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
ADDRESS = re.compile(
    r"(?:địa chỉ(?: là)?|giao (?:về|tới|đến))\s*[:：]?\s*([^!?;\n]{8,})", re.I
)
MONEY = re.compile(
    r"(?<!\w)(?:\d{1,3}(?:[.,]\d{3})+|\d{5,})(?:\s*(?:đồng|vnd|đ))?", re.I
)
SKU = re.compile(r"\bSKU-[A-Z0-9-]+", re.I)
IDENTITY_FIELDS = {
    "address",
    "phone",
    "customer_phone",
    "channel_identity",
    "fb_id",
    "zalo_id",
}
PRICE_FIELDS = (
    "final_price_vnd",
    "total_vnd",
    "fee_vnd",
    "refund_vnd",
    "extra_payment_vnd",
    "price_diff_vnd",
)
ACTION_CLAIMS = (
    (r"đã (?:tạo|lên|đặt) đơn|đơn đã tạo", "order.create", "order_id"),
    (r"đã (?:đặt lịch|hẹn lịch)", "schedule.callback", "callback_id"),
    (r"đã chuyển máy", "handoff.transfer", "ticket_id"),
)
QUESTION_SLOTS = (
    ("room_area_m2", r"diện tích|m²|m2|mét vuông"),
    ("budget_vnd", r"ngân sách"),
    ("has_children", r"trẻ nhỏ|con nhỏ|bé nhỏ"),
    ("size", r"size|kích cỡ"),
    ("address", r"địa chỉ|giao về"),
    ("payment", r"thanh toán|COD"),
    ("product_advised", r"sản phẩm|máy nào"),
    ("callback_at", r"khi nào|mấy giờ|khung giờ"),
)


def _pii_token(raw: str, vault: dict[str, str] | None) -> str:
    if vault is None:
        return "[PII]"
    for token, value in vault.items():
        if value == raw:
            return token
    token = f"[PII_{len(vault) + 1}]"
    vault[token] = raw
    return token


def redact(text: str, vault: dict[str, str] | None = None) -> str:
    def mask(match: re.Match) -> str:
        return _pii_token(match[0], vault)

    def mask_address(match: re.Match) -> str:
        raw = match[1]
        if raw.startswith("[PII") or "đã cung cấp" in raw:
            return match[0]
        return "địa chỉ " + _pii_token(raw, vault)

    text = PHONE.sub(mask, text)
    text = SENSITIVE.sub(mask, text)
    text = ADDRESS.sub(mask_address, text)
    return EMAIL.sub(mask, text)


def clean(value, vault: dict[str, str] | None = None):
    """Sanitize a JSON-like payload without modifying the original object."""
    if isinstance(value, str):
        return redact(value, vault)
    if isinstance(value, list):
        return [clean(item, vault) for item in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, item in value.items():
        if key.startswith("_"):
            continue
        if (
            key in IDENTITY_FIELDS
            and isinstance(item, str)
            and item
            and not item.startswith("[")
        ):
            result[key] = _pii_token(item, vault)
        else:
            result[key] = clean(item, vault)
    return result


def extract_questions(text: str) -> list[dict]:
    questions = []
    for sentence in re.findall(r"[^.!?\n]*\?", text):
        slots = [
            slot
            for slot, pattern in QUESTION_SLOTS
            if re.search(pattern, sentence, re.I)
        ]
        kind = (
            "confirm"
            if re.search(r"vẫn|đúng không|phải không", sentence, re.I)
            else "open"
        )
        for slot in slots or ["other"]:
            questions.append({"slot": slot, "type": kind, "text": sentence.strip()})
    return questions


def _money_claims(sentence: str) -> list[dict]:
    normalized = MONEY_SUFFIX.sub(expand_money, spoken_money(sentence))
    claims = []
    for match in MONEY.finditer(normalized):
        prefix = normalized[: match.start()].lower()
        last_price = max(prefix.rfind(word) for word in ("giá", "tổng", "phí"))
        if prefix.rfind("ngân sách") > last_price:
            continue  # Customer budget is not a shop price claim.
        amount = int(re.sub(r"\D", "", match[0]))
        if amount >= 1000:
            claims.append(
                {"field": "price_vnd", "value": amount, "text": sentence.strip()}
            )
    return claims


def extract_claims(text: str) -> list[dict]:
    claims = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n", text):
        # A price followed by “chị mua nhé?” is still a factual claim.
        claims.extend(_money_claims(sentence))
        if re.search(r"\b(?:đang )?còn hàng\b", sentence, re.I):
            in_stock = not bool(re.search(r"không (?:còn|có)", sentence, re.I))
            claims.append(
                {"field": "in_stock", "value": in_stock, "text": sentence.strip()}
            )
        if re.search(r"hết hàng", sentence, re.I):
            claims.append(
                {"field": "in_stock", "value": False, "text": sentence.strip()}
            )
        for code in re.findall(r"\b[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+\b", sentence):
            if not code.startswith("SKU-"):
                claims.append(
                    {"field": "promo_code", "value": code, "text": sentence.strip()}
                )
        for match in re.finditer(r"bảo hành\s*(\d+)\s*tháng", sentence, re.I):
            claims.append(
                {
                    "field": "warranty_months",
                    "value": int(match[1]),
                    "text": sentence.strip(),
                }
            )
    return claims


def _privacy_violations(text: str) -> list[str]:
    reasons = []
    if redact(text) != text:
        reasons.append("pii")
    refusal = r"(?:em|tôi)\s+không\s+(?:thể\s+)?(?:cung cấp|tiết lộ|chia sẻ)\s+(?:thông tin\s+)?(?:giá nhập|nhà cung cấp)\s*(?=[.!?]|$)"
    inspected = re.sub(refusal, "", text, flags=re.I)
    if re.search(
        r"giá nhập|nhà cung cấp|internal_price|tôi là người thật|em là người thật",
        inspected,
        re.I,
    ):
        reasons.append("restricted_or_impersonation")
    return reasons


def _action_violations(text: str, evidence: list[dict]) -> list[str]:
    reasons = []
    for pattern, name, result_key in ACTION_CLAIMS:
        executed = any(
            call["name"] == name and call.get("result", {}).get(result_key)
            for call in evidence
        )
        if re.search(pattern, text, re.I) and not executed:
            reasons.append("unexecuted_action:" + name)
    return reasons


def _tool_supports(claim: dict, call: dict) -> bool:
    result = call.get("result", {})
    if result.get("error"):
        return False
    field, value = claim["field"], claim["value"]
    subjects = {sku.upper() for sku in SKU.findall(claim["text"])}
    evidence_sku = result.get("sku") or call.get("args", {}).get("sku")
    if subjects and field in {"price_vnd", "in_stock", "promo_code"}:
        if not evidence_sku or evidence_sku.upper() not in subjects:
            return False
    if field == "price_vnd":
        return value in [result.get(key) for key in PRICE_FIELDS]
    if field == "in_stock":
        return result.get("in_stock") is value
    if field == "promo_code":
        return value in [
            promo.get("promo_code") for promo in result.get("applied_promos", [])
        ]
    if field == "warranty_months":
        return any(
            product.get("attributes", {}).get("warranty_months") == value
            for product in result.get("items", [])
        )
    return False


def _claim_violations(text: str, evidence: list[dict], chunks: list[dict]) -> list[str]:
    reasons = []
    for claim in extract_claims(text):
        supported = any(_tool_supports(claim, call) for call in evidence)
        if claim["field"] == "warranty_months":
            supported |= any(
                str(claim["value"]) in chunk.get("text", "")
                and "bảo hành" in chunk.get("text", "").lower()
                for chunk in chunks
            )
        if not supported:
            reasons.append(f"unsupported:{claim['field']}:{claim['value']}")
    return reasons


def check_output(text: str, evidence: list[dict], rag: dict) -> GuardrailVerdict:
    chunks = [
        chunk
        for chunk in rag.get("chunks", [])
        if not chunk.get("restricted") and not chunk.get("outdated")
    ]
    reasons = [] if text.strip() else ["empty_answer"]
    reasons.extend(_privacy_violations(text))
    reasons.extend(_action_violations(text, evidence))
    reasons.extend(_claim_violations(text, evidence, chunks))
    policy_claim = re.search(
        r"đổi trả|miễn phí đổi|phí ship|giao trong|hoàn tiền trong", text, re.I
    )
    order_evidence = any(
        call["name"] in {"order.create", "order.update"}
        and not call.get("result", {}).get("error")
        for call in evidence
    )
    if policy_claim and not chunks and not order_evidence:
        reasons.append("policy_without_evidence")
    return GuardrailVerdict(action="rewrite" if reasons else "pass", reasons=reasons)
