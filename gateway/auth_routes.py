"""`/auth/*`: login, refresh, logout, me. Thin wrappers over `core.backoffice.auth.AuthService`."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from core.backoffice.auth import AccessClaims, AuthService, TokenPair, User
from gateway.deps import current_user, get_auth

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginBody(BaseModel):
    login: str = Field(min_length=1, description="username or email")
    password: str = Field(min_length=1)


class RefreshBody(BaseModel):
    refresh_token: str = Field(min_length=1)


class LogoutBody(BaseModel):
    refresh_token: str | None = None


class TokensOut(BaseModel):
    session_id: str
    access_token: str
    access_exp_at: datetime
    refresh_token: str
    refresh_exp_at: datetime
    user: dict

    @classmethod
    def of(cls, user: User, pair: TokenPair) -> TokensOut:
        return cls(
            session_id=pair.session_id, access_token=pair.access_token, access_exp_at=pair.access_exp_at,
            refresh_token=pair.refresh_token, refresh_exp_at=pair.refresh_exp_at, user=user.public(),
        )


@router.post("/login", response_model=TokensOut)
async def login(body: LoginBody, request: Request) -> TokensOut:
    user, pair = await get_auth(request).login(
        body.login, body.password,
        user_agent=request.headers.get("user-agent"),
        ip=request.client.host if request.client else None,
    )
    return TokensOut.of(user, pair)


@router.post("/refresh", response_model=TokensOut)
async def refresh(body: RefreshBody, request: Request) -> TokensOut:
    user, pair = await get_auth(request).refresh(body.refresh_token)
    return TokensOut.of(user, pair)


@router.post("/logout")
async def logout(request: Request, body: LogoutBody | None = None) -> dict:
    """Revokes the session of the access token when it is still valid, else the one owning `refresh_token`."""
    auth = get_auth(request)
    session_id = None
    try:
        session_id = current_user(request, auth).session_id
    except HTTPException:  # expired / missing access token: fall back to the refresh token
        pass
    revoked = await auth.logout(session_id=session_id, refresh_token=body.refresh_token if body else None)
    return {"revoked": revoked}


@router.get("/me")
async def me(claims: AccessClaims = Depends(current_user), auth: AuthService = Depends(get_auth)) -> dict:
    user = await auth.get_user(claims.user_id)
    if user is None or user.status != "active":
        raise HTTPException(401, {"code": "user_disabled", "message": "account is disabled"})
    return user.public()
