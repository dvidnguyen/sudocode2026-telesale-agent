from __future__ import annotations

import pytest

from core.backoffice.auth.service import AuthError


async def test_login_returns_user_and_tokens(auth, clock):
    user, pair = await auth.login("AN@example.com", "matkhau123", user_agent="pytest")
    assert user.display_name == "Nguyễn Văn An" and user.role == "staff"
    claims = auth.authenticate(pair.access_token)
    assert (claims.user_id, claims.session_id, claims.email) == (user.id, pair.session_id, "an@example.com")
    assert pair.access_exp_at == clock.now + auth.config.access_ttl
    assert pair.refresh_exp_at == clock.now + auth.config.refresh_ttl


async def test_wrong_password_and_unknown_user_look_the_same(auth):
    with pytest.raises(AuthError) as a:
        await auth.login("an", "sai-mat-khau")
    with pytest.raises(AuthError) as b:
        await auth.login("khong-co", "matkhau123")
    assert a.value.code == b.value.code == "invalid_credentials"


async def test_duplicate_user_and_weak_password(auth):
    with pytest.raises(AuthError) as exc:
        await auth.create_user("an", "other@example.com", "matkhau123")
    assert exc.value.code == "conflict"
    with pytest.raises(AuthError) as exc:
        await auth.create_user("binh", "binh@example.com", "short")
    assert exc.value.code == "invalid_value"


async def test_access_token_expires_but_refresh_rotates(auth, clock):
    _, pair = await auth.login("an", "matkhau123")
    clock.advance(minutes=31)
    with pytest.raises(AuthError) as exc:
        auth.authenticate(pair.access_token)
    assert exc.value.code == "token_expired"

    _, pair2 = await auth.refresh(pair.refresh_token)
    assert pair2.session_id == pair.session_id
    assert pair2.refresh_token != pair.refresh_token
    assert pair2.refresh_exp_at == pair.refresh_exp_at  # rotation keeps the session's end date
    assert auth.authenticate(pair2.access_token).session_id == pair.session_id


async def test_reusing_a_rotated_refresh_token_revokes_the_session(auth):
    _, pair = await auth.login("an", "matkhau123")
    _, pair2 = await auth.refresh(pair.refresh_token)
    with pytest.raises(AuthError) as exc:
        await auth.refresh(pair.refresh_token)
    assert exc.value.code == "token_reused"
    with pytest.raises(AuthError) as exc:  # the current token is dead too
        await auth.refresh(pair2.refresh_token)
    assert exc.value.code == "session_revoked"


async def test_logout_revokes_refresh(auth):
    _, pair = await auth.login("an", "matkhau123")
    assert await auth.logout(session_id=pair.session_id)
    assert not await auth.logout(session_id=pair.session_id)  # already revoked
    with pytest.raises(AuthError) as exc:
        await auth.refresh(pair.refresh_token)
    assert exc.value.code == "session_revoked"
    _, pair2 = await auth.login("an", "matkhau123")
    assert await auth.logout(refresh_token=pair2.refresh_token)


async def test_refresh_expires_after_seven_days(auth, clock):
    _, pair = await auth.login("an", "matkhau123")
    clock.advance(days=7)
    with pytest.raises(AuthError) as exc:
        await auth.refresh(pair.refresh_token)
    assert exc.value.code == "token_expired"


async def test_disabled_user_cannot_login_or_refresh(auth):
    _, pair = await auth.login("an", "matkhau123")
    await auth.set_status("an", "disabled")
    with pytest.raises(AuthError) as exc:
        await auth.login("an", "matkhau123")
    assert exc.value.code == "user_disabled"
    with pytest.raises(AuthError) as exc:
        await auth.refresh(pair.refresh_token)
    assert exc.value.code == "session_revoked"  # disabling revoked the open session
    await auth.set_status("an", "active")
    await auth.login("an", "matkhau123")
