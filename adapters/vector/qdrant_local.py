import logging
from threading import RLock

from qdrant_client import QdrantClient

from adapters.vector.index_snapshot import Snapshots
from adapters.vector.qdrant_server import upload

log = logging.getLogger(__name__)


class LocalIndex:
    def __init__(self, store):
        self.snapshots = Snapshots(store)
        self._lock = RLock()
        self._active = None

    def revision(self):
        return self.snapshots.revision()

    def _build(self, revision):
        points, avg_len = self.snapshots.load(revision)
        client = QdrantClient(":memory:")
        if upload(client, points) != len(points):
            raise ValueError("Incomplete collection")
        return revision, client, avg_len

    def current(self):
        with self._lock:
            try:
                revision = self.revision()
                if not self._active or revision != self._active[0]:
                    self._active = self._build(revision)
            except Exception:
                if not self._active:
                    raise
                log.exception("Index refresh failed, keeping previous snapshot")
            return self._active[1:]

    def activate(self, revision, previous):
        candidate = self._build(revision)
        with self._lock:
            self.snapshots.promote(revision, previous)
            self._active = candidate
            log.info("Activated index %s", revision.decode())

    def replace(self, points, avg_len, previous):
        revision = self.snapshots.stage(points, avg_len)
        self.activate(revision, previous)
        return len(points)
