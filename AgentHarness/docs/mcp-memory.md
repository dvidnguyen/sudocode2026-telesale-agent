# Memory MCP mock

Run from repo root: `.venv/Scripts/python.exe -m AgentHarness.core.memory.mock.server`.
Transport: stdio; automatically started by the harness.
Tools: `memory.read`, `memory.write`, `memory.end_session`.
Process-local working records and end-session summaries; no durable storage or semantic consolidation.
Replace the implementation through `MemoryPort` when integrating the real memory module.
