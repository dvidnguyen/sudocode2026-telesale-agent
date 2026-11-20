"""Off-the-shelf MCP servers outside the shop mock (đề bonus): Google Calendar for callbacks, Google Sheets for the
price list. Run on their own `MCPClient`, started in the background, so a slow `npx` / `uvx` or a network failure
never blocks the agent; every caller treats them as optional. Never bound to the LLM."""
