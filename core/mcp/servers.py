"""Where the harness finds its MCP servers: the local stdio servers of this repo (catalog, order, memory, knowledge).

The child process does not inherit the environment by default (MCP SDK), so the variables the servers
need are passed explicitly: Postgres URI for `mcp-memory` and for the BTC state `mcp-catalog` / `mcp-order` share,
data root for the BTC mock. No model key: no server calls an LLM (the end-of-call extraction runs in the harness).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from mcp import StdioServerParameters

from config.env import optional_env

ROOT = Path(__file__).resolve().parents[2]
PASS_ENV = ("DEPLOYMENT_MODE", "HARNESS_POSTGRES_URI", "HARNESS_POSTGRES_POOL_SIZE", "SIM_DATA_ROOT", "MCP_MEMORY_WRITE_LOG", "PATH", "HOME",
            "HF_HOME", "HF_HUB_OFFLINE", "HF_ENDPOINT")  # model cache and Hub switches for mcp-knowledge


def _spec(module: str, env_overrides: dict[str, str] | None = None) -> StdioServerParameters:
    env = {k: v for k, v in os.environ.items() if k in PASS_ENV}
    env["PYTHONPATH"] = str(ROOT)
    env["LANGSMITH_TRACING"] = "false"
    if os.environ.get("LANGSMITH_TRACING", "").lower() == "true":  # traced run: the memory server's consolidate joins
        env.update({k: v for k, v in os.environ.items() if k.startswith("LANGSMITH_")})  # the call's thread
    env.update(env_overrides or {})
    return StdioServerParameters(command=sys.executable, args=["-m", module], cwd=str(ROOT), env=env)


def local_servers(memory: bool = True, env_overrides: dict[str, str] | None = None,
                  knowledge: bool = False) -> dict[str, StdioServerParameters]:
    """`{"catalog", "order", "memory"?, "knowledge"?}` as subprocesses of this interpreter. `env_overrides`: e.g. a
    test DB URI (also where catalog and order keep the BTC state). `knowledge`: also start `mcp-knowledge` (`rag_via`)."""
    specs = {"catalog": _spec("mcp_servers.catalog.server", env_overrides),
             "order": _spec("mcp_servers.order.server", env_overrides)}
    if memory:
        specs["memory"] = _spec("mcp_servers.memory.server", env_overrides)
    if knowledge:
        specs["knowledge"] = knowledge_server(env_overrides)
    return specs


def knowledge_server(env_overrides: dict[str, str] | None = None) -> StdioServerParameters:
    keys = ("QDRANT_URL", "QDRANT_TIMEOUT_SECONDS", "HARNESS_KB_CHUNKS", "RAG_TRANSPORT",
            "RAG_SERVICE_URL", "RAG_LAMBDA_FUNCTION", "INDEXER_LAMBDA_FUNCTION",
            "VECTOR_STORE_PROVIDER", "INDEX_STORAGE_PROVIDER", "INDEX_STORAGE_PATH",
            "INDEX_S3_BUCKET", "INDEX_S3_PREFIX", "AWS_REGION", "AWS_DEFAULT_REGION",
            "AWS_CONTAINER_CREDENTIALS_FULL_URI", "AWS_CONTAINER_CREDENTIALS_RELATIVE_URI",
            "AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE", "AWS_WEB_IDENTITY_TOKEN_FILE", "AWS_ROLE_ARN")
    env = {k: os.environ[k] for k in keys if k in os.environ}
    env.update(env_overrides or {})
    return _spec("mcp_servers.knowledge.server", env)


def rag_via() -> str:
    """`HARNESS_RAG_VIA`: where policy RAG runs. `mcp` (default) = the `mcp-knowledge` server; `inproc` = inside the
    agent process (same docs; docs/eval/reports/2026-11-18/rag-via-mcp-2026-11-18.md)."""
    value = optional_env("HARNESS_RAG_VIA", "mcp").strip().lower()
    if value not in ("mcp", "inproc"):
        raise ValueError(f"HARNESS_RAG_VIA must be mcp | inproc, got {value!r}")
    return value


def tool_timeout_s() -> float:
    return float(optional_env("MCP_TOOL_TIMEOUT", "5"))
