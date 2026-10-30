""" Memory layer with 3 layer

    Working short-term memory (state, LangGraph checkpointer Postgres)
    Episodic dated events: what happened, and when.
    Profile Facts  what is durably true

Episodic và profile nằm trong cùng Postgres với short-term, dùng chung một pool (`db.open_pool`).
"""

from openai import OpenAI
from psycopg_pool import AsyncConnectionPool

from core.memory.episodic.store import EpisodeStore
from core.memory.profile.store import ProfileStore


class Memory:
    def __init__(self, pool: AsyncConnectionPool, client: OpenAI | None = None):
        self.pool = pool
        self.client = client  # cho consolidation bằng LLM, chưa dùng
        self.profile = ProfileStore(pool)
        self.episodes = EpisodeStore(pool)
