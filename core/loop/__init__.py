"""LangGraph call loop: agent ⇄ BTC tools, short-term + long-term memory on Postgres.

- `graph.py`    graph wiring: nodes, edges, checkpointer (`build_graph`)
- `nodes.py`    graph nodes (`make_turn`, `make_agent`)
- `prompts.py`  system prompt
- `llm.py`      chat model for the agent (`build_model`)
- `tools.py`    the 9 wrapped BTC tools (`build_tools`)
- `state.py`    `CallState`: short-term state (`messages`, `on`, `identity`, `customer`, `slots`), checkpointed
- `context.py`  `CallContext`: per-call dependencies (`long_term_memory`), not checkpointed
Memory database (checkpointer + long-term memory, one Postgres pool): `core/memory/connect.py` (`open_db`).
"""
