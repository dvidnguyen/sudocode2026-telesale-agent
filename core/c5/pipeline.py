"""Transactional PostgreSQL implementation of the synthetic C5 ledger."""
from __future__ import annotations

import asyncio
import json
from dataclasses import asdict
from contextlib import asynccontextmanager

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from core.c5 import CallIdentity, _conversation, _digest, _field, _handoffs, _observed, _questions, _turns, _uncertain_cases
from core.c5.knowledge_gap import _text
from core.c5.store import Store, lock_gap_id
from core.loop.pii import hide
from core.loop.prompts import CLOSING_CUE
from core.memory.consolidate import message_fingerprint


class C5Pipeline:
    """One writer process; concurrent calls use independent transactions."""

    def __init__(self, store, writer):
        self.store = store
        self._writer = writer
        self._lock = asyncio.Lock()

    @classmethod
    async def open(cls, uri=None, *, schema=None, synthetic_authorized=False):
        store = Store(uri, schema=schema, synthetic_authorized=synthetic_authorized)
        await store.open(initialize=True)
        writer = None
        try:
            writer = await psycopg.AsyncConnection.connect(store.uri, autocommit=True, row_factory=dict_row)
            row = await (await writer.execute("SELECT pg_try_advisory_lock(hashtextextended(%s, 0)) AS acquired", ("c5-writer:" + store.schema,))).fetchone()
            if not row["acquired"]:
                raise RuntimeError("A C5 writer is already running")
            await writer.execute(sql.SQL("SET search_path TO {}, pg_catalog").format(sql.Identifier(store.schema)))
            async with writer.transaction():
                await writer.execute("UPDATE c5_revisions SET status='pending', reason='interrupted', updated_at=CURRENT_TIMESTAMP WHERE status='processing'")
                await writer.execute("UPDATE c5_calls SET status='pending', reason='interrupted', updated_at=CURRENT_TIMESTAMP WHERE status='processing'")
            return cls(store, writer)
        except BaseException:
            if writer is not None:
                await writer.close()
            await store.close()
            raise

    async def close(self):
        async with self._lock:
            await self._writer.close()
        await self.store.close()

    @asynccontextmanager
    async def connection(self):
        async with self._lock:
            if self._writer.closed:
                raise RuntimeError("C5 writer connection is closed")
            yield self._writer

    @staticmethod
    def _ref(identity):
        if not isinstance(identity, CallIdentity):
            raise TypeError("identity must be a CallIdentity")
        return _digest(asdict(identity))

    async def start(self, identity):
        ref = self._ref(identity)
        async with self.connection() as conn, conn.transaction():
            await conn.execute("""INSERT INTO c5_calls
                (call_ref,source,execution_id,config,scenario,call,session,run_id,revision,status)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,1,'pending') ON CONFLICT DO NOTHING""", (ref, *asdict(identity).values()))
            await conn.execute("INSERT INTO c5_revisions (call_ref,revision,status) VALUES (%s,1,'pending') ON CONFLICT DO NOTHING", (ref,))
            row = await (await conn.execute("SELECT revision FROM c5_calls WHERE call_ref=%s", (ref,))).fetchone()
            return row["revision"]

    async def _state(self, conn, ref, *, lock=False):
        suffix = " FOR UPDATE OF k" if lock else ""
        row = await (await conn.execute("""SELECT k.revision,k.status,k.reason,r.consolidate_status,r.extraction_source
            FROM c5_calls k JOIN c5_revisions r ON r.call_ref=k.call_ref AND r.revision=k.revision
            WHERE k.call_ref=%s""" + suffix, (ref,))).fetchone()
        if row is None:
            raise ValueError("Call has not started")
        rows = await (await conn.execute("SELECT id FROM c5_candidates WHERE call_ref=%s AND revision=%s ORDER BY id", (ref, row["revision"]))).fetchall()
        return {**row, "candidates": [r["id"] for r in rows]}

    async def status(self, identity):
        async with self.connection() as conn:
            return await self._state(conn, self._ref(identity))

    async def _mark_changed(self, conn, ref, state):
        revision, status = state["revision"], state["status"]
        if status == "restricted":
            return revision
        if status == "processing":
            await conn.execute("UPDATE c5_revisions SET status='failed',reason='superseded',updated_at=CURRENT_TIMESTAMP WHERE call_ref=%s AND revision=%s", (ref, revision))
        row = await (await conn.execute("SELECT message_fingerprint FROM c5_revisions WHERE call_ref=%s AND revision=%s", (ref, revision))).fetchone()
        if status != "pending" or row["message_fingerprint"] is not None:
            revision += 1
            await conn.execute("INSERT INTO c5_revisions (call_ref,revision,status) VALUES (%s,%s,'pending')", (ref, revision))
            await conn.execute("UPDATE c5_calls SET revision=%s,status='pending',reason=NULL,updated_at=CURRENT_TIMESTAMP WHERE call_ref=%s", (revision, ref))
        return revision

    async def mark_changed(self, identity):
        ref = self._ref(identity)
        async with self.connection() as conn, conn.transaction():
            return await self._mark_changed(conn, ref, await self._state(conn, ref, lock=True))

    async def candidates(self, identity, revision=None):
        ref = self._ref(identity)
        async with self.connection() as conn, conn.transaction():
            await conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            if revision is None:
                revision = (await self._state(conn, ref))["revision"]
            rows = await (await conn.execute("""SELECT g.*,c.revision,c.question_status,c.question_missing_reason
                FROM c5_candidates c JOIN gaps g ON g.id=c.id WHERE c.call_ref=%s AND c.revision=%s ORDER BY c.id""", (ref,revision))).fetchall()
            for row in rows:
                if row["question_missing_reason"]:
                    row["question"] = None
                row["occurrences"] = await (await conn.execute("SELECT source_id,source_type,turn,question_status,answer_turn,evidence FROM c5_occurrences WHERE candidate_id=%s ORDER BY source_id", (row["id"],))).fetchall()
            return rows

    async def _set_status(self, conn, ref, revision, status, reason):
        await conn.execute("UPDATE c5_calls SET status=%s,reason=%s,updated_at=CURRENT_TIMESTAMP WHERE call_ref=%s AND revision=%s", (status,reason,ref,revision))
        await conn.execute("UPDATE c5_revisions SET status=%s,reason=%s,updated_at=CURRENT_TIMESTAMP WHERE call_ref=%s AND revision=%s", (status,reason,ref,revision))

    async def finish(self, identity, messages, consolidate_result=None, model=None, handoff_signals=None, *, interrupted=False):
        ref = self._ref(identity)
        messages = messages or []
        deletion = bool(_field(consolidate_result, "deleted")) or any(
            isinstance(m, AIMessage) and any(c.get("name") == "privacy__delete_data" for c in m.tool_calls) for m in messages)
        fingerprint = message_fingerprint(messages)
        async with self.connection() as conn, conn.transaction():
            state = await self._state(conn, ref, lock=True)
            if deletion:
                ids = [r["id"] for r in await (await conn.execute(
                    "SELECT id FROM c5_candidates WHERE call_ref=%s", (ref,))).fetchall()]
                for case_id in sorted(ids):
                    await lock_gap_id(conn, case_id)
                    await conn.execute("INSERT INTO c5_retired_ids (id) VALUES (%s) ON CONFLICT DO NOTHING", (case_id,))
                await conn.execute("DELETE FROM c5_candidates WHERE call_ref=%s", (ref,))
                await conn.execute("DELETE FROM gaps WHERE id = ANY(%s)", (ids,))
                await conn.execute("UPDATE c5_calls SET source='',execution_id='',config='',scenario='',call='',session='',run_id='' WHERE call_ref=%s", (ref,))
                await conn.execute("UPDATE c5_revisions SET status='restricted',reason='privacy_request',message_fingerprint=NULL,updated_at=CURRENT_TIMESTAMP WHERE call_ref=%s", (ref,))
                await self._set_status(conn, ref, state["revision"], "restricted", "privacy_request")
                return await self._state(conn, ref)
            if state["status"] == "restricted":
                return state
            row = await (await conn.execute("SELECT message_fingerprint FROM c5_revisions WHERE call_ref=%s AND status='completed' ORDER BY revision DESC LIMIT 1", (ref,))).fetchone()
            previous = row["message_fingerprint"] if row else None
            row = await (await conn.execute("SELECT message_fingerprint FROM c5_revisions WHERE call_ref=%s AND revision=%s", (ref,state["revision"]))).fetchone()
            current = row["message_fingerprint"]
            if state["status"] == "processing" and current == fingerprint:
                return state
            if interrupted and state["reason"] == "interrupted" and current == fingerprint:
                return state
            changed = current != fingerprint if current is not None else previous is not None and previous != fingerprint
            if changed and (state["status"] != "pending" or current is not None and current != fingerprint):
                await self._mark_changed(conn, ref, state)
                state = await self._state(conn, ref)
            elif state["status"] in ("completed", "processing"):
                return state
            revision = state["revision"]
            consolidate_status = _field(consolidate_result, "open_questions_status")
            if consolidate_status not in ("valid", "missing", "invalid", "error", "skipped"):
                consolidate_status = "missing"
            questions = _questions(_field(consolidate_result, "open_questions")) if consolidate_status == "valid" else None
            if consolidate_status == "valid" and questions is None:
                consolidate_status = "invalid"
            result_fingerprint = _field(consolidate_result, "message_fingerprint")
            if (result_fingerprint is not None and result_fingerprint != fingerprint) or (changed and not result_fingerprint):
                questions = None
            await self._set_status(conn, ref, revision, "processing", None)
            await conn.execute("UPDATE c5_revisions SET consolidate_status=%s,extraction_source=NULL,message_fingerprint=%s WHERE call_ref=%s AND revision=%s", (consolidate_status,fingerprint,ref,revision))
        try:
            signals = _handoffs(messages, handoff_signals) + _observed(messages)
            async with self.connection() as conn:
                rows = await (await conn.execute("""SELECT c.id,g.question,c.question_missing_reason FROM c5_candidates c
                    JOIN gaps g ON g.id=c.id WHERE c.call_ref=%s AND c.revision=(
                    SELECT MAX(revision) FROM c5_candidates WHERE call_ref=%s AND revision<%s)""", (ref,ref,revision))).fetchall()
                for row in rows:
                    missing = row["question_missing_reason"]
                    previous = await (await conn.execute("""SELECT turn,evidence FROM c5_occurrences
                        WHERE candidate_id=%s AND evidence IS NOT NULL ORDER BY source_id LIMIT 1""", (row["id"],))).fetchone()
                    if missing and previous and any(s[2] is None and s[1] == previous["turn"] and s[5] == previous["evidence"] for s in signals):
                        continue
                    signals.append((f"previous:{row['id']}" + (f":{missing}" if missing else ""),
                        previous["turn"] if missing and previous else None,
                        None if missing else row["question"], "unknown", None,
                        previous["evidence"] if missing and previous else None))
            if questions is not None:
                signals.extend((f"consolidate:{i}",None,q,"unresolved",None,None) for i,q in enumerate(questions))
            status, reason, origin = "completed", None, None
            conversation, agent_turns = _conversation(messages)
            uncertain_turns = {turn for _,turn,_,_,_,_ in _observed(messages)}
            if not conversation or not agent_turns or not any(
                    customer and customer.strip() and customer != CLOSING_CUE for _,customer,_ in _turns(messages)):
                status, reason = "insufficient_data", "missing_conversation"
            elif questions is not None:
                cases = _uncertain_cases(_field(consolidate_result, "uncertain_cases"), agent_turns, uncertain_turns)
                origin = "consolidate" if cases is not None else "consolidate_partial"
                if cases is None:
                    reason = "uncertainty_not_available"
                else:
                    signals.extend((f"consolidate_case:{i}",turn,q,"answered" if answered is not None else "unknown",answered,None)
                                   for i,(turn,q,answered) in enumerate(cases))
            else:
                origin = "independent"
                try:
                    if model is None:
                        from core.loop.llm import build_model
                        model = build_model()
                    reply = await model.ainvoke([SystemMessage(
                        "Inspect this synthetic sales call. Return only JSON: "
                        '{"uncertain_cases":[{"question":"customer question or issue","turn":1,"answered_later_turn":null}]}. '
                        "Raise every case where the agent lacks information, cannot confirm, will check later, "
                        "or otherwise expresses uncertainty, including cases answered later. "
                        "Use the numbered turn where the agent was uncertain. Set answered_later_turn to a "
                        "later agent turn only when that turn provides the substantive answer; otherwise null. "
                        "Do not infer an answer from a promise to check or a handoff. "
                        "Return an empty array only if there are no uncertainty cases."),
                        HumanMessage(hide(conversation))])
                    data = json.loads(reply.text)
                    cases = _uncertain_cases(data.get("uncertain_cases"),agent_turns,uncertain_turns) if isinstance(data,dict) else None
                    if cases is None:
                        status,reason = "failed","invalid_extraction"
                    else:
                        signals.extend((f"independent:{i}",turn,q,"answered" if answered is not None else "unknown",answered,None)
                                       for i,(turn,q,answered) in enumerate(cases))
                except Exception:
                    status,reason = "failed","extraction_error"
            if interrupted and status == "completed":
                status,reason = "pending","interrupted"
            async with self.connection() as conn, conn.transaction():
                current = await self._state(conn,ref,lock=True)
                if current["revision"] != revision or current["status"] != "processing":
                    return current
                old = [r["id"] for r in await (await conn.execute(
                    "SELECT id FROM c5_candidates WHERE call_ref=%s AND revision=%s", (ref,revision))).fetchall()]
                await conn.execute("DELETE FROM c5_candidates WHERE call_ref=%s AND revision=%s", (ref,revision))
                await conn.execute("DELETE FROM gaps WHERE id = ANY(%s)", (old,))
                for source_id,turn,q,question_status,answer_turn,evidence in signals:
                    await self._candidate(conn,identity,ref,revision,source_id,turn,q,question_status,answer_turn,evidence)
                await self._aggregate(conn,ref,revision)
                await conn.execute("UPDATE c5_revisions SET extraction_source=%s WHERE call_ref=%s AND revision=%s", (origin,ref,revision))
                await self._set_status(conn,ref,revision,status,reason)
        except asyncio.CancelledError:
            async with self.connection() as conn, conn.transaction():
                current = await self._state(conn,ref,lock=True)
                if current["revision"] == revision and current["status"] == "processing":
                    await self._set_status(conn,ref,revision,"pending","interrupted")
            raise
        except Exception:
            async with self.connection() as conn, conn.transaction():
                current = await self._state(conn,ref,lock=True)
                if current["revision"] == revision and current["status"] == "processing":
                    await self._set_status(conn,ref,revision,"failed","processing_error")
        return await self.status(identity)

    async def _candidate(self,conn,identity,ref,revision,source_id,turn,question,question_status,answer_turn,evidence):
        question = _text(hide(question)) if question is not None else None
        missing = source_id.rsplit(":",1)[-1] if question is None else None
        normalized = " ".join(question.casefold().split()) if question else f"missing:{source_id}"
        case_id = str(int(_digest([ref,revision,normalized]),16) % (10 ** 30)).zfill(30)
        scenario_ref = _digest([identity.source,identity.execution_id,identity.config,identity.scenario])
        session_ref = _digest(asdict(identity))
        await lock_gap_id(conn, case_id)
        if await (await conn.execute("SELECT 1 FROM c5_retired_ids WHERE id=%s",(case_id,))).fetchone():
            raise ValueError("Candidate ID was retired")
        inserted = await (await conn.execute("INSERT INTO gaps (id,scenario_ref,session_ref,question) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id",
                                             (case_id,scenario_ref,session_ref,question or ""))).fetchone()
        if inserted is None:
            owner = await (await conn.execute("SELECT call_ref,revision FROM c5_candidates WHERE id=%s",(case_id,))).fetchone()
            if owner is None or (owner["call_ref"],owner["revision"]) != (ref,revision):
                raise ValueError("Candidate ID conflicts with an unrelated gap")
        stored = await (await conn.execute("SELECT scenario_ref,session_ref,question FROM gaps WHERE id=%s",(case_id,))).fetchone()
        if (stored["scenario_ref"],stored["session_ref"],stored["question"]) != (scenario_ref,session_ref,question or ""):
            raise ValueError("Candidate ID conflicts with another gap")
        await conn.execute("INSERT INTO c5_candidates (id,call_ref,revision,question_status,question_missing_reason) VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                           (case_id,ref,revision,question_status,missing))
        owner = await (await conn.execute("SELECT call_ref,revision FROM c5_candidates WHERE id=%s",(case_id,))).fetchone()
        if (owner["call_ref"],owner["revision"]) != (ref,revision):
            raise ValueError("Candidate ID conflicts with another call")
        await conn.execute("INSERT INTO c5_occurrences (candidate_id,source_id,source_type,turn,question_status,answer_turn,evidence) VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                           (case_id,source_id,source_id.split(':',1)[0],turn,question_status,answer_turn,evidence))

    async def _aggregate(self,conn,ref,revision):
        rows = await (await conn.execute("SELECT id FROM c5_candidates WHERE call_ref=%s AND revision=%s",(ref,revision))).fetchall()
        for row in rows:
            occurrences = await (await conn.execute("SELECT source_type,turn,question_status,answer_turn FROM c5_occurrences WHERE candidate_id=%s",(row["id"],))).fetchall()
            latest = max((o["answer_turn"] for o in occurrences if o["question_status"] == "answered" and o["answer_turn"]),default=None)
            unresolved = any(o["source_type"] == "consolidate" for o in occurrences)
            later_unknown = any(o["question_status"] == "unknown" and o["turn"] is not None and latest is not None and o["turn"] >= latest for o in occurrences)
            status = "unknown" if later_unknown or (unresolved and latest is not None) else ("unresolved" if unresolved else "answered" if latest is not None else "unknown")
            await conn.execute("UPDATE c5_candidates SET question_status=%s WHERE id=%s",(status,row["id"]))
