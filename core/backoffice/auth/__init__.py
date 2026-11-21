"""Staff authentication: users, login sessions and tokens (gateway API, not the agent).

- `users`: who may log in (`username` / `email`, scrypt password hash, `role`, `status`).
- `sessions`: one row per login; holds the hash of the current refresh token. Logout = `revoked_at`.
- Access token: short-lived JWT (HS256) verified without touching the database.
- Refresh token: random secret, rotated on every use; reuse of a rotated token revokes the session.

`AuthService` is the only entry point; `gateway/api.py` wraps it as HTTP endpoints.
"""

from core.backoffice.auth.config import AuthConfig
from core.backoffice.auth.db import init_auth_schema
from core.backoffice.auth.service import AccessClaims, AuthError, AuthService, TokenPair, User

__all__ = ["AccessClaims", "AuthConfig", "AuthError", "AuthService", "TokenPair", "User", "init_auth_schema"]
