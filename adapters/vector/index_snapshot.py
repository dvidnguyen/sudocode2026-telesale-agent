"""Immutable, portable snapshots. Only the CAS pointer is mutable."""

import hashlib
import io
import json
import re
from uuid import uuid4

import numpy as np
from qdrant_client import models

from core.knowledge.sparse_colbert.config import (
    BGE_MAX_SEQ_LENGTH,
    BGE_MODEL_NAME,
    COLLECTION_NAME,
    BM25_VECTOR_NAME as BM,
    BGE_SPARSE_VECTOR_NAME as SP,
    COLBERT_VECTOR_NAME as COL,
    DENSE_VECTOR_NAME as DEN,
)
from core.storage.contracts import ObjectStore

FORMAT = {
    "schema": 1,
    "collection": COLLECTION_NAME,
    "model": BGE_MODEL_NAME,
    "max_length": BGE_MAX_SEQ_LENGTH,
    "vectors": [BM, SP, COL, DEN],
}
POINTER = "current.json"


def _pack(**arrays):
    buf = io.BytesIO()
    if list(arrays) == ["dense"]:
        np.save(buf, arrays["dense"], allow_pickle=False)
    else:
        np.savez(buf, **arrays)
    return buf.getvalue()


def encode(points):
    yield (
        "chunks.jsonl",
        b"".join(
            json.dumps([p.id, p.payload], ensure_ascii=False).encode() + b"\n" for p in points
        ),
    )
    yield "dense.npy", _pack(dense=np.asarray([p.vector[DEN] for p in points], dtype="<f4"))
    for name, key in [("bm25", BM), ("sparse", SP), ("colbert", COL)]:
        vectors = [p.vector[key] for p in points]
        rows = vectors if key == COL else [v.values for v in vectors]
        arrays = dict(
            offsets=np.cumsum([0] + list(map(len, rows)), dtype="<i8"),
            values=np.concatenate(rows).astype("<f4"),
        )
        if key != COL:
            arrays["indices"] = np.concatenate([v.indices for v in vectors]).astype("<u4")
        yield name + ".npz", _pack(**arrays)


def decode(read, count):
    chunks = [json.loads(line) for line in read("chunks.jsonl").splitlines()]
    dense = np.load(io.BytesIO(read("dense.npy")), allow_pickle=False)
    if len(chunks) != count or len(dense) != count or count < 1:
        raise ValueError("Invalid snapshot count")
    vectors = [{DEN: row.tolist()} for row in dense]
    for name, key in [("bm25", BM), ("sparse", SP), ("colbert", COL)]:
        with np.load(io.BytesIO(read(name + ".npz")), allow_pickle=False) as data:
            offsets, values = data["offsets"], data["values"]
            indices = data["indices"] if key != COL else None
            if (
                len(offsets) != count + 1
                or offsets[0]
                or offsets[-1] != len(values)
                or np.any(np.diff(offsets) < 0)
            ):
                raise ValueError("Invalid snapshot offsets")
            for row, start, end in zip(vectors, offsets[:-1], offsets[1:], strict=True):
                block = values[start:end].tolist()
                row[key] = (
                    block
                    if key == COL
                    else models.SparseVector(indices=indices[start:end].tolist(), values=block)
                )
    return [
        models.PointStruct(id=i, vector=v, payload=p)
        for (i, p), v in zip(chunks, vectors, strict=True)
    ]


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Snapshots:
    def __init__(self, store: ObjectStore):
        self.store = store

    def revision(self):
        try:
            return self.store.read_bytes(POINTER)
        except FileNotFoundError:
            return None

    def stage(self, points, avg_len):
        version = uuid4().hex
        hashes = {}
        for name, data in encode(points):
            self.store.write_bytes(f"{version}/{name}", data)
            hashes[name] = digest(data)
        manifest = json.dumps(
            dict(FORMAT, count=len(points), avg_len=avg_len, hashes=hashes)
        ).encode()
        self.store.write_bytes(f"{version}/manifest.json", manifest)
        return json.dumps(dict(version=version, sha256=digest(manifest))).encode()

    def load(self, revision):
        if not revision:
            raise FileNotFoundError(POINTER)
        pointer = json.loads(revision)
        version = pointer["version"]
        if not re.fullmatch("[0-9a-f]{32}", version):
            raise ValueError("Invalid snapshot version")

        def checked(name, checksum):
            data = self.store.read_bytes(f"{version}/{name}")
            if digest(data) != checksum:
                raise ValueError(f"Checksum mismatch for {name}")
            return data

        manifest = json.loads(checked("manifest.json", pointer["sha256"]))
        if any(manifest.get(k) != v for k, v in FORMAT.items()) or not manifest["avg_len"] > 0:
            raise ValueError("Incompatible snapshot")
        return decode(
            lambda name: checked(name, manifest["hashes"][name]), manifest["count"]
        ), manifest["avg_len"]

    def promote(self, revision, previous):
        self.store.compare_and_swap(POINTER, previous, revision)
