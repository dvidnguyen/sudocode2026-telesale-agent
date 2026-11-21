"""`AuthService`: users, login, refresh (with rotation), logout. All DB access of the auth module lives here."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from psycopg.errors import UniqueViolation
from psycopg_pool import AsyncConnectionPool

from core.backoffice.auth.config import ROLES, STATUSES, AuthConfig
from core.backoffice.auth.passwords import hash_password, new_salt, verify_password
from core.backoffice.auth.tokens import (
    TokenError,
    decode_access_token,
    hash_refresh_token,
    issue_access_token,
    new_refresh_token,
)
from core.memory.db import new_id

Clock = Callable[[], datetime]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AuthError(Exception):
    """Rejected auth operation. `code` is stable for the API / UI: invalid_credentials, user_disabled,
    invalid_token, token_expired, session_revoked, token_reused, conflict, invalid_value."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class User:
    id: str
    username: str
    email: str
    display_name: str
    role: str
    status: str
    phone: str | None = None
    avatar: str | None = None

    def public(self) -> dict:
        """What the API returns and the UI shows; no hash, no salt."""
        return {
            "id": self.id, "username": self.username, "email": self.email, "display_name": self.display_name,
            "role": self.role, "status": self.status, "phone": self.phone, "avatar": self.avatar,
        }


@dataclass(frozen=True)
class AccessClaims:
    """Verified content of an access token; enough to render the header without a DB round trip."""

    user_id: str
    session_id: str
    username: str
    email: str
    display_name: str
    role: str
    exp: datetime


@dataclass(frozen=True)
class TokenPair:
    session_id: str
    access_token: str
    access_exp_at: datetime
    refresh_token: str
    refresh_exp_at: datetime


def _user(row: dict) -> User:
    return User(
        id=row["id"], username=row["username"], email=row["email"], display_name=row["display_name"],
        role=row["role"], status=row["status"], phone=row["phone"], avatar=row["avatar"],
    )


