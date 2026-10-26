"""Profile / semantic memory: durable facts"""

from __future__ import annotations

import sqlite3


class ProfileStore:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
