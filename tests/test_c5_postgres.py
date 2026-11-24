"""PostgreSQL C5 isolation, migration and retention safety on a disposable database."""
import hashlib
import sqlite3
import os
import uuid
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from dataclasses import asdict
from datetime import datetime, timedelta, timezone

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from core.backoffice.improve import C5Pipeline, CallIdentity, _digest
from core.backoffice.improve.knowledge_gap import propose
from core.backoffice.improve.migrate_sqlite import migrate
from core.backoffice.improve.purge import purge
from core.backoffice.improve.store import Store, mutation_lock
from core.memory.consolidate import ConsolidateResult


def identity():
    return CallIdentity('cli','','','','','synthetic')


async def test_writer_connection_loss_cannot_write():
    pipeline = await C5Pipeline.open(synthetic_authorized=True)
    call = identity()
    await pipeline.start(call)
    with pytest.raises(RuntimeError):
        await C5Pipeline.open(synthetic_authorized=True)
    await pipeline._writer.close()
    with pytest.raises(RuntimeError):
        await pipeline.mark_changed(call)
    other = await C5Pipeline.open(synthetic_authorized=True)
    try:
        assert (await other.status(call))['revision'] == 1
    finally:
        await other.close()
        await pipeline.close()


@pytest.mark.parametrize("same_values", [False, True])
async def test_candidate_collision_never_links_other_gap(same_values):
    p = await C5Pipeline.open(synthetic_authorized=True)
    try:
        call = identity()
        await p.start(call)
        question = 'Thiết bị giả lập có bộ lọc không?'
        ref = p._ref(call)
        cid = str(int(_digest([ref,1,' '.join(question.casefold().split())]),16) % (10**30)).zfill(30)
        session_ref = _digest(asdict(call)) if same_values else 'a'*64
        scenario_ref = _digest([call.source,call.execution_id,call.config,call.scenario]) if same_values else 'b'*64
        original_question = question if same_values else 'Câu hỏi khác'
        artifact={'calls':[{'session_ref':session_ref,'scenario_ref':scenario_ref}]}
        await propose(p.store,artifact,cid,session_ref,original_question)
        result=await p.finish(call,[HumanMessage(question),AIMessage('Em chưa rõ.')],
            ConsolidateResult(open_questions_status='valid',open_questions=[question],uncertain_cases=[]))
        assert result['status']=='failed' and result['reason']=='processing_error'
        async with p.store.connection() as conn:
            row=await (await conn.execute('SELECT question FROM gaps WHERE id=%s',(cid,))).fetchone()
            assert row['question']==original_question
    finally:
        await p.close()


async def test_purge_respects_privacy_tombstone_and_excludes_active_writers():
    p=await C5Pipeline.open(synthetic_authorized=True)
    call=identity()
    await p.start(call)
    deleted=AIMessage('',tool_calls=[{'name':'privacy__delete_data','args':{},'id':'delete'}])
    assert (await p.finish(call,[deleted]))['status']=='restricted'
    ref=p._ref(call)
    with pytest.raises(ValueError):
        await purge(p.store,call_ref=ref,apply=True)
    await p.close()
    store=Store(synthetic_authorized=True)
    await store.open()
    try:
        with pytest.raises(ValueError):
            await purge(store,call_ref=ref,apply=True)
        result=await purge(store,datetime.now(timezone.utc)+timedelta(seconds=1),apply=False)
        assert not result['calls']
    except ValueError as exc:
        assert 'Cutoff' in str(exc)
    finally:
        await store.close()
    p=await C5Pipeline.open(synthetic_authorized=True)
    try:
        await p.start(call)
        assert (await p.status(call))['status']=='restricted'
    finally:
        await p.close()


async def test_explicit_retention_deletes_cross_references_but_retires_ids():
    p=await C5Pipeline.open(synthetic_authorized=True)
    call=identity()
    try:
        await p.start(call)
        result=await p.finish(call,[HumanMessage('Thiết bị có lọc không?'),AIMessage('Em chưa rõ.')],
            ConsolidateResult(open_questions_status='valid',open_questions=['Thiết bị có lọc không?'],uncertain_cases=[]))
        cid=result['candidates'][0]
        async with p.store.connection() as conn:
            await conn.execute("INSERT INTO c5_answer_observations VALUES ('obs',%s,'hash')",(cid,))
        ref=p._ref(call)
    finally:
        await p.close()
    store=Store(synthetic_authorized=True)
    await store.open()
    try:
        preview=await purge(store,call_ref=ref)
        assert preview['calls']==1 and preview['candidates']>=1
        await purge(store,call_ref=ref,apply=True)
        async with store.connection() as conn:
            assert not await (await conn.execute('SELECT 1 FROM c5_calls WHERE call_ref=%s',(ref,))).fetchone()
            assert not await (await conn.execute("SELECT 1 FROM c5_answer_observations WHERE observation_id='obs'")).fetchone()
            assert await (await conn.execute('SELECT 1 FROM c5_retired_ids WHERE id=%s',(cid,))).fetchone()
        artifact={'calls':[{'session_ref':'a'*64,'scenario_ref':'b'*64}]}
        with pytest.raises(ValueError,match='retired'):
            await propose(store,artifact,cid,'a'*64,'Khác')
    finally:
        await store.close()


