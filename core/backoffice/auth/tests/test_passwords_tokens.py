from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from core.backoffice.auth.config import AuthConfig
from core.backoffice.auth.passwords import hash_password, new_salt, verify_password
from core.backoffice.auth.tokens import TokenError, decode_access_token, hash_refresh_token, issue_access_token, new_refresh_token

CONFIG = AuthConfig(jwt_secret="unit-" + "s" * 40)


def test_password_hash_uses_salt():
    s1, s2 = new_salt(), new_salt()
    assert hash_password("abc12345", s1) != hash_password("abc12345", s2)
    assert verify_password("abc12345", s1, hash_password("abc12345", s1))
    assert not verify_password("abc12346", s1, hash_password("abc12345", s1))


def test_access_token_roundtrip_and_expiry():
    now = datetime(2026, 11, 15, tzinfo=timezone.utc)
    token = issue_access_token({"sub": "u1", "sid": "s1"}, now + timedelta(minutes=30), now, CONFIG)
    assert decode_access_token(token, CONFIG, now + timedelta(minutes=29))["sub"] == "u1"
    with pytest.raises(TokenError) as exc:
        decode_access_token(token, CONFIG, now + timedelta(minutes=30))
    assert exc.value.expired
    with pytest.raises(TokenError) as exc:
        decode_access_token(token, AuthConfig(jwt_secret="other-" + "s" * 40), now)
    assert not exc.value.expired


def test_secret_required():
    with pytest.raises(RuntimeError):
        issue_access_token({"sub": "u", "sid": "s"}, datetime.now(timezone.utc), datetime.now(timezone.utc), AuthConfig(jwt_secret="short"))


def test_refresh_tokens_are_random_and_hashed():
    a, b = new_refresh_token(), new_refresh_token()
    assert a != b and len(a) >= 40
    assert hash_refresh_token(a) != a and len(hash_refresh_token(a)) == 64
