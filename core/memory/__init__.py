""" Memory layer with 3 layer 

    Working short-term memory (state) 
    Episodic dated events: what happened, and when.
    Profile Facts  what is durably true
"""

import sqlite3

from openai import OpenAI

from core.memory.episodic.store import EpisodeStore
from core.memory.profile.store import ProfileStore


class Memory:
    def __init__(self, conn: sqlite3.Connection, client: OpenAI):
        self.conn = conn
        self.client = client
        self.profile = ProfileStore(conn)
        self.episodes = EpisodeStore(conn)