async def test_import_sqlite_is_readonly_atomic_and_refuses_concurrent_mutation(tmp_path):
    path=tmp_path/'legacy.sqlite'
    with sqlite3.connect(path) as source:
        source.execute('CREATE TABLE gaps (id TEXT PRIMARY KEY,scenario_ref TEXT NOT NULL,session_ref TEXT NOT NULL,question TEXT NOT NULL,category TEXT,rationale TEXT,reviewer TEXT,answer TEXT,source TEXT,approved INTEGER NOT NULL DEFAULT 0)')
        source.execute("INSERT INTO gaps VALUES ('G1',?,?,?,NULL,NULL,NULL,NULL,NULL,0)",('a'*64,'b'*64,'Câu hỏi giả lập?'))
    before=hashlib.sha256(path.read_bytes()).hexdigest()
    store=Store(synthetic_authorized=True)
    await store.open(initialize=True)
    try:
        async with store.connection() as conn, conn.transaction():
            await mutation_lock(conn,store.schema)
            with pytest.raises(ValueError,match='mutation'):
                await migrate(path,store)
        counts=await migrate(path,store)
        assert counts['gaps']==1
        with pytest.raises(ValueError,match='empty'):
            await migrate(path,store)
        async with store.connection() as conn:
            assert (await (await conn.execute("SELECT question FROM gaps WHERE id='G1'")).fetchone())['question']=='Câu hỏi giả lập?'
    finally:
        await store.close()
    assert hashlib.sha256(path.read_bytes()).hexdigest()==before


async def test_import_preserves_revisions_occurrences_reviews_and_observations(tmp_path):
    path = tmp_path / "legacy-full.sqlite"
    with sqlite3.connect(path) as source:
        source.executescript("""
        CREATE TABLE gaps (id TEXT PRIMARY KEY,scenario_ref TEXT NOT NULL,session_ref TEXT NOT NULL,question TEXT NOT NULL,category TEXT,rationale TEXT,reviewer TEXT,answer TEXT,source TEXT,approved INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE c5_calls (call_ref TEXT PRIMARY KEY,source TEXT NOT NULL,execution_id TEXT NOT NULL,config TEXT NOT NULL,scenario TEXT NOT NULL,call TEXT NOT NULL,session TEXT NOT NULL,run_id TEXT NOT NULL,revision INTEGER NOT NULL,status TEXT NOT NULL,reason TEXT,started_at TEXT NOT NULL,updated_at TEXT NOT NULL);
        CREATE TABLE c5_revisions (call_ref TEXT NOT NULL,revision INTEGER NOT NULL,status TEXT NOT NULL,reason TEXT,consolidate_status TEXT,extraction_source TEXT,message_fingerprint TEXT,updated_at TEXT NOT NULL,PRIMARY KEY(call_ref,revision));
        CREATE TABLE c5_candidates (id TEXT PRIMARY KEY,call_ref TEXT NOT NULL,revision INTEGER NOT NULL,question_status TEXT NOT NULL,question_missing_reason TEXT);
        CREATE TABLE c5_occurrences (candidate_id TEXT NOT NULL,source_id TEXT NOT NULL,source_type TEXT NOT NULL,turn INTEGER,question_status TEXT NOT NULL,answer_turn INTEGER,evidence TEXT,PRIMARY KEY(candidate_id,source_id));
        CREATE TABLE c5_answer_observations (observation_id TEXT PRIMARY KEY,case_id TEXT NOT NULL,observation_sha256 TEXT NOT NULL);
        INSERT INTO gaps VALUES ('G1','scenario','session','Câu giả lập?','knowledge_gap','Lý do','fixture','Đáp án','Nguồn',1);
        INSERT INTO c5_calls VALUES ('ref','cli','','','','','session','',2,'completed',NULL,'2026-01-01 00:00:00','2026-01-02 00:00:00');
        INSERT INTO c5_revisions VALUES ('ref',1,'completed',NULL,'valid','consolidate','fingerprint1','2026-01-01 00:00:00');
        INSERT INTO c5_revisions VALUES ('ref',2,'completed',NULL,'skipped','independent','fingerprint2','2026-01-02 00:00:00');
        INSERT INTO c5_candidates VALUES ('G1','ref',1,'unknown',NULL);
        INSERT INTO c5_occurrences VALUES ('G1','agent_uncertainty:1','agent_uncertainty',1,'unknown',NULL,'Chưa rõ');
        INSERT INTO c5_answer_observations VALUES ('obs','G1','hash');
        """)
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    store = Store(synthetic_authorized=True)
    await store.open(initialize=True)
    try:
        counts = await migrate(path,store)
        assert counts == {'gaps':1,'c5_calls':1,'c5_revisions':2,'c5_candidates':1,'c5_occurrences':1,'c5_answer_observations':1}
        async with store.connection() as conn:
            row = await (await conn.execute("SELECT g.reviewer,g.answer,c.revision,o.evidence,a.observation_sha256 FROM gaps g JOIN c5_candidates c ON c.id=g.id JOIN c5_occurrences o ON o.candidate_id=c.id JOIN c5_answer_observations a ON a.case_id=g.id")).fetchone()
            assert row == {'reviewer':'fixture','answer':'Đáp án','revision':1,'evidence':'Chưa rõ','observation_sha256':'hash'}
    finally:
        await store.close()
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


