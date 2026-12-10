"""Human-reviewed synthetic knowledge gaps and retrieval regression cases."""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path

from core.backoffice.improve.store import lock_gap_id, mutation_lock
from core.agent.pii import hide
from core.backoffice.improve.triage import publish_blocker

ID = re.compile(r'^[A-Za-z0-9]{1,32}$')
REF = re.compile(r'^[a-f0-9]{64}$')
CATEGORIES = ('knowledge_gap', 'retrieval', 'tool', 'unclear', 'handoff')
# Back to "waiting for a person", as if never reviewed.
# A reviewer must be a person: approvals signed by an assistant ("Huy_AI_delegated", "Claude", ...) are refused.
AI_REVIEWER = re.compile(r'(?i)(?:^|[\W_])(?:ai|claude|codex|gpt|llm|bot|assistant)(?:$|[\W_])|delegated|ủy quyền|uỷ quyền')
OFFICIAL_MARK = 'Đã xác nhận: thông tin hãng công bố.'
REOPEN_SQL = ('UPDATE gaps SET approved=0, category=NULL, rationale=NULL, reviewer=NULL, answer=NULL, source=NULL '
              'WHERE id=%s')


def _text(value: str) -> str:
    value = value.strip()
    if not value or hide(value) != value or re.search(r'(?m)^\s*##\s', value):
        raise ValueError('Text must be nonempty, redacted and contain no chunk headers')
    return value


def person(reviewer: str) -> str:
    """The reviewer's name, refused when it names an AI or a delegation instead of a person."""
    reviewer = _text(reviewer)
    if AI_REVIEWER.search(reviewer):
        raise ValueError('Reviewer must be a person, not an AI or a delegation')
    return reviewer


def _id(value: str) -> str:
    if not ID.fullmatch(value):
        raise ValueError('ID must be alphanumeric (1–32 characters)')
    return value


async def propose(store, artifact, case_id, session_ref, question):
    _id(case_id)
    calls = artifact.get('calls') if isinstance(artifact, dict) else None
    if not REF.fullmatch(session_ref) or not isinstance(calls, list):
        raise ValueError('Invalid feedback artifact or session reference')
    matches = [c for c in calls if isinstance(c,dict) and c.get('session_ref') == session_ref]
    if len(matches) != 1 or not isinstance(matches[0].get('scenario_ref'),str) or not REF.fullmatch(matches[0]['scenario_ref']):
        raise ValueError('Session reference must match exactly one feedback call')
    async with store.connection() as conn, conn.transaction():
        await mutation_lock(conn, store.schema)
        await lock_gap_id(conn, case_id)
        if await (await conn.execute('SELECT 1 FROM c5_retired_ids WHERE id=%s',(case_id,))).fetchone():
            raise ValueError('Case ID was retired')
        await conn.execute('INSERT INTO gaps (id,scenario_ref,session_ref,question) VALUES (%s,%s,%s,%s)',
                           (case_id,matches[0]['scenario_ref'],session_ref,_text(question)))


async def lock_case(conn, case_id):
    """Serialize review and publication with changes to the current call."""
    schema = (await (await conn.execute("SELECT current_schema() AS name")).fetchone())["name"]
    await mutation_lock(conn, schema)
    _id(case_id)
    candidate = await (await conn.execute('SELECT call_ref FROM c5_candidates WHERE id=%s',(case_id,))).fetchone()
    if candidate is not None:
        call = await (await conn.execute('SELECT revision,status FROM c5_calls WHERE call_ref=%s FOR UPDATE',(candidate['call_ref'],))).fetchone()
        candidate = await (await conn.execute('SELECT revision FROM c5_candidates WHERE id=%s',(case_id,))).fetchone()
        if call is None or candidate is None or call['status'] != 'completed' or candidate['revision'] != call['revision']:
            raise ValueError('C5 candidate is not in a completed current revision')
    await lock_gap_id(conn, case_id)
    if candidate is None:
        candidate = await (await conn.execute('SELECT call_ref,revision FROM c5_candidates WHERE id=%s',(case_id,))).fetchone()
        if candidate is not None:
            call = await (await conn.execute('SELECT revision,status FROM c5_calls WHERE call_ref=%s FOR UPDATE',(candidate['call_ref'],))).fetchone()
            if call is None or call['status'] != 'completed' or candidate['revision'] != call['revision']:
                raise ValueError('C5 candidate is not in a completed current revision')
    row = await (await conn.execute('SELECT * FROM gaps WHERE id=%s FOR UPDATE',(case_id,))).fetchone()
    if row is None:
        raise ValueError('Case missing')
    return row


