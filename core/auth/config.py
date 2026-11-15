"""Auth config from `.env`: signing secret and token lifetimes."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta

from config.env import int_env, optional_env

ROLES = ("staff", "supervisor")
STATUSES = ("active", "disabled")


def _secret() -> str:
    return optional_env("AUTH_JWT_SECRET", "")


@dataclass(frozen=True)
class AuthConfig:
    jwt_secret: str = field(default_factory=_secret)
    access_ttl: timedelta = field(default_factory=lambda: timedelta(minutes=int_env("AUTH_ACCESS_TTL_MINUTES", 30)))
    refresh_ttl: timedelta = field(default_factory=lambda: timedelta(days=int_env("AUTH_REFRESH_TTL_DAYS", 7)))

    def require_secret(self) -> str:
        if len(self.jwt_secret) < 32:
            raise RuntimeError("AUTH_JWT_SECRET must be set (32+ characters): `openssl rand -hex 32`")
        return self.jwt_secret
