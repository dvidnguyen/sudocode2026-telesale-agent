"""FastAPI dependencies shared by the routers: the `AuthService` and the current user."""

from __future__ import annotations

from fastapi import Depends, HTTPException, Request

from config.env import optional_env
from core.auth import AccessClaims, AuthError, AuthService

ACCESS_COOKIE = "access"


def auth_required() -> bool:
    """Same switch as the UI (`AUTH_REQUIRED`, default off during M1): when off, `/calls/*` works without a login."""
    return optional_env("AUTH_REQUIRED", "false").lower() == "true"


def get_auth(request: Request) -> AuthService:
    return request.app.state.auth


def current_user(request: Request, auth: AuthService = Depends(get_auth)) -> AccessClaims:
    """Access token from `Authorization: Bearer` or the `access` cookie; 401 with a stable `code` otherwise."""
    header = request.headers.get("authorization", "")
    token = header[7:] if header.lower().startswith("bearer ") else request.cookies.get(ACCESS_COOKIE, "")
    if not token:
        raise HTTPException(401, {"code": "unauthenticated", "message": "missing access token"})
    try:
        return auth.authenticate(token)
    except AuthError as exc:
        raise HTTPException(401, {"code": exc.code, "message": exc.message}) from exc


def optional_user(request: Request, auth: AuthService = Depends(get_auth)) -> AccessClaims | None:
    """`current_user` when the gate is on; None (no check) when it is off."""
    return current_user(request, auth) if auth_required() else None
