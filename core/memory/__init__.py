"""Long-term memory: what is remembered about a customer across calls.

- Profile (`profile/`): durable facts; a new value supersedes the old one; TTL per key.
- Episodic (`episodic/`): one row per call plus dated events (what happened, when).

Short-term (per-call state) is the LangGraph checkpointer (`CallState` in `core/loop`).
`connect.py`: `open_db()` opens both layers on one Postgres pool.
"""

from psycopg_pool import AsyncConnectionPool

from core.memory.episodic.store import EpisodeStore
from core.memory.profile.store import ProfileStore


class LongTermMemory:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool
        self.profile = ProfileStore(pool)
        self.episodes = EpisodeStore(pool)
