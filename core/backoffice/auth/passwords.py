"""Password hashing with scrypt from the standard library (no extra dependency)."""

from __future__ import annotations

import hashlib
import hmac
import secrets

# Parameters per OWASP guidance (N=2^14, r=8, p=1): ~50 ms per hash on a laptop.
_N, _R, _P, _DKLEN = 2**14, 8, 1, 32


def new_salt() -> str:
    return secrets.token_hex(16)


def hash_password(password: str, salt: str) -> str:
    """Hex digest; `salt` is the hex string stored next to it."""
    return hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt), n=_N, r=_R, p=_P, dklen=_DKLEN).hex()


def verify_password(password: str, salt: str, password_hash: str) -> bool:
    return hmac.compare_digest(hash_password(password, salt), password_hash)
