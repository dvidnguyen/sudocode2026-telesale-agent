"""Persist the existing C5 working tree as one coherent, versioned JSON object."""

import json
import os
from pathlib import Path

from adapters.factory import storage
from adapters.storage.filesystem import Filesystem
from config.providers import provider

KEY = "published.json"
FOLDERS = {"knowledge/approved": ".md", "eval/testsets/knowledge_regression": ".json"}


class Documents:
    def __init__(self, root, store):
        self.root = Path(root)
        self.store = store
        self.revision = None

    def files(self):
        return {
            p.relative_to(self.root).as_posix(): p.read_text(encoding="utf-8")
            for folder, ext in FOLDERS.items()
            for p in (self.root / folder).glob("*" + ext)
        }

    def restore(self):
        try:
            revision = self.store.read_bytes(KEY)
        except FileNotFoundError:
            return False
        data = json.loads(revision)
        if data["schema"] != 1 or not isinstance(data["files"], dict):
            raise ValueError("Unknown document schema")
        files = data["files"]
        tree = Filesystem(self.root)
        for key, text in files.items():
            tree.path(key)
            path = Path(key)
            if FOLDERS.get(path.parent.as_posix()) != path.suffix or not isinstance(text, str):
                raise ValueError("Unexpected document")
        for key, text in files.items():
            tree.write_bytes(key, text.encode())
        for key in self.files().keys() - files.keys():
            tree.delete(key)
        self.revision = revision
        return True

    def save(self):
        data = json.dumps(
            {"schema": 1, "files": self.files()}, ensure_ascii=False, sort_keys=True
        ).encode()
        self.store.compare_and_swap(KEY, self.revision, data)
        self.revision = data


def open_documents():
    if provider("DOCUMENT_STORAGE_PROVIDER") == "filesystem" and not os.getenv(
        "DOCUMENT_STORAGE_PATH"
    ):
        return None  # retain the original working tree in development
    from core.knowledge.sparse_colbert.impl.ingest import PROJECT_ROOT, ingest_chunks
    from core.knowledge.chunk_meta.chunks import load_chunks

    documents = Documents(PROJECT_ROOT, storage("DOCUMENT"))
    if documents.restore():
        ingest_chunks(write_report=False)
        load_chunks.cache_clear()
    return documents
