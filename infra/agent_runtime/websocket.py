"""Alias for an existing live session. HTTP controls still own start and end."""

from fastapi import APIRouter, WebSocket

from gateway.voice_stream_routes import voice_stream

router = APIRouter()


@router.websocket("/ws")
async def ws(socket: WebSocket, session_id: str, sr: int = 16000):
    await voice_stream(socket, session_id, sr)
