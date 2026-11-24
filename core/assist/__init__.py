"""Checks on what the shop is about to promise a customer. Rules only; no LLM call here.

- `policy`: facts read from BTC's policy docs (chunk ids kept as citations).
- `commitments`: what a message promises that the policy does not allow (used by copilot before a reply is sent).
"""
