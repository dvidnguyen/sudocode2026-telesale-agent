"""PII vault: phone numbers and addresses become tokens; the real values live only in `CallState.pii`.

Text everywhere else (messages, checkpoint, prompt, long-term summary, trace) carries `[PHONE_n]` /
`[ADDRESS_n]`. The harness puts the real value back only where a tool needs it (`restore`) and where
the identify step needs the phones of a turn (`phones_in`). CCCD / bank numbers are not kept at all:
they are masked to their last 4 digits (`guard.LONG_NUMBER_RX`).
"""

from __future__ import annotations

import re

from core.identity.extract import PHONE_RX, TOKEN_RX, phones_in, tokens_in  # noqa: F401 (re-exported)
from core.agent import guard

Vault = dict[str, str]  # token → real value
NESTED = 3  # a stored address may itself hold a token ("48 [ADDRESS_1], Nha Trang")


def _phone(match: str) -> str:
    digits = re.sub(r"\D", "", match)
    return "0" + digits[2:] if digits.startswith("84") else digits


def _next_token(vault: Vault, kind: str) -> str:
    n = 1 + sum(1 for t in vault if t.startswith(f"[{kind}_"))
    return f"[{kind}_{n}]"


def add(vault: Vault | None, kind: str, value: str) -> tuple[Vault, str]:
    """Vault with `value` registered under `kind` (PHONE | ADDRESS); an existing value keeps its token."""
    vault = dict(vault or {})
    for token, known in vault.items():
        if known == value and token.startswith(f"[{kind}_"):
            return vault, token
    token = _next_token(vault, kind)
    vault[token] = value
    return vault, token


def redact(text: str, vault: Vault | None = None) -> tuple[str, Vault]:
    """Customer text with phones replaced by vault tokens and CCCD / bank numbers masked; the updated vault."""
    vault = dict(vault or {})

    def phone(m: re.Match) -> str:
        nonlocal vault
        vault, token = add(vault, "PHONE", _phone(m.group()))
        return token

    text = PHONE_RX.sub(phone, text)
    for token, value in vault.items():  # addresses (and phones written differently) already known
        if token.startswith("[ADDRESS_") and value in text:
            text = text.replace(value, token)
    return guard.LONG_NUMBER_RX.sub(lambda m: guard._hide(guard._digits(m.group())), text), vault


def hide(text: str, vault: Vault | None = None) -> str:
    """Text for the model (tool results, brief): known values → their tokens, other phones → [PHONE], long numbers masked."""
    for token, value in (vault or {}).items():
        text = text.replace(value, token)
    text = PHONE_RX.sub("[PHONE]", text)
    return guard.LONG_NUMBER_RX.sub(lambda m: guard._hide(guard._digits(m.group())), text)


def speak(text: str, vault: Vault | None) -> str:
    """Text for the customer: address tokens → the address (read back when closing an order); phone tokens stay."""
    if not text or not vault:
        return text
    for _ in range(NESTED):
        text = TOKEN_RX.sub(lambda m: vault.get(m.group(), m.group()) if m.group().startswith("[ADDRESS_") else m.group(), text)
    return text


def restore(text: str | None, vault: Vault | None) -> str | None:
    """Tokens → real values (tool arguments)."""
    if not text or not vault:
        return text
    for _ in range(NESTED):
        text = TOKEN_RX.sub(lambda m: vault.get(m.group(), m.group()), text)
    return text


# A pointer to an address known elsewhere ("địa chỉ cũ", "chỗ lúc nãy"), or a landmark with no number ("gần hồ Đống Đa").
POINTER_RX = re.compile(r"^(về |giao |tới |đến )*(địa chỉ|chỗ|nhà|nơi)?( giao| nhận)?( hàng)?\s*(cũ|trước|lần trước|hôm trước|lúc nãy|ban nãy|lúc đầu|"
                        r"như (cũ|trước|lần trước|hôm trước|lúc đầu)|đã lưu|trong hồ sơ|mọi khi|quen)\W*$", re.I)
LANDMARK_RX = re.compile(r"^(nhà\s+(\w+\s+)?|ở\s+)?(gần|đối diện|cạnh|bên cạnh|kế bên|sát)\s[^\d]*$", re.I)


def points_elsewhere(value: str | None) -> bool:
    return bool(POINTER_RX.match((value or "").strip()))


def not_an_address(value: str | None) -> bool:
    """A phone token, a phone number or a string with no letters given as an address (dev J018: "Anh ở [PHONE_1],
    em ghi giúp anh địa chỉ" → order and memory got the phone as the address); words that only point to an address."""
    text = (value or "").strip()
    if not text or text.startswith("[PHONE"):
        return True
    if points_elsewhere(text) or LANDMARK_RX.match(text):
        return True
    if "[" not in text and len(text.split()) <= 2 and not any(c.isdigit() for c in text):
        return True  # a bare place ("Cần Thơ", "Hàm Nghi"): said to confirm, not an address
    bare = TOKEN_RX.sub("", text)
    return is_phone(text) or not any(c.isalpha() for c in bare) and not text.startswith("[ADDRESS_")


def is_phone(value: str | None) -> bool:
    return bool(value) and guard._is_phone(guard._digits(value))
