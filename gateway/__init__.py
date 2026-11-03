"""Entry points (CLI, API, eval runner): thin adapters with no AI logic.

Each gateway drives `app.CallAgent` through start_call → respond → end_call, so all channels behave alike.
"""
