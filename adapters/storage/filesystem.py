import os
import tempfile
from pathlib import Path

from filelock import FileLock

from core.storage.contracts import Conflict, safe_key


class Filesystem:
    def __init__(self, root):
        self.root = Path(root).resolve()

    def path(self, key):
        target = (self.root / safe_key(key)).resolve()
        if not target.is_relative_to(self.root):
            raise ValueError("Path outside storage root")
        return target

    def read_bytes(self, key):
        return self.path(key).read_bytes()

    def write_bytes(self, key, data):
        target = self.path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f:
            tmp = Path(f.name)
        try:
            tmp.write_bytes(data)
            os.replace(tmp, target)
        finally:
            tmp.unlink(missing_ok=True)

    def exists(self, key):
        return self.path(key).is_file()

    def delete(self, key):
        self.path(key).unlink(missing_ok=True)

    def list_keys(self, prefix=""):
        return sorted(
            k
            for p in self.root.rglob("*")
            if p.is_file()
            and p.resolve().is_relative_to(self.root)
            and (k := p.relative_to(self.root).as_posix()).startswith(prefix)
            and not k.endswith(".lock")
        )

    def compare_and_swap(self, key, previous, data):
        target = self.path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        with FileLock(str(target) + ".lock", timeout=10):
            if (self.read_bytes(key) if self.exists(key) else None) != previous:
                raise Conflict(key)
            self.write_bytes(key, data)
