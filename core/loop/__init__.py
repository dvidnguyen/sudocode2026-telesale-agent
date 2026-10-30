"""Harness loop (LangGraph): agent ↔ BTC tools, short-term + long-term memory trên Postgres.

- `graph.py`    chỉ nối node và cạnh (`build_graph`)
- `nodes.py`    các node (`make_agent`)
- `prompts.py`  system prompt
- `llm.py`      model cho agent (`build_model`)
- `tools.py`    9 tool BTC đã bọc (`build_tools`)
- `context.py`  `LoopContext`: tham số của cuộc gọi (`on`, `memory`), không lưu checkpoint
- `stores.py`   `open_stores()`: một pool Postgres cho checkpointer + long-term
"""