@pytest.mark.parametrize("restricted_table", ["c5_calls", "c5_revisions"])
async def test_import_refuses_restricted_legacy_history_without_modifying_source(tmp_path, restricted_table):
    path = tmp_path / "restricted.sqlite"
    with sqlite3.connect(path) as source:
        source.executescript("""
            CREATE TABLE gaps(id TEXT PRIMARY KEY);
            CREATE TABLE c5_calls(status TEXT, session TEXT);
            CREATE TABLE c5_revisions(status TEXT, message_fingerprint TEXT);
            CREATE TABLE c5_candidates(id TEXT);
            CREATE TABLE c5_occurrences(candidate_id TEXT);
            INSERT INTO c5_calls VALUES ('completed','synthetic identity');
            INSERT INTO c5_revisions VALUES ('completed','synthetic fingerprint');
        """)
        source.execute("UPDATE " + restricted_table + " SET status='restricted'")
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    store = Store(synthetic_authorized=True)
    await store.open(initialize=True)
    try:
        with pytest.raises(ValueError, match="Restricted SQLite history"):
            await migrate(path,store)
        async with store.connection() as conn:
            assert not await (await conn.execute("SELECT 1 FROM c5_calls")).fetchone()
    finally:
        await store.close()
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


async def test_import_refuses_orphan_observation_without_modifying_source(tmp_path):
    path = tmp_path / "orphan.sqlite"
    with sqlite3.connect(path) as source:
        source.executescript("""
            CREATE TABLE gaps(id TEXT PRIMARY KEY);
            CREATE TABLE c5_answer_observations(observation_id TEXT,case_id TEXT);
            INSERT INTO c5_answer_observations VALUES ('obs','missing');
        """)
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    store = Store(synthetic_authorized=True)
    await store.open(initialize=True)
    try:
        with pytest.raises(ValueError, match="Orphan SQLite observations"):
            await migrate(path,store)
        async with store.connection() as conn:
            assert not await (await conn.execute("SELECT 1 FROM c5_answer_observations")).fetchone()
    finally:
        await store.close()
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


async def test_store_rejects_shared_schema_and_foreign_relations():
    for name in ("public", "memory", "pg_catalog"):
        with pytest.raises(ValueError, match="schema"):
            Store(schema=name, synthetic_authorized=True)
    schema = os.environ["C5_POSTGRES_SCHEMA"]
    async with await psycopg.AsyncConnection.connect(os.environ["C5_TEST_POSTGRES_URI"],autocommit=True) as conn:
        await conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        await conn.execute(sql.SQL("CREATE TABLE {}.memory (id int)").format(sql.Identifier(schema)))
    store = Store(synthetic_authorized=True)
    with pytest.raises(ValueError, match="non-C5 relations"):
        await store.open(initialize=True)


async def test_postgres_readonly_role_cannot_mutate():
    store = Store(synthetic_authorized=True)
    await store.open(initialize=True)
    role, password = "c5ro_" + uuid.uuid4().hex, uuid.uuid4().hex
    admin = await psycopg.AsyncConnection.connect(os.environ["C5_TEST_POSTGRES_URI"],autocommit=True)
    created = False
    try:
        await admin.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(role), sql.Literal(password)))
        created = True
        await admin.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(sql.Identifier(store.schema),sql.Identifier(role)))
        await admin.execute(sql.SQL("GRANT SELECT ON {}.c5_calls TO {}").format(sql.Identifier(store.schema),sql.Identifier(role)))
        conn = await psycopg.AsyncConnection.connect(make_conninfo(os.environ["C5_TEST_POSTGRES_URI"],user=role,password=password),autocommit=True)
        try:
            await conn.execute(sql.SQL("SELECT * FROM {}.c5_calls").format(sql.Identifier(store.schema)))
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                await conn.execute(sql.SQL("DELETE FROM {}.c5_calls").format(sql.Identifier(store.schema)))
        finally:
            await conn.close()
    finally:
        if created:
            await admin.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))
            await admin.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))
        await admin.close()
        await store.close()
