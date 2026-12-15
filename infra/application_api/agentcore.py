"""AWS-only HTTP facade. Browser credentials never become AWS credentials."""

import asyncio
import base64
import json
from urllib.parse import quote
from uuid import uuid4, uuid5, NAMESPACE_URL

import boto3
from botocore.auth import SigV4QueryAuth
from botocore.awsrequest import AWSRequest
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, HTTPException, Request, Response

from adapters.agentcore import SESSION_HEADER, call_id, encode, validate_path
from config.providers import required
from gateway.deps import ACCESS_COOKIE, current_user

router = APIRouter()
SCHEMA = """
CREATE TABLE IF NOT EXISTS agentcore_calls (
    session_id text PRIMARY KEY,
    owner_id text NOT NULL,
    runtime_arn text NOT NULL,
    qualifier text NOT NULL,
    closed boolean NOT NULL DEFAULT false,
    opened_at timestamptz NOT NULL DEFAULT now()
)
"""


class AgentCore:
    def __init__(self):
        self.arn = required("AGENT_RUNTIME_ARN")
        self.qualifier = required("AGENT_RUNTIME_QUALIFIER")
        self.aws = boto3.Session()
        self.client = self.aws.client(
            "bedrock-agentcore",
            config=Config(connect_timeout=3, read_timeout=27, retries={"total_max_attempts": 1}),
        )

    def url(self, session: str) -> str:
        # Same SigV4 query signing as AgentCoreRuntimeClient.generate_presigned_url.
        endpoint = self.client.meta.endpoint_url
        req = AWSRequest(
            method="GET",
            url=f"{endpoint}/runtimes/{quote(self.arn, safe='')}/ws",
            params={"qualifier": self.qualifier, SESSION_HEADER: session},
        )
        creds = self.aws.get_credentials().get_frozen_credentials()
        SigV4QueryAuth(
            creds, "bedrock-agentcore", self.client.meta.region_name, expires=60
        ).add_auth(req)
        return req.url.replace("https://", "wss://", 1)

    def invoke(self, command: dict) -> dict:
        result = self.client.invoke_agent_runtime(
            agentRuntimeArn=self.arn,
            qualifier=self.qualifier,
            runtimeSessionId=command["session"],
            contentType="application/json",
            accept="application/json",
            payload=json.dumps(command).encode(),
        )
        stream = result["response"]
        try:
            if result.get("runtimeSessionId", command["session"]) != command["session"]:
                raise HTTPException(502, "AgentCore session mismatch")
            return json.load(stream)
        finally:
            stream.close()


async def owner(request, sid, user):
    client = request.app.state.bridge
    async with request.app.state.pool.connection() as conn:
        row = await (
            await conn.execute(
                "SELECT closed FROM agentcore_calls WHERE session_id=%s AND owner_id=%s "
                "AND runtime_arn=%s AND qualifier=%s",
                (sid, user.user_id, client.arn, client.qualifier),
            )
        ).fetchone()
    if not row:
        raise HTTPException(404, "Unknown call")
    return row


@router.get("/auth/session")
async def session(response: Response, user=Depends(current_user)):
    """Verify the access cookie for Amplify SSR without sharing the JWT key with the UI."""
    response.headers["Cache-Control"] = "no-store"
    return {
        "id": user.user_id,
        "sessionId": user.session_id,
        "username": user.username,
        "email": user.email,
        "displayName": user.display_name,
        "role": user.role,
    }


@router.post("/calls/{session_id}/voice/ws-url")
async def ws_url(session_id: str, request: Request, response: Response, user=Depends(current_user)):
    if (await owner(request, session_id, user))["closed"]:
        raise HTTPException(410, "Call ended")
    response.headers["Cache-Control"] = "no-store"
    return {"url": await asyncio.to_thread(request.app.state.bridge.url, session_id)}


@router.api_route(
    "/{route:path}", methods=["GET", "POST", "PATCH", "PUT", "DELETE"], include_in_schema=False
)
async def forward(route: str, request: Request, user=Depends(current_user)):
    path = "/" + route
    validate_path(path)
    client = request.app.state.bridge
    start = path == "/calls" and request.method == "POST"
    sid = call_id(path)
    end = sid and path == f"/calls/{sid}/end" and request.method == "POST"
    if sid:
        row = await owner(request, sid, user)
        if row["closed"] and request.method != "GET":
            raise HTTPException(410, "Call ended")
    elif start:
        sid = str(uuid4())
    else:
        # Keep the authenticated management console separate from live voice sessions.
        sid = str(uuid5(NAMESPACE_URL, f"{client.arn}/{client.qualifier}/console/{user.user_id}"))
    header = request.headers.get("authorization", "")
    token = header[7:] if header.lower().startswith("bearer ") else request.cookies[ACCESS_COOKIE]
    command = dict(
        session=sid,
        method=request.method,
        path=path,
        token=token,
        content_type=request.headers.get("content-type", "application/json"),
        speech_lag=request.headers.get("x-speech-end-lag-ms", "0"),
        query=request.url.query,
        body=encode(await request.body()),
    )
    try:
        result = await asyncio.to_thread(client.invoke, command)
        status = result["status"]
        body = base64.b64decode(result["body"], validate=True)
    except (ClientError, BotoCoreError, ValueError, KeyError, TypeError):
        raise HTTPException(502, "AgentCore invocation failed") from None
    if 200 <= status < 300 and (start or end):
        async with request.app.state.pool.connection() as conn:
            if start:
                if json.loads(body).get("session_id") != sid:
                    raise HTTPException(502, "AgentCore start mismatch")
                await conn.execute(
                    "INSERT INTO agentcore_calls(session_id,owner_id,runtime_arn,qualifier) VALUES(%s,%s,%s,%s)",
                    (sid, user.user_id, client.arn, client.qualifier),
                )
            else:
                await conn.execute(
                    "UPDATE agentcore_calls SET closed=true WHERE session_id=%s", (sid,)
                )
    return Response(
        body, status, headers={"content-type": result["content_type"], "cache-control": "no-store"}
    )