async def review(store, case_id, category, rationale, reviewer, answer=None, source=None):
    if category not in CATEGORIES:
        raise ValueError('Invalid category')
    if category == 'knowledge_gap':
        answer,source = _text(answer or ''),_text(source or '')
    elif answer is not None or source is not None:
        raise ValueError('Only knowledge gaps can have approved answers')
    async with store.connection() as conn, conn.transaction():
        await mutation_lock(conn, store.schema)
        row = await lock_case(conn,case_id)
        if row['approved']:
            raise ValueError('Case already reviewed')
        if category == 'knowledge_gap' and (blocker := publish_blocker(row['question'], answer)):
            raise ValueError(blocker)
        await conn.execute('UPDATE gaps SET category=%s,rationale=%s,reviewer=%s,answer=%s,source=%s,approved=1 WHERE id=%s',
                           (category,_text(rationale),person(reviewer),answer,source,case_id))


async def publish(store, case_id, root: Path):
    created = []
    try:
        async with store.connection() as conn, conn.transaction():
            await mutation_lock(conn, store.schema)
            row = await lock_case(conn,case_id)
            if not row['approved'] or row['category'] != 'knowledge_gap' or not row['question'].strip():
                raise ValueError('A reviewed knowledge gap with a question is required')
            approved = root/'knowledge'/'approved'
            cases = root/'eval'/'testsets'/'knowledge_regression'
            approved.mkdir(parents=True,exist_ok=True); cases.mkdir(parents=True,exist_ok=True)
            chunk_id = 'TEAMGAP-'+case_id
            doc,case = approved/(case_id+'.md'),cases/(case_id+'.json')
            with case.open('x',encoding='utf-8') as f:
                created.append(case)
                json.dump({'case_id':case_id,'question':row['question'],'expected_chunk_id':chunk_id},f,ensure_ascii=False,indent=2)
                f.write('\n')
            with doc.open('x',encoding='utf-8') as f:
                created.append(doc)
                f.write(f"Nguồn: {row['source']}\n\n## [{chunk_id}] Câu hỏi đã duyệt\n{row['answer']}\n")
        return doc,case
    except BaseException:
        for path in reversed(created):
            path.unlink(missing_ok=True)
        raise


async def check_regressions(cases: Path) -> bool:
    from core.knowledge.retriever import QdrantRetriever
    files = sorted(cases.glob('*.json'))
    if not files:
        raise ValueError('No regression cases found')
    retriever = QdrantRetriever.named('sparse_colbert')
    if callable(getattr(retriever, 'warm_up', None)):
        try:
            await asyncio.to_thread(retriever.warm_up)
        except Exception as exc:
            print(f'warm_up: ERROR ({type(exc).__name__}; retrieval not checked)')
            return False
    ok = True
    for path in files:
        case = json.loads(path.read_text(encoding='utf-8'))
        try:
            docs = await asyncio.wait_for(asyncio.to_thread(retriever._search,case['question']),retriever.timeout_s)
        except Exception as exc:
            print(f'{path.name}: ERROR ({type(exc).__name__}; retrieval not checked)')
            ok = False
            continue
        passed = any(doc.get('chunk_id') == case['expected_chunk_id'] for doc in docs)
        print(f"{path.name}: {'PASS' if passed else 'NOT RETRIEVED (not proof of missing knowledge)'}")
        ok &= passed
    return ok


def main():
    from config.env import load_env_file
    from core.backoffice.improve.store import Store
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--synthetic-authorized',action='store_true',required=True)
    sub = parser.add_subparsers(dest='command',required=True)
    p = sub.add_parser('propose'); p.add_argument('--feedback',type=Path,required=True); p.add_argument('--id',required=True); p.add_argument('--session-ref',required=True); p.add_argument('--question',required=True)
    p = sub.add_parser('review'); p.add_argument('--id',required=True); p.add_argument('--category',choices=CATEGORIES,required=True); p.add_argument('--rationale',required=True); p.add_argument('--reviewer',required=True); p.add_argument('--answer'); p.add_argument('--source')
    p = sub.add_parser('publish'); p.add_argument('--id',required=True)
    sub.add_parser('check')
    args = parser.parse_args()
    load_env_file()
    async def run():
        if args.command == 'check':
            return 0 if await check_regressions(Path('eval/testsets/knowledge_regression')) else 1
        store=Store(synthetic_authorized=args.synthetic_authorized)
        await store.open(initialize=True)
        try:
            if args.command == 'propose':
                await propose(store,json.loads(args.feedback.read_text(encoding='utf-8')),args.id,args.session_ref,args.question)
            elif args.command == 'review':
                await review(store,args.id,args.category,args.rationale,args.reviewer,args.answer,args.source)
            else:
                await publish(store,args.id,Path.cwd())
            print('OK')
            return 0
        finally:
            await store.close()
    try:
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop if sys.platform=='win32' else None) as runner:
            return runner.run(run())
    except Exception:
        print('Knowledge gap operation failed; check input, approval and storage state.',file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
