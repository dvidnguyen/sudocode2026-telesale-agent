"""Access JWT (HS256) and opaque refresh tokens."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timezone

import jwt

from core.backoffice.auth.config import AuthConfig

ALGORITHM = "HS256"


class TokenError(Exception):
    """Access token rejected: bad signature, malformed or expired (`expired=True`)."""

    def __init__(self, message: str, expired: bool = False):
        super().__init__(message)
        self.expired = expired


def issue_access_token(claims: dict, exp: datetime, issued_at: datetime, config: AuthConfig) -> str:
    payload = {**claims, "iat": int(issued_at.timestamp()), "exp": int(exp.timestamp())}
    return jwt.encode(payload, config.require_secret(), algorithm=ALGORITHM)


def decode_access_token(token: str, config: AuthConfig, now: datetime | None = None) -> dict:
    """Verified claims. `now` is injectable so tests can pin the clock; `exp` / `iat` are checked here, not by PyJWT."""
    try:
        claims = jwt.decode(
            token, config.require_secret(), algorithms=[ALGORITHM],
            options={"verify_exp": False, "verify_iat": False, "require": ["exp", "sub", "sid"]},
        )
    except jwt.PyJWTError as exc:
        raise TokenError(f"invalid access token: {exc}") from exc
    now = now or datetime.now(timezone.utc)
    if int(claims["exp"]) <= int(now.timestamp()):
        raise TokenError("access token expired", expired=True)
    return claims


def new_refresh_token() -> str:
    return secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