class AuthService:
    def __init__(self, pool: AsyncConnectionPool, config: AuthConfig | None = None, clock: Clock = utcnow):
        self.pool = pool
        self.config = config or AuthConfig()
        self.clock = clock

    # --- users -------------------------------------------------------------------------------------

    async def create_user(
        self, username: str, email: str, password: str, display_name: str | None = None,
        role: str = "staff", phone: str | None = None, avatar: str | None = None,
    ) -> User:
        if role not in ROLES:
            raise AuthError("invalid_value", f"role must be one of {ROLES}")
        if len(password) < 8:
            raise AuthError("invalid_value", "password must be at least 8 characters")
        salt = new_salt()
        row = {
            "id": new_id(), "username": username.strip().lower(), "email": email.strip().lower(),
            "display_name": (display_name or username).strip(), "password_hash": hash_password(password, salt),
            "salt": salt, "phone": phone, "role": role, "status": "active", "avatar": avatar,
        }
        try:
            async with self.pool.connection() as conn:
                await conn.execute(
                    "INSERT INTO users (id, username, email, display_name, password_hash, salt, phone, role, status, avatar)"
                    " VALUES (%(id)s, %(username)s, %(email)s, %(display_name)s, %(password_hash)s, %(salt)s,"
                    " %(phone)s, %(role)s, %(status)s, %(avatar)s)",
                    row,
                )
        except UniqueViolation as exc:
            raise AuthError("conflict", "username or email already exists") from exc
        return _user(row)

    async def get_user(self, user_id: str) -> User | None:
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT * FROM users WHERE id = %s", (user_id,))
            row = await cur.fetchone()
        return _user(row) if row else None

    async def list_users(self) -> list[User]:
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT * FROM users ORDER BY created_at")
            return [_user(r) for r in await cur.fetchall()]

    async def set_status(self, username: str, status: str) -> User:
        """Disabling also revokes every open session of that user."""
        if status not in STATUSES:
            raise AuthError("invalid_value", f"status must be one of {STATUSES}")
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                "UPDATE users SET status = %s, updated_at = %s WHERE username = %s RETURNING *",
                (status, self.clock(), username.strip().lower()),
            )
            row = await cur.fetchone()
            if not row:
                raise AuthError("invalid_value", f"no user {username!r}")
            if status == "disabled":
                await conn.execute(
                    "UPDATE sessions SET revoked_at = %s WHERE user_id = %s AND revoked_at IS NULL",
                    (self.clock(), row["id"]),
                )
        return _user(row)

    # --- login / refresh / logout -----------------------------------------------------------------

    async def login(
        self, login: str, password: str, user_agent: str | None = None, ip: str | None = None,
    ) -> tuple[User, TokenPair]:
        """`login` is the username or the email. Wrong user and wrong password give the same error."""
        key = login.strip().lower()
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT * FROM users WHERE username = %s OR email = %s", (key, key))
            row = await cur.fetchone()
        if not row or not verify_password(password, row["salt"], row["password_hash"]):
            raise AuthError("invalid_credentials", "wrong username or password")
        user = _user(row)
        if user.status != "active":
            raise AuthError("user_disabled", "account is disabled")
        now = self.clock()
        session_id = new_id()
        refresh = new_refresh_token()
        pair = self._issue(user, session_id, refresh, now, now + self.config.refresh_ttl)
        async with self.pool.connection() as conn:
            await conn.execute(
                "INSERT INTO sessions (id, user_id, refresh_token_hash, access_exp_at, refresh_exp_at,"
                " user_agent, ip, created_at, last_used_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (session_id, user.id, hash_refresh_token(refresh), pair.access_exp_at, pair.refresh_exp_at,
                 user_agent, ip, now, now),
            )
        return user, pair

    async def refresh(self, refresh_token: str) -> tuple[User, TokenPair]:
        """Rotate: the presented token is replaced by a new one. A token that was already rotated is a reuse
        (stolen or replayed) and revokes the whole session."""
        token_hash = hash_refresh_token(refresh_token)
        now = self.clock()
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                "SELECT s.*, u.status AS user_status FROM sessions s JOIN users u ON u.id = s.user_id"
                " WHERE s.refresh_token_hash = %s",
                (token_hash,),
            )
            session = await cur.fetchone()
            if not session:
                cur = await conn.execute("SELECT id FROM sessions WHERE previous_refresh_hash = %s", (token_hash,))
                reused = await cur.fetchone()
                if reused:
                    await conn.execute("UPDATE sessions SET revoked_at = %s WHERE id = %s", (now, reused["id"]))
                    raise AuthError("token_reused", "refresh token was already used; session revoked")
                raise AuthError("invalid_token", "unknown refresh token")
            if session["revoked_at"] is not None:
                raise AuthError("session_revoked", "session was logged out")
            if session["refresh_exp_at"] <= now:
                raise AuthError("token_expired", "refresh token expired; log in again")
            if session["user_status"] != "active":
                raise AuthError("user_disabled", "account is disabled")
            user = await self.get_user(session["user_id"])
            assert user is not None  # FK guarantees it
            new_refresh = new_refresh_token()
            pair = self._issue(user, session["id"], new_refresh, now, session["refresh_exp_at"])
            await conn.execute(
                "UPDATE sessions SET refresh_token_hash = %s, previous_refresh_hash = %s, access_exp_at = %s,"
                " last_used_at = %s WHERE id = %s",
                (hash_refresh_token(new_refresh), token_hash, pair.access_exp_at, now, session["id"]),
            )
        return user, pair

    async def logout(self, session_id: str | None = None, refresh_token: str | None = None) -> bool:
        """Revoke by session id (from a valid access token) or by refresh token (when the access one expired).
        True when a session was revoked now."""
        now = self.clock()
        async with self.pool.connection() as conn:
            if session_id:
                cur = await conn.execute(
                    "UPDATE sessions SET revoked_at = %s WHERE id = %s AND revoked_at IS NULL", (now, session_id),
                )
            elif refresh_token:
                cur = await conn.execute(
                    "UPDATE sessions SET revoked_at = %s WHERE refresh_token_hash = %s AND revoked_at IS NULL",
                    (now, hash_refresh_token(refresh_token)),
                )
            else:
                return False
            return cur.rowcount == 1

    def authenticate(self, access_token: str) -> AccessClaims:
        """Verify an access token without the database (what every API request does)."""
        try:
            c = decode_access_token(access_token, self.config, self.clock())
        except TokenError as exc:
            raise AuthError("token_expired" if exc.expired else "invalid_token", str(exc)) from exc
        return AccessClaims(
            user_id=c["sub"], session_id=c["sid"], username=c["username"], email=c["email"],
            display_name=c["name"], role=c["role"], exp=datetime.fromtimestamp(c["exp"], tz=timezone.utc),
        )

    def _issue(self, user: User, session_id: str, refresh: str, now: datetime, refresh_exp: datetime) -> TokenPair:
        access_exp = now + self.config.access_ttl
        claims = {
            "sub": user.id, "sid": session_id, "username": user.username, "email": user.email,
            "name": user.display_name, "role": user.role,
        }
        return TokenPair(
            session_id=session_id,
            access_token=issue_access_token(claims, access_exp, now, self.config),
            access_exp_at=access_exp,
            refresh_token=refresh,
            refresh_exp_at=refresh_exp,
        )
