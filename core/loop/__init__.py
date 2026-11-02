"""LangGraph call loop: agent ⇄ BTC tools, short-term + long-term memory on Postgres.

- `graph.py`    graph wiring: nodes, edges, checkpointer (`build_graph`)
- `nodes.py`    graph nodes (`make_identify`, `make_agent`)
- `prompts.py`  system prompt
- `llm.py`      chat model for the agent (`build_model`)
- `tools.py`    the 9 wrapped BTC tools (`build_tools`)
- `state.py`    `CallState`: short-term state (`messages`, `on`, `identity`, `customer`, `slots`), checkpointed
- `context.py`  `LoopContext`: per-call dependencies (`long_term_memory`), not checkpointed
- `stores.py`   `open_stores()`: one Postgres pool for the checkpointer + long-term memory
"""
