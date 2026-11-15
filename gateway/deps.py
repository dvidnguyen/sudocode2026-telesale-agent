"""FastAPI dependencies shared by the routers: the `AuthService` and the current user."""

from __future__ import annotations

from fastapi import Depends, HTTPException, Request

from core.auth import AccessClaims, AuthError, AuthService

ACCESS_COOKIE = "access"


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
