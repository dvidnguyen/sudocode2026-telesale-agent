"""Shared envelope for the private AgentCore invocation endpoint."""

import base64
import re
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, Field, SecretStr

SESSION_HEADER = "X-Amzn-Bedrock-AgentCore-Runtime-Session-Id"
# Leave room for base64, session metadata and the Lambda proxy envelope.
MAX_BYTES = 4_000_000


def call_id(path: str) -> str | None:
    if not path.startswith("/calls/"):
        return None
    value = path.split("/")[2]
    try:
        if str(UUID(value)) == value:
            return value
    except ValueError:
        pass
    raise HTTPException(404, "Unknown call")


def validate_path(path: str) -> None:
    # Only application routes. Never dispatch to a URL, docs, auth, or this bridge.
    parts = path.split("/")
    if (
        not path.startswith("/")
        or any(part in ("", ".", "..") for part in parts[1:])
        or re.search(r"[?#%\\\x00-\x1f]", path)
        or parts[1] in {"invocations", "ping", "ws", "auth", "docs", "redoc", "openapi.json"}
    ):
        raise HTTPException(404, "Unknown route")


def encode(data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "AgentCore payload too large")
    return base64.b64encode(data).decode("ascii")


class Command(BaseModel):
    session: UUID
    method: str = Field(pattern="^(GET|POST|PUT|PATCH|DELETE)$")
    path: str
    query: str = ""
    content_type: str = "application/json"
    speech_lag: str = "0"
    body: str = ""
    token: SecretStr
