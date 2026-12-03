"""Versioned, transactional lesson library for the sales coaching workflow."""
from __future__ import annotations

import copy
import hashlib
from uuid import uuid4
from datetime import datetime, timezone

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from core.memory.config import MemoryConfig

GROUPS = {
    "needs": "Nhu cầu và chọn sản phẩm",
    "trust": "Giá và sự tin tưởng",
    "decision": "Quyết định và chốt đơn",
    "care": "Chăm sóc và chuyển tiếp",
}
TOPIC_GROUP = {"dat_qua": "trust", "so_gia": "trust", "khong_tin": "trust",
               "can_hoi_nguoi_nha": "decision", "chua_can": "decision",
               "needs": "needs", "care": "care"}


def now():
    return datetime.now(timezone.utc).isoformat()


class LessonLibrary:
    def connect(self):
        return psycopg.connect(MemoryConfig().postgres_uri, row_factory=dict_row, connect_timeout=5)

    def initialize(self, legacy):
        with self.connect() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS public.sales_lessons (id TEXT PRIMARY KEY, document JSONB NOT NULL)")
            conn.execute("CREATE TABLE IF NOT EXISTS public.sales_lesson_meta (id TEXT PRIMARY KEY, value JSONB NOT NULL)")
            conn.execute("SELECT pg_advisory_xact_lock(78203391)")
            self.recover_stale(conn)
            conn.execute("INSERT INTO public.sales_lesson_meta VALUES ('rounds',%s) ON CONFLICT DO NOTHING", (Jsonb(legacy.get("rounds", [])),))
            if conn.execute("SELECT id FROM public.sales_lesson_meta WHERE id='imported'").fetchone():
                return
            for old in legacy.get("lessons", []):
                row = copy.deepcopy(old)
                row.update(version=1, revision=1, group=TOPIC_GROUP.get(row.get("objection"), "needs"),
                           history=[], trials=[], versions=[], evidence=[{"call": row.get("call"),
                           "turn": row.get("turn"), "quote": row.get("quote", "")}])
                # Legacy active rows need a reviewed experiment before activation in this library.
                if row.get("status") == "active":
                    row["status"] = "approved"
                conn.execute("INSERT INTO public.sales_lessons VALUES (%s,%s) ON CONFLICT DO NOTHING", (row["id"], Jsonb(row)))
            conn.execute("INSERT INTO public.sales_lesson_meta VALUES ('imported',%s)", (Jsonb({"at": now()}),))

    def recover_stale(self, conn):
        for item in conn.execute("SELECT id, document FROM public.sales_lessons WHERE document->>'status'='testing' AND COALESCE(document->>'trial_started_at','1970-01-01')::timestamptz < now() - interval '6 minutes' FOR UPDATE").fetchall():
            doc = item["document"]
            doc.update(status="approved", trial_error="Tiến trình chạy thử bị gián đoạn. Hãy chạy lại.", revision=doc["revision"] + 1)
            conn.execute("UPDATE public.sales_lessons SET document=%s WHERE id=%s", (Jsonb(doc), item["id"]))

    def rounds(self):
        with self.connect() as conn:
            row = conn.execute("SELECT value FROM public.sales_lesson_meta WHERE id='rounds'").fetchone()
            return row["value"] if row else []

    def list(self):
        with self.connect() as conn:
            self.recover_stale(conn)
            return [r["document"] for r in conn.execute("SELECT document FROM public.sales_lessons ORDER BY id")]

    def mutate(self, id, revision, action, reviewer, update=None):
        with self.connect() as conn:
            record = conn.execute("SELECT document FROM public.sales_lessons WHERE id=%s FOR UPDATE", (id,)).fetchone()
            if not record:
                raise KeyError(id)
            row = record["document"]
            if row["revision"] != revision:
                raise ValueError("Bài học đã thay đổi. Hãy tải lại trước khi lưu.")
            previous = copy.deepcopy(row)
            update(row)
            row["revision"] += 1
            row["history"].append({"at": now(), "action": action, "reviewer": reviewer, "version": row["version"]})
            if action == "edit":
                row["versions"].append({k: previous.get(k) for k in ("version", "lesson", "avoid", "objection", "status")})
            conn.execute("UPDATE public.sales_lessons SET document=%s WHERE id=%s", (Jsonb(row), id))
            return row

    def add(self, rows):
        with self.connect() as conn:
            for row in rows:
                row.update(version=1, revision=1, group=TOPIC_GROUP.get(row.get("objection"), "needs"),
                           history=[], trials=[], versions=[], evidence=[{"call": row["call"], "turn": row["turn"], "quote": row["quote"]}])
                conn.execute("SELECT pg_advisory_xact_lock(78203392)")
                existing = conn.execute("SELECT document FROM public.sales_lessons WHERE document->>'lesson'=%s AND document->>'objection'=%s AND COALESCE(document->>'quality_version','')=%s FOR UPDATE", (row["lesson"], row["objection"], str(row.get("quality_version") or ""))).fetchone()
                if existing:
                    old = existing["document"]
                    if row["evidence"][0] not in old["evidence"]:
                        old["evidence"].extend(row["evidence"])
                        old["revision"] += 1
                        conn.execute("UPDATE public.sales_lessons SET document=%s WHERE id=%s", (Jsonb(old), old["id"]))
                else:
                    if conn.execute("SELECT id FROM public.sales_lessons WHERE id=%s", (row["id"],)).fetchone():
                        row["id"] = "L-" + uuid4().hex[:12]
                    conn.execute("INSERT INTO public.sales_lessons VALUES (%s,%s) ON CONFLICT DO NOTHING", (row["id"], Jsonb(row)))


def fingerprint(row):
    return hashlib.sha256((row["lesson"] + str(row.get("avoid")) + row["objection"]).encode()).hexdigest()
