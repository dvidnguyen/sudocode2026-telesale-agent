"""AgentCore HTTP entry point. Reuse the gateway handlers and their authorization."""

import base64
import json
from dataclasses import dataclass

import httpx
from fastapi import APIRouter, HTTPException, Request, WebSocket

from adapters.agentcore import Command, SESSION_HEADER, call_id, encode, validate_path
from core.backoffice.auth import AuthError

router = APIRouter()


@dataclass
class Binding:
    session: str
    owner: str
    socket: WebSocket | None = None
    ending: bool = False


def result(status, detail):
    return {
        "status": status,
        "content_type": "application/json",
        "body": encode(json.dumps({"detail": detail}).encode()),
    }


@router.post("/invocations")
async def invoke(cmd: Command, request: Request):
    try:
        return await dispatch(cmd, request)
    except HTTPException as exc:
        return result(exc.status_code, exc.detail)
    except AuthError as exc:
        return result(401, {"code": exc.code, "message": exc.message})


async def dispatch(cmd: Command, request: Request):
    state = request.app.state
    sid = str(cmd.session)
    if request.headers.get(SESSION_HEADER) != sid:
        raise HTTPException(403, "Session mismatch")
    validate_path(cmd.path)
    token = cmd.token.get_secret_value()
    user = state.auth.authenticate(token)
    binding = getattr(state, "binding", None)
    start = cmd.path == "/calls" and cmd.method == "POST"
    end = cmd.path == f"/calls/{sid}/end" and cmd.method == "POST"
    target = call_id(cmd.path)
    if binding and (binding.session != sid or binding.owner != user.user_id):
        raise HTTPException(403, "Session mismatch")
    if target and target != sid:
        raise HTTPException(403, "Call mismatch")
    if target and cmd.method != "GET" and (not binding or binding.ending):
        raise HTTPException(410, "Call is closed or runtime session was lost")
    if not binding and cmd.method == "GET" and (target or cmd.path == "/calls"):
        state.calls = await state.ui_store.load_calls(owner=user.user_id, session=target)
    try:
        data = base64.b64decode(cmd.body, validate=True)
        if start:
            payload = json.loads(data)
            if not isinstance(payload, dict):
                raise ValueError()
            payload["session_id"] = sid
            data = json.dumps(payload).encode()
    except ValueError:
        raise HTTPException(400, "Invalid request body") from None

    if start:
        if binding or sid in state.calls:
            raise HTTPException(409, "Call already exists")
        state.binding = Binding(sid, user.user_id)
    if end:
        binding.ending = True
    try:
        # ASGITransport invokes the in-process FastAPI router, without a loopback server.
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=request.app), base_url="http://runtime"
        ) as app:
            url = httpx.URL(path=cmd.path, query=cmd.query.encode("ascii"))
            response = await app.request(
                cmd.method,
                url,
                content=data,
                headers={
                    "authorization": f"Bearer {token}",
                    "content-type": cmd.content_type,
                    "x-speech-end-lag-ms": cmd.speech_lag,
                },
            )
        if response.is_success and end:
            state.binding = None
            if binding.socket is not None:
                try:
                    await binding.socket.close(code=1000)
                except (RuntimeError, OSError):
                    pass
        return {
            "status": response.status_code,
            "body": encode(response.content),
            "content_type": response.headers.get("content-type", "application/octet-stream"),
        }
    finally:
        if start and sid not in state.calls:
            state.binding = None
        if end:
            binding.ending = False


async def audio(socket: WebSocket):
    from gateway.voice_stream_routes import stream_authorized

    binding = getattr(socket.app.state, "binding", None)
    sid = socket.headers.get(SESSION_HEADER) or socket.query_params.get(SESSION_HEADER)
    if not binding or binding.ending or binding.session != sid:
        await socket.close(code=4403)
        return
    if binding.socket is not None:
        await socket.close(code=4409)
        return
    binding.socket = socket
    try:
        await stream_authorized(socket, binding.session, 16000)
    finally:
        binding.socket = None
