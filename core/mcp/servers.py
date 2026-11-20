"""Where the harness finds its MCP servers: the two local stdio servers of this repo.

The child process does not inherit the environment by default (MCP SDK), so the variables the servers
need are passed explicitly: Postgres URI and DeepSeek key for `mcp-memory`, data root for `mcp-catalog`.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from mcp import StdioServerParameters

from config.env import optional_env

ROOT = Path(__file__).resolve().parents[2]
PASS_ENV = ("HARNESS_POSTGRES_URI", "HARNESS_POSTGRES_POOL_SIZE", "DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL",
            "DEEPSEEK_MODEL", "DEEPSEEK_THINKING", "HARNESS_PROVIDER", "HARNESS_AGENT_TEMPERATURE",
            "SIM_DATA_ROOT", "MCP_MEMORY_WRITE_LOG", "PATH", "HOME")


def _spec(module: str, env_overrides: dict[str, str] | None = None) -> StdioServerParameters:
    env = {k: v for k, v in os.environ.items() if k in PASS_ENV or k.startswith(("DEEPSEEK_", "OPENAI_", "VLLM_"))}
    env["PYTHONPATH"] = str(ROOT)
    env["LANGSMITH_TRACING"] = "false"
    if os.environ.get("LANGSMITH_TRACING", "").lower() == "true":  # traced run: the memory server's consolidate joins
        env.update({k: v for k, v in os.environ.items() if k.startswith("LANGSMITH_")})  # the call's thread
    env.update(env_overrides or {})
    return StdioServerParameters(command=sys.executable, args=["-m", module], cwd=str(ROOT), env=env)


def local_servers(memory: bool = True, env_overrides: dict[str, str] | None = None) -> dict[str, StdioServerParameters]:
    """`{"catalog": ..., "memory": ...}` as subprocesses of this interpreter. `env_overrides`: e.g. a test DB URI."""
    specs = {"catalog": _spec("mcp_servers.catalog.server", env_overrides)}
    if memory:
        specs["memory"] = _spec("mcp_servers.memory.server", env_overrides)
    return specs


def tool_timeout_s() -> float:
    return float(optional_env("MCP_TOOL_TIMEOUT", "5"))
