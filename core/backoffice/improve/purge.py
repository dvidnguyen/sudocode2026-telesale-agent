"""Explicit synthetic C5 retention purge; external files and backups are not removed."""
from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import sys

from core.backoffice.improve.store import Store


async def purge(store, cutoff: datetime | None = None, *, call_ref=None, gap_id=None, apply=False):
    if sum(v is not None for v in (cutoff,call_ref,gap_id)) != 1:
        raise ValueError('Exactly one purge selector required')
    if cutoff is not None and (cutoff.tzinfo is None or cutoff.utcoffset() is None or cutoff > datetime.now(timezone.utc)):
        raise ValueError('Cutoff must be in the past and include a timezone')
    async with store.connection() as conn, conn.transaction():
        lock = await (await conn.execute('SELECT pg_try_advisory_xact_lock(hashtextextended(%s,0)) AS acquired',
                                         ('c5-writer:'+store.schema,))).fetchone()
        if not lock['acquired']:
            raise ValueError('C5 writer must be stopped before purge')
        mutation = await (await conn.execute('SELECT pg_try_advisory_xact_lock(hashtextextended(%s,0)) AS acquired',
                                             ('c5-mutation:'+store.schema,))).fetchone()
        if not mutation['acquired']:
            raise ValueError('Another C5 mutation is active')
        if gap_id is not None:
            row = await (await conn.execute("SELECT id FROM gaps WHERE id=%s AND NOT EXISTS (SELECT 1 FROM c5_candidates WHERE id=%s) FOR UPDATE", (gap_id,gap_id))).fetchone()
            if row is None:
                raise ValueError('Standalone gap not found')
            if apply:
                await conn.execute("INSERT INTO c5_retired_ids (id) VALUES (%s) ON CONFLICT DO NOTHING",(gap_id,))
                await conn.execute("DELETE FROM gaps WHERE id=%s",(gap_id,))
            return {'calls':0,'candidates':0,'standalone_gaps':1,'applied':apply}
        if call_ref is not None:
            calls = await (await conn.execute("SELECT call_ref FROM c5_calls WHERE call_ref=%s AND status NOT IN ('processing','restricted') FOR UPDATE",(call_ref,))).fetchall()
            if not calls:
                raise ValueError('Call not found, processing, or retained as restricted marker')
        else:
            calls = await (await conn.execute("SELECT call_ref FROM c5_calls WHERE updated_at < %s AND status NOT IN ('processing','restricted') FOR UPDATE",(cutoff,))).fetchall()
        refs = [row['call_ref'] for row in calls]
        ids = [r['id'] for r in await (await conn.execute('SELECT id FROM c5_candidates WHERE call_ref = ANY(%s)',(refs,))).fetchall()]
        if apply:
            await conn.execute("INSERT INTO c5_retired_ids (id) SELECT unnest(%s::text[]) ON CONFLICT DO NOTHING",(ids,))
            await conn.execute('DELETE FROM c5_candidates WHERE call_ref = ANY(%s)',(refs,))
            await conn.execute('DELETE FROM gaps WHERE id = ANY(%s)',(ids,))
            await conn.execute('DELETE FROM c5_calls WHERE call_ref = ANY(%s)',(refs,))
        return {'calls':len(refs),'candidates':len(ids),'applied':apply}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    selector=ap.add_mutually_exclusive_group(required=True)
    selector.add_argument('--before',help='operator-selected ISO-8601 cutoff with timezone')
    selector.add_argument('--call-ref',help='one explicitly identified C5 call')
    selector.add_argument('--gap-id',help='one standalone manually proposed gap')
    ap.add_argument('--apply',action='store_true',help='actually remove matching C5 database rows')
    ap.add_argument('--synthetic-authorized',action='store_true',required=True)
    args=ap.parse_args()
    from config.env import load_env_file
    load_env_file()
    async def run():
        store=Store(synthetic_authorized=args.synthetic_authorized)
        await store.open()
        try:
            cutoff=datetime.fromisoformat(args.before.replace('Z','+00:00')) if args.before else None
            print(await purge(store,cutoff,call_ref=args.call_ref,gap_id=args.gap_id,apply=args.apply))
        finally:
            await store.close()
    try:
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop if sys.platform=='win32' else None) as runner:
            runner.run(run())
        return 0
    except Exception:
        print('C5 purge failed; check cutoff, writer and database access.',file=sys.stderr)
        return 1

if __name__=='__main__':
    sys.exit(main())
