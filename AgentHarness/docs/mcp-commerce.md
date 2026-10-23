# Commerce MCP server

Run from repo root: `.venv/Scripts/python.exe -m AgentHarness.core.tools.impl.server`.
Transport: stdio, MCP SDK v1. Harness starts this process automatically.
Nine tools wrap the original BTC functions without editing BTC files.
All fields starting with `_` are removed recursively before returning results.
Harness enforces caller identity, business date, confirmation and idempotency.
Direct MCP access is a local development interface, not a public commerce endpoint.
