# ADR 0002: Explicit LangGraph harness with local MCP tools

Date: 2026-10-23. Status: implemented MVP; internal contracts remain drafts.

Use LangChain messages/Gemini binding and an explicit LangGraph StateGraph, not a prebuilt agent.
Each mandatory pipeline step has its own node and diagnostics. A composition root in `AgentHarness/apps/bootstrap.py`
selects the concrete module implementations. Core calls other modules through interfaces.

The entire implementation now lives under `AgentHarness/`, per Huy's requested ownership boundary.
Gateway support uses a separate ChatOpenAI adapter and `HARNESS_OPENAI_*` config; it never reconfigures Codex
or reuses the simulator's OpenAI credentials. Provider selection is explicit to keep evaluations comparable.

Two MCP SDK v1 stdio processes expose commerce and memory mock tools. BTC commerce code is loaded
unchanged once per process, so orders/callbacks survive across sessions within that process.
MCP adapters retain official names; Gemini function names use a reversible alias.

Customer memory is independent of session-scoped LangGraph checkpoints. Only sanitized state is checkpointed;
trusted contact identifiers and token mappings stay in ephemeral runtime context.
Guardrail inspects the full draft before delivery. Buffering costs TTFT but avoids emitting an unchecked draft.
Provider first-token latency is recorded separately and is not presented as customer-visible TTFT.

```mermaid
flowchart TD
  N[Normalize] --> I[Input guardrail] --> C[Identify] --> B[Memory + Call Brief]
  B --> R[Router] --> O[Orchestrator]
  O --> T[MCP tools / RAG mock] --> O
  O --> G[Generate answer] --> V[Output guardrail]
  V -->|pass| M[Memory write]
  V -->|first failure| F[One repair] --> V
  V -->|second failure| S[Safe fallback] --> M
  M --> L[Trace] --> E[Answer / done]
```
