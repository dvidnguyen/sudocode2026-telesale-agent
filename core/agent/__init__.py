"""The call graph (LangGraph): perceive → retrieve → route → turn → tools ⇄ agent → guard, one customer turn per run.

- `graph.py`    graph wiring: nodes, edges, checkpointer (`build_graph`)
- `nodes.py`    graph nodes (`make_turn`, `make_agent`)
- `prompts.py`  system prompt
- `guard.py`    reply rules (layer 1); `judge/` = Jev checks (layer 2)
- `tools.py`    the wrapped BTC tools (`build_tools`)
- `state.py`    `CallState`: short-term state (`messages`, `on`, `identity`, `customer`, `slots`), checkpointed
- `context.py`  `CallContext`: per-call dependencies (`long_term_memory`), not checkpointed
Chat models: `core/llm`. Policy RAG: `core/knowledge`. Memory database (checkpointer + long-term memory, one Postgres pool): `core/memory/connect.py` (`open_db`).
"""
