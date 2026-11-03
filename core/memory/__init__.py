"""Long-term memory: what is remembered about a customer across calls.

- Profile (`profile/`): durable facts; a new value supersedes the old one; TTL per key.
- Episodic (`episodic/`): one row per call plus dated events (what happened, when).

Short-term (per-call state) is the LangGraph checkpointer in `core/loop`; both share one Postgres pool.
"""

from openai import OpenAI
from psycopg_pool import AsyncConnectionPool

from core.memory.episodic.store import EpisodeStore
from core.memory.profile.store import ProfileStore


class LongTermMemory:
    def __init__(self, pool: AsyncConnectionPool, client: OpenAI | None = None):
        self.pool = pool
        self.client = client  # LLM client for consolidation (not used yet)
        self.profile = ProfileStore(pool)
        self.episodes = EpisodeStore(pool)
