"""Episodic memory: mỗi cuộc gọi một dòng tóm tắt, bảng episodes."""

from __future__ import annotations

import sqlite3


class EpisodeStore:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

