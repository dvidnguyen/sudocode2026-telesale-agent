"""Seed derivation (pure), metadata table on a throwaway schema (skips without Postgres), search explanation."""

from __future__ import annotations

import uuid

import psycopg
import pytest

from config.env import load_env_file, optional_env
from core.knowledge.chunk_meta import KbStore, init_kb_schema
from core.knowledge.chunk_meta.chunks import load_chunks
from core.knowledge.chunk_meta.search import explain
from core.knowledge.chunk_meta.store import seed_meta
from core.knowledge.retriever import FakeRetriever
from core.memory.db import open_pool


def test_seed_meta_makes_the_file_name_rules_explicit():
    by = {c["chunk_id"]: c for c in load_chunks()}
    assert sum(1 for cid in by if not cid.startswith("TEAMGAP-")) == 99
    assert seed_meta(by["NB-01"])["status"] == "noi_bo"
    old = seed_meta(by["DT-OLD-01"])
    assert old["status"] == "het_hieu_luc" and old["effective_to"].isoformat() == "2026-10-01" and "changelog" in old["note"]
    assert seed_meta(by["DT-01"]) == {"status": "hieu_luc", "effective_from": __import__("datetime").date(2026, 10, 1), "effective_to": None,
                                      "rewrite_text": None, "note": None}
    assert seed_meta(by["KM-06"])["rewrite_text"].startswith("Không tự giảm giá")
    assert seed_meta(by["FAQ-01"]) == {"status": "hieu_luc", "effective_from": None, "effective_to": None, "rewrite_text": None, "note": None}


@pytest.fixture
async def pool(monkeypatch):
    load_env_file()
    uri = optional_env("HARNESS_POSTGRES_URI", "")
    if not uri:
        pytest.skip("HARNESS_POSTGRES_URI not set")
    schema = f"test_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect(uri, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError as exc:
        pytest.skip(f"cannot connect to Postgres: {exc}")
    admin.execute(f"CREATE SCHEMA {schema}")
    sep = "&" if "?" in uri else "?"
    try:
        async with open_pool(uri=f"{uri}{sep}options=-csearch_path%3D{schema}") as p:
            await init_kb_schema(p)
            yield p
    finally:
        admin.execute(f"DROP SCHEMA {schema} CASCADE")
        admin.close()


async def test_seed_then_edit(pool):
    store = KbStore(pool)
    n = await store.seed()
    assert n > 0 and await store.seed() == 0
    docs = {d["chunk_id"]: d for d in await store.docs()}
    assert sum(1 for cid in docs if not cid.startswith("TEAMGAP-")) == 99 and docs["NB-01"]["status"] == "noi_bo" and docs["FAQ-01"]["status"] == "hieu_luc" and docs["FAQ-01"]["source"] is None
    edited = await store.upsert("FAQ-01", by="an", status="an", note="trùng FAQ-02")
    assert edited["status"] == "an" and edited["source"] == "manual" and edited["updated_by"] == "an"
    with pytest.raises(ValueError):
        await store.upsert("FAQ-01", status="maybe")
    again = await store.upsert("DT-OLD-01", by="an", effective_to="2026-09-30")
    assert again["effective_to"] == "2026-09-30" and again["status"] == "het_hieu_luc"  # other fields kept


async def test_explain_marks_kept_and_dropped_candidates():
    docs = [{"chunk_id": "DT-03", "source_file": "chinh-sach-doi-tra.md", "title": "Đổi size", "text": "Lần đầu miễn phí.", "score": 6.0},
            {"chunk_id": "NB-01", "source_file": "ghi-chu-nhap-hang-NOI-BO.md", "title": "Giá nhập", "text": "AirPure X 3.100.000", "score": 5.0}]

    class Fake(FakeRetriever):  # the explanation reads the raw candidates when the retriever exposes them
        class _Impl:
            def retrieve(self, query, top_k):
                return [dict(d, maxsim_score=d["score"]) for d in docs]
        _impl = _Impl()

        async def search(self, query):
            return [docs[0]]
    out = await explain(Fake(docs), "đổi size", {"NB-01": {"status": "noi_bo"}})
    assert out["kept"] == ["DT-03"]
    assert [(c["chunk_id"], c["kept"], c["reason"]) for c in out["candidates"]] == [("DT-03", True, None), ("NB-01", False, "tài liệu nội bộ, không bao giờ đưa cho agent")]
    assert out["candidates"][1]["meta_status"] == "noi_bo"
