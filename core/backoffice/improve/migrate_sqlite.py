"""One-time read-only import of an authorized synthetic SQLite ledger into empty PostgreSQL C5 tables."""
from __future__ import annotations

import argparse
import asyncio
from contextlib import closing
import sqlite3
import sys
from pathlib import Path

from psycopg import sql
from core.backoffice.improve.store import Store

TABLES = {
    'gaps': ('id','scenario_ref','session_ref','question','category','rationale','reviewer','answer','source','approved'),
    'c5_calls': ('call_ref','source','execution_id','config','scenario','call','session','run_id','revision','status','reason','started_at','updated_at'),
    'c5_revisions': ('call_ref','revision','status','reason','consolidate_status','extraction_source','message_fingerprint','updated_at'),
    'c5_candidates': ('id','call_ref','revision','question_status','question_missing_reason'),
    'c5_occurrences': ('candidate_id','source_id','source_type','turn','question_status','answer_turn','evidence'),
    'c5_answer_observations': ('observation_id','case_id','observation_sha256'),
}
OPTIONAL = {'c5_revisions': {'consolidate_status','extraction_source','message_fingerprint'},
            'c5_candidates': {'question_missing_reason'}, 'c5_occurrences': {'answer_turn','evidence'}}


async def migrate(path, store):
    """Read a stable source snapshot; all destination rows commit together or none do."""
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)) as source:
        source.execute('PRAGMA query_only=ON')
        source.execute('BEGIN')
        names = {r[0] for r in source.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        if not names <= TABLES.keys() or 'gaps' not in names:
            raise ValueError('Unrecognized SQLite schema')
        if bool(names & {'c5_calls','c5_revisions','c5_candidates','c5_occurrences'}) and not {'c5_calls','c5_revisions','c5_candidates','c5_occurrences'} <= names:
            raise ValueError('Incomplete C5 SQLite schema')
        if 'c5_calls' in names and (
            source.execute("SELECT 1 FROM c5_calls WHERE status='restricted' LIMIT 1").fetchone()
            or source.execute("SELECT 1 FROM c5_revisions WHERE status='restricted' LIMIT 1").fetchone()
        ):
            raise ValueError('Restricted SQLite history requires operator reconciliation on an authorized copy; source is unchanged')
        if 'c5_answer_observations' in names and source.execute(
            'SELECT 1 FROM c5_answer_observations o LEFT JOIN gaps g ON g.id=o.case_id WHERE g.id IS NULL LIMIT 1'
        ).fetchone():
            raise ValueError('Orphan SQLite observations require operator reconciliation on an authorized copy; source is unchanged')
        if list(source.execute('PRAGMA foreign_key_check')):
            raise ValueError('SQLite contains inconsistent references')
        async with store.connection() as conn, conn.transaction():
            lock = await (await conn.execute('SELECT pg_try_advisory_xact_lock(hashtextextended(%s,0)) AS acquired',('c5-writer:'+store.schema,))).fetchone()
            if not lock['acquired']:
                raise ValueError('C5 writer is active')
            mutation = await (await conn.execute('SELECT pg_try_advisory_xact_lock(hashtextextended(%s,0)) AS acquired',('c5-mutation:'+store.schema,))).fetchone()
            if not mutation['acquired']:
                raise ValueError('Another C5 mutation is active')
            if await (await conn.execute('SELECT 1 FROM c5_retired_ids LIMIT 1')).fetchone():
                raise ValueError('Destination contains suppression records')
            for table in TABLES:
                row = await (await conn.execute(sql.SQL('SELECT 1 FROM {} LIMIT 1').format(sql.Identifier(table)))).fetchone()
                if row:
                    raise ValueError('Destination C5 store must be empty')
            counts = {}
            for table,columns in TABLES.items():
                if table not in names:
                    counts[table]=0
                    continue
                actual = {r[1] for r in source.execute('PRAGMA table_info('+table+')')}
                if actual - set(columns) or set(columns) - actual - OPTIONAL.get(table,set()):
                    raise ValueError('Unexpected SQLite columns')
                present = [col for col in columns if col in actual]
                rows = source.execute('SELECT '+','.join(present)+' FROM '+table)
                statement = sql.SQL('INSERT INTO {} ({}) VALUES ({})').format(sql.Identifier(table),
                    sql.SQL(',').join(map(sql.Identifier,present)),sql.SQL(',').join(sql.Placeholder() for _ in present))
                count=0
                for row in rows:
                    await conn.execute(statement,row)
                    count+=1
                counts[table]=count
            return counts


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--sqlite',type=Path,required=True)
    ap.add_argument('--synthetic-authorized',action='store_true',required=True)
    args=ap.parse_args()
    async def run():
        store=Store(synthetic_authorized=args.synthetic_authorized)
        await store.open(initialize=True)
        try:
            print(await migrate(args.sqlite,store))
        finally:
            await store.close()
    try:
        from config.env import load_env_file
        load_env_file()
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop if sys.platform=='win32' else None) as runner:
            runner.run(run())
        return 0
    except ValueError as exc:
        print(f'Migration refused: {exc}. Source unchanged; destination transaction rolled back.',file=sys.stderr)
        return 1
    except Exception:
        print('Migration failed; source was opened read-only and destination transaction rolled back.',file=sys.stderr)
        return 1

if __name__=='__main__':
    sys.exit(main())
