from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from core.backoffice.auth import AuthError


def install_common(app: FastAPI):
    @app.exception_handler(AuthError)
    async def auth_error(_: Request, exc: AuthError) -> JSONResponse:
        status = 409 if exc.code == "conflict" else 400 if exc.code == "invalid_value" else 401
        return JSONResponse(
            {"detail": {"code": exc.code, "message": exc.message}}, status_code=status
        )

    @app.get("/health")
    async def health() -> dict:
        return {"ok": True}
